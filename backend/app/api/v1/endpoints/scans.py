"""Scan creation, status, findings and scanner availability endpoints."""

from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.registry import AnalyzerRegistry
from app.api.authorization import require_approval, require_project, require_scan
from app.api.deps import (
    get_current_user,
    get_project_storage,
    get_session,
)
from app.auth.audit import record_security_event
from app.core.errors import ConflictError, NotFoundError
from app.core.responses import success_envelope
from app.models.project import Project
from app.models.scan import (
    ApprovalRequest,
    Finding,
    PatchRecord,
    RemediationPlan,
    Scan,
    ScanAnalyzerRun,
    ScanStatus,
    VerificationResult,
)
from app.models.user import User
from app.policies.engine import evaluate_plan
from app.schemas.common import ApiResponse
from app.schemas.report import ArchitectureBlueprintData, ReportData, RiskDiff
from app.schemas.scan import (
    ApprovalData,
    ApprovalDecision,
    FindingCategory,
    FindingsData,
    FindingStatus,
    PatchRecordData,
    RemediationPlanData,
    ScanDetail,
    ScanListData,
    ScannerTool,
    ScannerToolsData,
    Severity,
    VerificationData,
)
from app.schemas.structure import StructureData, StructureRuleSummary
from app.services.approvals import (
    approval_to_data,
    decide_approval,
    expire_pending,
    list_approvals,
    list_scan_approvals,
    pending_count,
)
from app.services.blueprints import (
    blueprint_to_data,
    ensure_blueprint,
    generate_blueprint,
)
from app.services.patch_export import render_verified_patch
from app.services.project_storage import ProjectStorage
from app.services.remediation import generate_plan, get_latest_plan, plan_to_data
from app.services.reports import ReportService, render_markdown
from app.services.sarif import render_sarif
from app.services.scan_events import TERMINAL_EVENTS, ScanEventService, sse_frame
from app.services.scan_service import ScanService, scan_to_finding

router = APIRouter(tags=["scans"])


