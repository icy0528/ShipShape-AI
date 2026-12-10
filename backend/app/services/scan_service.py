"""Scan creation, queue idempotency and read models."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.project import Project
from app.models.scan import (
    ApprovalRequest,
    Finding,
    PatchRecord,
    RemediationPlan,
    Scan,
    ScanAgentRun,
    ScanAnalyzerRun,
    ScanStatus,
    VerificationResult,
    empty_severity_counts,
)
from app.schemas.scan import (
    AgentRunSummary,
    AnalyzerRunSummary,
    FindingItem,
    FindingsData,
    PatchRecordData,
    ScanDetail,
    ScanListData,
    ScanSummary,
    VerificationData,
)
from app.schemas.structure import StructureTriageData
from app.services.approvals import approval_to_data, list_scan_approvals
from app.services.remediation import get_latest_plan, plan_to_data

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
ACTIVE_STATUSES = (ScanStatus.queued.value, ScanStatus.running.value)


def build_scan_summary(
    scan: Scan, project_name: str, counts: dict[str, int] | None
) -> ScanSummary:
    severity_counts = counts or empty_severity_counts()
    return ScanSummary(
        id=scan.id,
        project_id=scan.project_id,
        project_name=project_name,
        status=scan.status,  # type: ignore[arg-type]
        current_stage=scan.current_stage,
        progress=scan.progress,
        created_at=scan.created_at,
        started_at=scan.started_at,
        finished_at=scan.finished_at,
        total_findings=sum(severity_counts.values()),
        severity_counts=severity_counts,
        ai_status=scan.ai_status,  # type: ignore[arg-type]
    )


def _triage_data(raw: dict[str, Any] | None) -> StructureTriageData | None:
    if not raw:
        return None
    try:
        return StructureTriageData.model_validate(raw)
    except ValidationError:
        return None


def build_scan_detail(
    scan: Scan,
    project_name: str,
    counts: dict[str, int] | None,
    runs: list[ScanAnalyzerRun],
    agent_runs: list[ScanAgentRun] | None = None,
    plan: RemediationPlan | None = None,
    approvals: list[ApprovalRequest] | None = None,
    patches: list[PatchRecord] | None = None,
    verification: list[VerificationResult] | None = None,
) -> ScanDetail:
    summary = build_scan_summary(scan, project_name, counts)
    dependency_profile: dict[str, Any] | None = None
    for run in runs:
        if run.tool_name != "dependency":
            continue
        raw_output = run.raw_output if isinstance(run.raw_output, dict) else {}
        profile = raw_output.get("profile")
        if isinstance(profile, dict):
            dependency_profile = profile
    return ScanDetail(
        **summary.model_dump(),
        error_summary=scan.error_summary,
        ai_error=scan.ai_error,
        structure_profile=scan.structure_profile,
        structure_triage=_triage_data(scan.structure_triage),
        dependency_profile=dependency_profile,
        analyzer_runs=[
            AnalyzerRunSummary(
                tool_name=run.tool_name,
                status=run.status,  # type: ignore[arg-type]
                duration_ms=run.duration_ms,
                finding_count=run.finding_count,
                error_summary=run.error_summary,
                limitations=list(run.limitations or []),
            )
            for run in runs
        ],
        agent_runs=[
            AgentRunSummary(
                agent_name=run.agent_name,
                status=run.status,  # type: ignore[arg-type]
                mode=run.mode,  # type: ignore[arg-type]
                provider=run.provider,
                model=run.model,
                duration_ms=run.duration_ms,
                summary=run.summary,
                error_summary=run.error_summary,
                finding_count=run.finding_count,
                limitations=list(run.limitations or []),
            )
            for run in (agent_runs or [])
        ],
        remediation_plan=plan_to_data(plan) if plan is not None else None,
        approvals=[approval_to_data(item) for item in (approvals or [])],
        patches=[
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
            )
            for item in (patches or [])
        ],
        verification=[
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
            )
            for item in (verification or [])
        ],
    )


async def severity_counts_for_scans(
    session: AsyncSession, scan_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, int]]:
    counts = {scan_id: empty_severity_counts() for scan_id in scan_ids}
    if not scan_ids:
        return counts
    rows = await session.execute(
        select(Finding.scan_id, Finding.severity, func.count())
        .where(Finding.scan_id.in_(scan_ids))
        .group_by(Finding.scan_id, Finding.severity)
    )
    for scan_id, severity, count in rows.all():
        bucket = counts.get(scan_id)
        if bucket is not None and severity in bucket:
            bucket[severity] = int(count)
    return counts


async def latest_scan_map(
    session: AsyncSession, project_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[Scan, dict[str, int]]]:
    """Return the newest scan (with counts) for each requested project."""

    if not project_ids:
        return {}
    scans = (
        await session.scalars(
            select(Scan)
            .where(Scan.project_id.in_(project_ids))
            .order_by(Scan.project_id, Scan.created_at.desc(), Scan.id.desc())
        )
    ).all()
    latest: dict[uuid.UUID, Scan] = {}
    for scan in scans:
        latest.setdefault(scan.project_id, scan)
    counts = await severity_counts_for_scans(session, [scan.id for scan in latest.values()])
    return {
        project_id: (scan, counts.get(scan.id, empty_severity_counts()))
        for project_id, scan in latest.items()
    }


def scan_to_finding(finding: Finding) -> FindingItem:
    return FindingItem(
        id=finding.id,
        scan_id=finding.scan_id,
        category=finding.category,  # type: ignore[arg-type]
        severity=finding.severity,  # type: ignore[arg-type]
        title=finding.title,
        description=finding.description,
        file_path=finding.file_path,
        line_start=finding.line_start,
        line_end=finding.line_end,
        evidence=finding.evidence,
        confidence=finding.confidence,  # type: ignore[arg-type]
        impact=finding.impact,
        recommended_action=finding.recommended_action,
        auto_fix_allowed=finding.auto_fix_allowed,
        source_tool=finding.source_tool,
        source_agent=finding.source_agent,
        evidence_kind=finding.evidence_kind,  # type: ignore[arg-type]
        rule_id=finding.rule_id,
        status=finding.status,  # type: ignore[arg-type]
        details=finding.details or {},
        created_at=finding.created_at,
    )


class ScanService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _require_project(self, project_id: uuid.UUID) -> Project:
        project = await self._session.get(Project, project_id)
        if project is None:
            raise NotFoundError("项目不存在。", code="project_not_found")
        return project

    async def _active_scan(self, project_id: uuid.UUID) -> Scan | None:
        return await self._session.scalar(
            select(Scan)
            .where(
                Scan.project_id == project_id,
                Scan.status.in_(ACTIVE_STATUSES),
            )
            .order_by(Scan.created_at.desc())
            .limit(1)
        )

    async def create_or_reuse(self, project_id: uuid.UUID) -> tuple[Scan, bool]:
        await self._require_project(project_id)
        active = await self._active_scan(project_id)
        if active is not None:
            return active, True

        scan = Scan(
            project_id=project_id,
            status=ScanStatus.queued.value,
            current_stage="queued",
            progress=0,
            workflow_thread_id=str(uuid.uuid4()),
            ai_status="disabled",
        )
        self._session.add(scan)
        try:
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            active = await self._active_scan(project_id)
            if active is not None:
                return active, True
            raise
        await self._session.refresh(scan)
        return scan, False

    async def get_scan(self, scan_id: uuid.UUID) -> Scan:
        scan = await self._session.get(Scan, scan_id)
        if scan is None:
            raise NotFoundError("扫描不存在。", code="scan_not_found")
        return scan

    async def get_detail(self, scan_id: uuid.UUID) -> ScanDetail:
        scan = await self.get_scan(scan_id)
        project = await self._session.get(Project, scan.project_id)
        project_name = project.name if project else "未知项目"
        counts = await severity_counts_for_scans(self._session, [scan.id])
        runs = (
            await self._session.scalars(
                select(ScanAnalyzerRun)
                .where(ScanAnalyzerRun.scan_id == scan.id)
                .order_by(ScanAnalyzerRun.tool_name)
            )
        ).all()
        agent_runs = (
            await self._session.scalars(
                select(ScanAgentRun)
                .where(ScanAgentRun.scan_id == scan.id)
                .order_by(ScanAgentRun.agent_name)
            )
        ).all()
        plan = await get_latest_plan(self._session, scan.id)
        approvals = await list_scan_approvals(self._session, scan.id)
        patches = list(
            (
                await self._session.scalars(
                    select(PatchRecord)
                    .where(PatchRecord.scan_id == scan.id)
                    .order_by(PatchRecord.created_at)
                )
            ).all()
        )
        verification = list(
            (
                await self._session.scalars(
                    select(VerificationResult)
                    .where(VerificationResult.scan_id == scan.id)
                    .order_by(VerificationResult.created_at)
                )
            ).all()
        )
        return build_scan_detail(
            scan,
            project_name,
            counts.get(scan.id),
            list(runs),
            list(agent_runs),
            plan,
            approvals,
            patches,
            verification,
        )

    async def list_scans(
        self,
        owner_id: uuid.UUID,
        limit: int,
        offset: int,
        *,
        project_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> ScanListData:
        conditions = [Project.owner_id == owner_id]
        if project_id is not None:
            conditions.append(Scan.project_id == project_id)
        if status:
            conditions.append(Scan.status == status)
        total = await self._session.scalar(
            select(func.count())
            .select_from(Scan)
            .join(Project, Project.id == Scan.project_id)
            .where(*conditions)
        )
        rows = (
            await self._session.execute(
                select(Scan, Project.name)
                .join(Project, Project.id == Scan.project_id)
                .where(*conditions)
                .order_by(Scan.created_at.desc(), Scan.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        scans = [row[0] for row in rows]
        counts = await severity_counts_for_scans(
            self._session, [scan.id for scan in scans]
        )
        return ScanListData(
            items=[
                build_scan_summary(scan, project_name, counts.get(scan.id))
                for scan, project_name in rows
            ],
            total=int(total or 0),
            limit=limit,
            offset=offset,
        )

    async def list_project_scans(
        self, project_id: uuid.UUID, limit: int, offset: int
    ) -> ScanListData:
        await self._require_project(project_id)
        total = await self._session.scalar(
            select(func.count()).select_from(Scan).where(Scan.project_id == project_id)
        )
        project = await self._session.get(Project, project_id)
        project_name = project.name if project else "未知项目"
        scans = (
            await self._session.scalars(
                select(Scan)
                .where(Scan.project_id == project_id)
                .order_by(Scan.created_at.desc(), Scan.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        counts = await severity_counts_for_scans(
            self._session, [scan.id for scan in scans]
        )
        return ScanListData(
            items=[
                build_scan_summary(scan, project_name, counts.get(scan.id))
                for scan in scans
            ],
            total=int(total or 0),
            limit=limit,
            offset=offset,
        )

    async def list_findings(
        self,
        scan_id: uuid.UUID,
        *,
        severity: str | None,
        category: str | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> FindingsData:
        await self.get_scan(scan_id)
        conditions: list[Any] = [Finding.scan_id == scan_id]
        if severity:
            conditions.append(Finding.severity == severity)
        if category:
            conditions.append(Finding.category == category)
        if status:
            conditions.append(Finding.status == status)

        total = await self._session.scalar(
            select(func.count()).select_from(Finding).where(*conditions)
        )
        severity_order = case(
            {severity_name: rank for severity_name, rank in SEVERITY_ORDER.items()},
            value=Finding.severity,
            else_=99,
        )
        findings = (
            await self._session.scalars(
                select(Finding)
                .where(*conditions)
                .order_by(
                    severity_order,
                    Finding.file_path,
                    Finding.line_start,
                    Finding.title,
                )
                .limit(limit)
                .offset(offset)
            )
        ).all()
        severity_counts, category_counts = await self._scan_counts(scan_id)
        return FindingsData(
            items=[scan_to_finding(finding) for finding in findings],
            total=int(total or 0),
            limit=limit,
            offset=offset,
            severity_counts=severity_counts,
            category_counts=category_counts,
        )

    async def _scan_counts(
        self, scan_id: uuid.UUID
    ) -> tuple[dict[str, int], dict[str, int]]:
        severity_counts = empty_severity_counts()
        rows = await self._session.execute(
            select(Finding.severity, func.count())
            .where(Finding.scan_id == scan_id)
            .group_by(Finding.severity)
        )
        for severity, count in rows.all():
            if severity in severity_counts:
                severity_counts[severity] = int(count)

        category_counts: dict[str, int] = {}
        rows = await self._session.execute(
            select(Finding.category, func.count())
            .where(Finding.scan_id == scan_id)
            .group_by(Finding.category)
        )
        for category, count in rows.all():
            category_counts[category] = int(count)
        return severity_counts, category_counts