def _parse_uuid(raw: str, *, code: str, message: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except (ValueError, AttributeError, TypeError):
        raise NotFoundError(message, code=code) from None


def _scan_id(raw: str) -> uuid.UUID:
    return _parse_uuid(raw, code="scan_not_found", message="扫描不存在。")


def _project_id(raw: str) -> uuid.UUID:
    return _parse_uuid(raw, code="project_not_found", message="项目不存在。")


@router.post(
    "/projects/{project_id}/scans",
    status_code=202,
    response_model=ApiResponse[ScanDetail],
    summary="Queue a deterministic scan for a project",
    description=(
        "Creates a queued scan and returns immediately. An existing queued or "
        "running scan for the same project is reused instead of duplicated."
    ),
)
async def create_scan(
    request: Request,
    project_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _project_id(project_id)
    await require_project(session, project_uuid, user)
    service = ScanService(session)
    scan, reused = await service.create_or_reuse(project_uuid)
    if not reused:
        await request.app.state.scan_events.emit(
            scan.id,
            "scan.created",
            stage="queued",
            status="queued",
            summary="扫描任务已创建，等待后台 worker 执行。",
            payload={"project_id": str(scan.project_id)},
        )
    request.app.state.scan_worker.wake()
    detail = await service.get_detail(scan.id)
    return success_envelope(
        detail.model_dump(mode="json"),
        request=request,
        meta={"reused": reused},
    )


@router.get(
    "/projects/{project_id}/scans",
    response_model=ApiResponse[ScanListData],
    summary="List scans for a project",
)
async def list_project_scans(
    request: Request,
    project_id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _project_id(project_id)
    await require_project(session, project_uuid, user)
    data = await ScanService(session).list_project_scans(
        project_uuid, limit, offset
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.get(
    "/scans",
    response_model=ApiResponse[ScanListData],
    summary="List recent scans",
)
async def list_scans(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    project_id: Annotated[str | None, Query()] = None,
    status: Annotated[
        str | None,
        Query(pattern="^(queued|running|waiting_for_approval|blocked|completed|failed)$"),
    ] = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = None
    if project_id is not None:
        project_uuid = _project_id(project_id)
        await require_project(session, project_uuid, user)
    data = await ScanService(session).list_scans(
        user.id,
        limit,
        offset,
        project_id=project_uuid,
        status=status,
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}",
    response_model=ApiResponse[ScanDetail],
    summary="Get scan status, analyzer coverage and severity counts",
)
async def get_scan(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    detail = await ScanService(session).get_detail(scan_uuid)
    return success_envelope(detail.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}/findings",
    response_model=ApiResponse[FindingsData],
    summary="List findings with severity/category filters",
)
async def list_findings(
    request: Request,
    scan_id: str,
    severity: Annotated[Severity | None, Query()] = None,
    category: Annotated[FindingCategory | None, Query()] = None,
    status: Annotated[FindingStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    data = await ScanService(session).list_findings(
        scan_uuid,
        severity=severity,
        category=category,
        status=status,
        limit=limit,
        offset=offset,
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}/structure",
    response_model=ApiResponse[StructureData],
    summary="Get deterministic structural review profile and raw output",
)
async def get_structure(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    scan = await require_scan(session, scan_uuid, user)
    run = await session.scalar(
        select(ScanAnalyzerRun).where(
            ScanAnalyzerRun.scan_id == scan_uuid,
            ScanAnalyzerRun.tool_name == "structure",
        )
    )
    profile = scan.structure_profile or {}
    rules = [
        StructureRuleSummary.model_validate(item)
        for item in profile.get("rules", [])
        if isinstance(item, dict)
    ]
    data = StructureData(
        scan_id=scan_uuid,
        status=profile.get("status") or (run.status if run else "not_run"),
        languages=[str(item) for item in profile.get("languages", [])],
        files_scanned=int(profile.get("files_scanned") or 0),
        modules=int(profile.get("modules") or 0),
        dependencies=int(profile.get("dependencies") or 0),
        layers={
            str(key): int(value)
            for key, value in (profile.get("layers") or {}).items()
        },
        duplicate_clusters=int(profile.get("duplicate_clusters") or 0),
        dead_code_candidates=int(profile.get("dead_code_candidates") or 0),
        truncated=bool(profile.get("truncated")),
        inferred=bool(profile.get("inferred", True)),
        rules=rules,
        limitations=[
            str(item)
            for item in (
                profile.get("limitations") or (run.limitations if run else [])
            )
        ],
        raw_output=run.raw_output if run is not None else {},
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}/events",
    summary="Stream persisted scan events over SSE",
    description=(
        "Replays stored events and streams new ones. Clients may send "
        "Last-Event-ID to resume; a completed scan terminates the stream."
    ),
)
async def stream_scan_events(
    request: Request,
    scan_id: str,
    last_event_id: Annotated[int, Query(ge=0)] = 0,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    session_factory = request.app.state.db.session_factory

    header_cursor = request.headers.get("Last-Event-ID", "")
    cursor = header_cursor if header_cursor.isdigit() else str(last_event_id)
    events: ScanEventService = request.app.state.scan_events

    async def generator():
        nonlocal cursor
        event_cursor = int(cursor or 0)
        heartbeat = 0
        while True:
            batch = await events.list_after(scan_uuid, after_id=event_cursor)
            terminal_seen = False
            for event in batch:
                event_cursor = event.id
                if event.event_type in TERMINAL_EVENTS:
                    terminal_seen = True
                yield sse_frame(event)
            async with session_factory() as session:
                status = await session.scalar(
                    select(Scan.status).where(Scan.id == scan_uuid)
                )
            if terminal_seen or status in {"completed", "blocked", "failed"}:
                break
            if await request.is_disconnected():
                break
            heartbeat += 1
            if heartbeat % 15 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/scans/{scan_id}/remediation-plan",
    response_model=ApiResponse[RemediationPlanData | None],
    summary="Get the latest remediation plan",
)
async def get_remediation_plan(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    plan = await get_latest_plan(session, scan_uuid)
    data = plan_to_data(plan).model_dump(mode="json") if plan else None
    return success_envelope(data, request=request)


@router.post(
    "/scans/{scan_id}/remediation-plan",
    response_model=ApiResponse[RemediationPlanData],
    status_code=201,
    summary="Generate a new remediation plan (does not modify files)",
)
async def create_remediation_plan(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    storage: ProjectStorage = Depends(get_project_storage),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    scan = await require_scan(session, scan_uuid, user)
    project = await session.get(Project, scan.project_id)
    if project is None:
        raise NotFoundError("项目不存在。", code="project_not_found")
    await session.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.scan_id == scan_uuid,
            ApprovalRequest.status == "pending",
        )
        .values(
            status="expired",
            decision="expired",
            decision_at=datetime.now(UTC),
        )
    )
    await session.commit()
    project_path = (storage.root / project.source_path).resolve()
    plan = await generate_plan(session, scan_uuid, project_path)
    await request.app.state.scan_events.emit(
        scan_uuid,
        "scan.stage_completed",
        stage="plan_remediation",
        status="completed",
        summary=f"已重新生成修复计划 v{plan.version}；未修改任何文件。",
        payload={"plan_id": str(plan.id)},
    )
    return success_envelope(
        plan_to_data(plan).model_dump(mode="json"), request=request
    )


@router.get(
    "/scans/{scan_id}/approvals",
    response_model=ApiResponse[list[ApprovalData]],
    summary="List approval requests for a scan",
)
async def scan_approvals(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    items = await list_scan_approvals(session, scan_uuid)
    return success_envelope(
        [approval_to_data(item).model_dump(mode="json") for item in items],
        request=request,
    )


@router.get(
    "/approvals",
    response_model=ApiResponse[list[ApprovalData]],
    summary="List recent approval requests",
)
async def all_approvals(
    request: Request,
    status: Annotated[
        str | None,
        Query(pattern="^(pending|approved|rejected|expired)$"),
    ] = None,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    items = await list_approvals(session, user.id, status)
    return success_envelope(
        [approval_to_data(item).model_dump(mode="json") for item in items],
        request=request,
    )


@router.post(
    "/approvals/{approval_id}/decision",
    response_model=ApiResponse[ApprovalData],
    summary="Approve or reject a pending action",
)
async def approval_decision(
    request: Request,
    approval_id: str,
    payload: ApprovalDecision,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    approval_uuid = _parse_uuid(
        approval_id, code="approval_not_found", message="审批请求不存在。"
    )
    await require_approval(session, approval_uuid, user)
    approval = await decide_approval(
        session,
        approval_id=approval_uuid,
        decision=payload.decision,
        actor_id=user.id,
        decided_by=user.email,
        reason=payload.reason,
    )
    await record_security_event(
        session,
        action="approval.decision",
        target_type="approval",
        target_id=str(approval.id),
        result=approval.status,
        actor_id=user.id,
        details={"scan_id": str(approval.scan_id)},
    )
    await request.app.state.scan_events.emit(
        approval.scan_id,
        "scan.stage_completed",
        stage="approval_decision",
        status=approval.status,
        summary=f"审批 {approval.action_title} 已{payload.decision}。",
        payload={
            "approval_id": str(approval.id),
            "decision": payload.decision,
        },
    )
    return success_envelope(
        approval_to_data(approval).model_dump(mode="json"), request=request
    )


@router.post(
    "/scans/{scan_id}/resume",
    response_model=ApiResponse[ScanDetail],
    summary="Resume a workflow after approvals",
)
async def resume_scan(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    scan = await require_scan(session, scan_uuid, user)
    if scan.status != ScanStatus.waiting_for_approval.value:
        raise ConflictError(
            "扫描不在待审批状态，不能恢复。", code="scan_not_waiting"
        )
    await expire_pending(session, scan_uuid)
    if await pending_count(session, scan_uuid):
        raise ConflictError(
            "仍有待审批动作，不能恢复工作流。", code="approval_pending"
        )
    claimed = await session.scalar(
        update(Scan)
        .where(
            Scan.id == scan_uuid,
            Scan.status == ScanStatus.waiting_for_approval.value,
        )
        .values(
            status=ScanStatus.running.value,
            current_stage="resuming",
            progress=99,
            updated_at=func.now(),
        )
        .returning(Scan.id)
    )
    await session.commit()
    if claimed is None:
        raise ConflictError("扫描状态已变化，不能恢复。", code="resume_conflict")
    # Release the request-scoped connection before the long-running workflow.
    await session.close()

    outcome = await request.app.state.workflow.resume(scan_uuid)
    final_status = ScanStatus.completed.value
    final_stage = "completed"
    async with request.app.state.db.session_factory() as state_session:
        current = await state_session.get(Scan, scan_uuid)
        if current is None:
            raise NotFoundError("扫描不存在。", code="scan_not_found")
        now = datetime.now(UTC)
        current.ai_status = outcome.ai_status
        current.ai_error = (outcome.ai_error or "")[:1000] or None
        if outcome.waiting:
            final_status = ScanStatus.waiting_for_approval.value
            final_stage = "waiting_for_approval"
            current.status = final_status
            current.current_stage = final_stage
            current.progress = 99
            current.finished_at = None
        elif outcome.blocked:
            final_status = ScanStatus.blocked.value
            final_stage = (
                "policy_blocked"
                if outcome.policy_status == "blocked"
                else "approval_rejected"
            )
            current.status = final_status
            current.current_stage = final_stage
            current.progress = 100
            current.finished_at = now
            current.error_summary = (
                "策略引擎阻止了高风险动作；未执行任何补丁。"
                if outcome.policy_status == "blocked"
                else "审批被拒绝；未执行任何补丁。"
            )
        else:
            final_status = ScanStatus.completed.value
            execution = outcome.execution or {}
            if execution.get("failed"):
                final_stage = "verification_failed"
                current.error_summary = "补丁验证未通过；原始项目未被修改。"
            elif execution.get("verified"):
                final_stage = "verification_completed"
            else:
                final_stage = "completed"
            current.status = final_status
            current.current_stage = final_stage
            current.progress = 100
            current.finished_at = now
        await state_session.commit()

    if not outcome.waiting:
        await request.app.state.scan_events.emit(
            scan_uuid,
            "scan.blocked" if outcome.blocked else "scan.completed",
            stage=final_stage,
            status=final_status,
            summary=(
                "审批拒绝，工作流结束。"
                if outcome.blocked
                else "审批后验证流程完成。"
            ),
            payload={
                "ai_status": outcome.ai_status,
                "execution": outcome.execution,
            },
        )
    async with request.app.state.db.session_factory() as audit_session:
        await record_security_event(
            audit_session,
            action="scan.resume",
            target_type="scan",
            target_id=str(scan_uuid),
            result="success" if not outcome.waiting else "waiting",
            actor_id=user.id,
            details={"status": final_status},
        )
    async with request.app.state.db.session_factory() as detail_session:
        detail = await ScanService(detail_session).get_detail(scan_uuid)
    return success_envelope(detail.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}/patches",
    response_model=ApiResponse[list[PatchRecordData]],
    summary="List patch records",
)
async def scan_patches(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    records = list(
        (
            await session.scalars(
                select(PatchRecord)
                .where(PatchRecord.scan_id == scan_uuid)
                .order_by(PatchRecord.created_at)
            )
        ).all()
    )
    return success_envelope(
        [
            PatchRecordData(
                id=item.id,
                scan_id=item.scan_id,
                finding_id=item.finding_id,
                action_hash=item.action_hash,
                patch_summary=item.patch_summary,
                patch_hash=item.patch_hash,
                changed_files=list(item.changed_files or []),
                execution_status=item.execution_status,  # type: ignore[arg-type]
                verification_status=item.verification_status,  # type: ignore[arg-type]
                created_at=item.created_at,
            ).model_dump(mode="json")
            for item in records
        ],
        request=request,
    )


@router.get(
    "/scans/{scan_id}/verification",
    response_model=ApiResponse[list[VerificationData]],
    summary="List verification results",
)
async def scan_verification(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    records = list(
        (
            await session.scalars(
                select(VerificationResult)
                .where(VerificationResult.scan_id == scan_uuid)
                .order_by(VerificationResult.created_at)
            )
        ).all()
    )
    return success_envelope(
        [
            VerificationData(
                id=item.id,
                scan_id=item.scan_id,
                patch_id=item.patch_id,
                check_type=item.check_type,
                command_name=item.command_name,
                exit_code=item.exit_code,
                status=item.status,  # type: ignore[arg-type]
                sanitized_output=item.sanitized_output,
                started_at=item.started_at,
                finished_at=item.finished_at,
                created_at=item.created_at,
            ).model_dump(mode="json")
            for item in records
        ],
        request=request,
    )


@router.get(
    "/scans/{scan_id}/blueprint",
    response_model=ApiResponse[ArchitectureBlueprintData],
    summary="Get or create the deterministic architecture blueprint",
)
async def get_blueprint(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    row = await ensure_blueprint(session, scan_uuid)
    return success_envelope(
        blueprint_to_data(row).model_dump(mode="json"), request=request
    )


@router.post(
    "/scans/{scan_id}/blueprint",
    response_model=ApiResponse[ArchitectureBlueprintData],
    status_code=201,
    summary="Generate a new architecture blueprint version",
)
async def create_blueprint(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    row = await generate_blueprint(session, scan_uuid)
    return success_envelope(
        blueprint_to_data(row).model_dump(mode="json"), request=request
    )


@router.get(
    "/scans/{scan_id}/diff",
    response_model=ApiResponse[RiskDiff],
    summary="Compare two completed scans from the same project",
)
async def compare_scan(
    request: Request,
    scan_id: str,
    against_scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    current = await require_scan(session, _scan_id(scan_id), user)
    previous = await require_scan(
        session,
        _parse_uuid(
            against_scan_id,
            code="scan_not_found",
            message="对比扫描不存在。",
        ),
        user,
    )
    if current.project_id != previous.project_id:
        raise NotFoundError("对比扫描不存在。", code="scan_not_found")
    diff = await ReportService(
        session,
        max_findings=request.app.state.settings.report_max_findings,
    ).compare(current_scan_id=current.id, against_scan_id=previous.id)
    return success_envelope(diff.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}/report",
    response_model=ApiResponse[ReportData],
    summary="Build the review report",
)
async def get_report(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    report = await ReportService(
        session,
        max_findings=request.app.state.settings.report_max_findings,
    ).build(scan_uuid)
    return success_envelope(report.model_dump(mode="json"), request=request)


@router.get(
    "/scans/{scan_id}/report.json",
    summary="Download the report as JSON",
)
async def download_report_json(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Response:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    report = await ReportService(
        session,
        max_findings=request.app.state.settings.report_max_findings,
    ).build(scan_uuid)
    return Response(
        content=json.dumps(
            report.model_dump(mode="json"), ensure_ascii=False, indent=2
        ),
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="shipshape-scan-{str(scan_uuid)[:8]}.json"'
            )
        },
    )


@router.get(
    "/scans/{scan_id}/report.md",
    summary="Download the report as Markdown",
)
async def download_report_markdown(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Response:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    report = await ReportService(
        session,
        max_findings=request.app.state.settings.report_max_findings,
    ).build(scan_uuid)
    return Response(
        content=render_markdown(report),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="shipshape-scan-{str(scan_uuid)[:8]}.md"'
            )
        },
    )


@router.get("/scans/{scan_id}/report.sarif", summary="Download SARIF 2.1.0 findings")
async def download_sarif(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Response:
    scan_uuid = _scan_id(scan_id)
    scan = await require_scan(session, scan_uuid, user)
    detail = await ScanService(session).get_detail(scan_uuid)
    # Unlike the human-readable report, this machine export is not capped by
    # REPORT_MAX_FINDINGS. Silently dropping findings would break CI consumers.
    rows = (await session.scalars(
        select(Finding).where(Finding.scan_id == scan_uuid).order_by(Finding.id)
    )).all()
    payload = render_sarif(
        [scan_to_finding(row) for row in rows], detail.analyzer_runs,
        scan_id=str(scan_uuid), scan_status=scan.status,
    )
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/sarif+json",
        headers={
            "Content-Disposition": f'attachment; filename="shipshape-{scan_uuid}.sarif"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/scans/{scan_id}/sbom",
    summary="Download the dependency inventory as CycloneDX SBOM",
)
async def download_sbom(
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Response:
    scan_uuid = _scan_id(scan_id)
    await require_scan(session, scan_uuid, user)
    run = await session.scalar(
        select(ScanAnalyzerRun)
        .where(
            ScanAnalyzerRun.scan_id == scan_uuid,
            ScanAnalyzerRun.tool_name == "dependency",
        )
        .order_by(ScanAnalyzerRun.created_at.desc())
        .limit(1)
    )
    raw_output = (
        run.raw_output
        if run is not None and isinstance(run.raw_output, dict)
        else {}
    )
    sbom = raw_output.get("sbom")
    if not isinstance(sbom, dict):
        raise NotFoundError(
            "该扫描没有可用的 SBOM。", code="sbom_not_found"
        )
    return Response(
        content=json.dumps(sbom, ensure_ascii=False, indent=2),
        media_type="application/vnd.cyclonedx+json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="shipshape-{scan_uuid}.cdx.json"'
            ),
            "Cache-Control": "no-store",
        },
    )


@router.get("/scans/{scan_id}/fix.patch", summary="Download verified approved source changes")
async def download_verified_patch(
    request: Request,
    scan_id: str,
    session: AsyncSession = Depends(get_session),
    storage: ProjectStorage = Depends(get_project_storage),
    user: User = Depends(get_current_user),
) -> Response:
    scan_uuid = _scan_id(scan_id)
    scan = await require_scan(session, scan_uuid, user)
    if scan.status != "completed":
        raise ConflictError("扫描尚未完成验证。", code="patch_not_verified")
    records = (await session.scalars(
        select(PatchRecord).where(PatchRecord.scan_id == scan_uuid)
    )).all()
    if not records or any(
        row.execution_status != "applied" or row.verification_status != "verified"
        for row in records
    ):
        raise ConflictError("存在未通过验证的补丁或没有修复。", code="patch_not_verified")
    project = await session.get(Project, scan.project_id)
    if project is None:
        raise NotFoundError("项目不存在。", code="project_not_found")
    project_path = (storage.root / project.source_path).resolve()
    if not project_path.is_relative_to(storage.root.resolve()):
        raise ConflictError("原始项目路径无效。", code="patch_source_unavailable")
    items = []
    seen = set()
    for record in records:
        approval = await session.scalar(select(ApprovalRequest).where(
            ApprovalRequest.scan_id == scan_uuid,
            ApprovalRequest.action_hash == record.action_hash,
            ApprovalRequest.status == "approved",
        ))
        plan = await session.get(RemediationPlan, approval.plan_id) if approval else None
        if plan is None or plan.scan_id != scan_uuid:
            raise ConflictError("缺少绑定的审批计划。", code="patch_export_conflict")
        evaluation = evaluate_plan(scan_id=scan_uuid, plan=plan, project_path=project_path)
        item = next((item for item in evaluation.executable
                     if item.action_hash == record.action_hash), None)
        if item is None or item.action.patch is None:
            raise ConflictError("审批绑定的动作已变化。", code="patch_export_conflict")
        digest = hashlib.sha256(item.action.patch.model_dump_json().encode()).hexdigest()
        if digest != record.patch_hash or record.changed_files != [item.action.patch.file_path]:
            raise ConflictError("执行记录与审批补丁不符。", code="patch_export_conflict")
        if item.action_hash not in seen:
            items.append(item)
            seen.add(item.action_hash)
    content = await asyncio.to_thread(render_verified_patch, project_path, items)
    await record_security_event(
        session, action="patch.export", target_type="scan", target_id=str(scan_uuid),
        result="success", actor_id=user.id,
    )
    return Response(
        content=content,
        media_type="text/x-diff; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="shipshape-{scan_uuid}.patch"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/system/scanners",
    response_model=ApiResponse[ScannerToolsData],
    summary="Report deterministic scanner availability and limitations",
)
async def scanner_tools(request: Request) -> dict:
    registry: AnalyzerRegistry = request.app.state.analyzer_registry
    tools = [
        ScannerTool(
            name=tool.name,
            status="available" if tool.available else "unavailable",
            version=tool.version,
            detail=tool.detail,
            supported_languages=tool.supported_languages,
            limitations=tool.limitations,
        )
        for tool in registry.tool_statuses()
    ]
    data = ScannerToolsData(tools=tools)
    return success_envelope(data.model_dump(mode="json"), request=request)
