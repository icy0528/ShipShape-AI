"""Execute a queued scan with deterministic analyzers."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import TYPE_CHECKING

from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analyzers.base import Analyzer, AnalyzerContext, AnalyzerResult, sanitize_text
from app.analyzers.registry import AnalyzerRegistry
from app.core.config import Settings
from app.models.architecture import ProjectArchitectureRule
from app.models.project import Project
from app.models.scan import (
    Finding,
    FindingStatus,
    Scan,
    ScanAnalyzerRun,
    ScanStatus,
)
from app.schemas.project import ProjectProfile
from app.services.architecture_rules import build_config
from app.services.project_storage import ProjectStorage
from app.services.scan_events import ScanEventService

if TYPE_CHECKING:
    from app.graph.workflow import WorkflowService

logger = logging.getLogger(__name__)

COMPLETED_STATUSES = {"completed", "partial"}


class ScanRunner:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        storage: ProjectStorage,
        registry: AnalyzerRegistry,
        workflow: WorkflowService | None = None,
        events: ScanEventService | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._storage = storage
        self._registry = registry
        self._workflow = workflow
        self._events = events or ScanEventService(session_factory)

    async def run(self, scan_id: uuid.UUID) -> None:
        try:
            claimed = await self._claim(scan_id)
            if not claimed:
                return
            await self._run_claimed(scan_id)
        except asyncio.CancelledError:
            logger.warning("scan %s interrupted by shutdown; it will be requeued", scan_id)
            raise
        except Exception as exc:  # noqa: BLE001 - a failed scan must be recorded
            logger.exception("scan %s failed", scan_id)
            await self._mark_failed(
                scan_id,
                sanitize_text(f"{type(exc).__name__}: {exc}", limit=400),
            )

    async def _claim(self, scan_id: uuid.UUID) -> bool:
        async with self._session_factory() as session:
            result = await session.execute(
                update(Scan)
                .where(Scan.id == scan_id, Scan.status == ScanStatus.queued.value)
                .values(
                    status=ScanStatus.running.value,
                    current_stage="preparing",
                    progress=5,
                    started_at=func.now(),
                    finished_at=None,
                    error_summary=None,
                    updated_at=func.now(),
                )
                .returning(Scan.id)
            )
            claimed = result.scalar_one_or_none()
            await session.commit()
        if claimed is not None:
            await self._events.emit(
                scan_id,
                "scan.stage_started",
                stage="preparing",
                status="running",
                summary="扫描任务已领取，开始确定性检查。",
            )
        return claimed is not None

    async def _run_claimed(self, scan_id: uuid.UUID) -> None:
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is None:
                return
            project = await session.get(Project, scan.project_id)
            if project is None:
                await self._finalize(
                    session,
                    scan_id,
                    status=ScanStatus.failed.value,
                    stage="failed",
                    progress=scan.progress,
                    error_summary="项目不存在，无法执行扫描。",
                )
                return

            try:
                profile = ProjectProfile.model_validate(project.profile)
            except ValidationError:
                await self._finalize(
                    session,
                    scan_id,
                    status=ScanStatus.failed.value,
                    stage="failed",
                    progress=scan.progress,
                    error_summary="项目技术画像无效，无法选择分析器。",
                )
                return

            project_path = (self._storage.root / project.source_path).resolve()
            root = self._storage.root.resolve()
            if not project_path.is_relative_to(root) or not project_path.is_dir():
                await self._finalize(
                    session,
                    scan_id,
                    status=ScanStatus.failed.value,
                    stage="failed",
                    progress=scan.progress,
                    error_summary="项目原始文件不可用，无法执行扫描。",
                )
                return

            await session.execute(delete(Finding).where(Finding.scan_id == scan_id))
            await session.execute(
                delete(ScanAnalyzerRun).where(ScanAnalyzerRun.scan_id == scan_id)
            )
            await session.commit()

            architecture_rule = await session.scalar(
                select(ProjectArchitectureRule).where(
                    ProjectArchitectureRule.project_id == project.id
                )
            )
            context = AnalyzerContext(
                project_path=project_path,
                profile=profile,
                timeout_seconds=min(
                    self._settings.scan_analyzer_timeout_seconds,
                    self._settings.scan_timeout_seconds,
                ),
                max_findings=self._settings.scan_max_findings_per_analyzer,
                structure_max_files=self._settings.structure_max_files,
                structure_min_duplicate_lines=(
                    self._settings.structure_min_duplicate_lines
                ),
                structure_max_duplicate_clusters=(
                    self._settings.structure_max_duplicate_clusters
                ),
                structure_max_dead_functions=(
                    self._settings.structure_max_dead_functions
                ),
                architecture=build_config(architecture_rule),
            )
            analyzers = self._registry.analyzers
            results: list[AnalyzerResult] = []
            total = max(len(analyzers), 1)

            for index, analyzer in enumerate(analyzers):
                start_progress = 10 + int(70 * index / total)
                await self._set_stage(
                    session, scan_id, f"running_{analyzer.name}", start_progress
                )
                if not analyzer.can_run(profile):
                    await self._record_skipped(
                        session,
                        scan_id,
                        analyzer,
                        "项目画像不包含该分析器支持的语言。",
                    )
                else:
                    result = await self._execute(analyzer, context)
                    await self._persist_result(session, scan_id, result)
                    results.append(result)
                progress = min(95, 10 + int(80 * (index + 1) / total))
                await self._set_stage(
                    session, scan_id, f"finished_{analyzer.name}", progress
                )

            completed = [item for item in results if item.status in COMPLETED_STATUSES]
            failures = [item for item in results if item.status == "failed"]
            ai_status = "disabled"
            ai_error: str | None = None

            outcome = None
            if completed and self._workflow is not None:
                outcome = await self._workflow.run(scan_id)
                ai_status = outcome.ai_status
                ai_error = outcome.ai_error
                if outcome.waiting:
                    await self._set_waiting(session, scan_id, ai_status, ai_error)
                    return
                if outcome.blocked:
                    blocked_by_policy = outcome.policy_status == "blocked"
                    await self._finalize(
                        session,
                        scan_id,
                        status=ScanStatus.blocked.value,
                        stage=(
                            "policy_blocked"
                            if blocked_by_policy
                            else "approval_rejected"
                        ),
                        progress=100,
                        error_summary=(
                            "策略引擎阻止了高风险动作，未执行任何补丁。"
                            if blocked_by_policy
                            else "审批被拒绝，未执行任何补丁。"
                        ),
                        ai_status=ai_status,
                        ai_error=ai_error,
                    )
                    return

            if completed:
                status = ScanStatus.completed.value
                stage = "completed"
                error_summary = self._failure_summary(failures)
            elif failures:
                status = ScanStatus.failed.value
                stage = "failed"
                error_summary = self._failure_summary(failures)
            else:
                status = ScanStatus.completed.value
                stage = "completed"
                error_summary = "没有可执行的分析器；当前项目或环境不满足扫描条件。"

            if outcome is not None and outcome.execution:
                execution = outcome.execution
                if execution.get("failed"):
                    stage = "verification_failed"
                    error_summary = _truncate(
                        "；".join(
                            part
                            for part in [
                                error_summary,
                                "补丁验证未通过；原始项目未被修改。",
                            ]
                            if part
                        ),
                        1000,
                    )
                elif execution.get("verified"):
                    stage = "verification_completed"

            if ai_error:
                error_summary = _truncate(
                    "；".join(
                        part
                        for part in [error_summary, f"AI 审查问题：{ai_error}"]
                        if part
                    ),
                    1000,
                )

            await self._finalize(
                session,
                scan_id,
                status=status,
                stage=stage,
                progress=100,
                error_summary=error_summary,
                ai_status=ai_status,
                ai_error=ai_error,
            )

    async def _execute(
        self, analyzer: Analyzer, context: AnalyzerContext
    ) -> AnalyzerResult:
        try:
            return await asyncio.to_thread(analyzer.analyze, context)
        except Exception as exc:  # noqa: BLE001 - isolate analyzer failures
            logger.exception("analyzer %s crashed", analyzer.name)
            return AnalyzerResult(
                tool_name=analyzer.name,
                status="failed",
                error_summary=sanitize_text(
                    f"{type(exc).__name__}: {exc}", limit=400
                ),
                limitations=list(analyzer.base_limitations),
            )

    async def _record_skipped(
        self,
        session: AsyncSession,
        scan_id: uuid.UUID,
        analyzer: Analyzer,
        reason: str,
    ) -> None:
        session.add(
            ScanAnalyzerRun(
                scan_id=scan_id,
                tool_name=analyzer.name,
                status="skipped",
                duration_ms=None,
                finding_count=0,
                error_summary=reason,
                limitations=list(analyzer.base_limitations),
            )
        )
        await session.commit()

    async def _persist_result(
        self, session: AsyncSession, scan_id: uuid.UUID, result: AnalyzerResult
    ) -> None:
        findings = result.findings
        raw_output = result.artifacts.get("raw_output")
        session.add(
            ScanAnalyzerRun(
                scan_id=scan_id,
                tool_name=result.tool_name,
                status=result.status,
                duration_ms=result.duration_ms,
                finding_count=len(findings),
                error_summary=_truncate(result.error_summary, 1000),
                limitations=list(result.limitations),
                raw_output=raw_output if isinstance(raw_output, dict) else {},
            )
        )
        profile = result.artifacts.get("profile")
        if result.tool_name == "structure" and isinstance(profile, dict):
            await session.execute(
                update(Scan)
                .where(Scan.id == scan_id)
                .values(structure_profile=profile, updated_at=func.now())
            )
        for draft in findings:
            session.add(
                Finding(
                    scan_id=scan_id,
                    category=draft.category,
                    severity=draft.severity,
                    title=_truncate(draft.title, 300) or "未命名问题",
                    description=draft.description,
                    file_path=_truncate(draft.file_path, 500),
                    line_start=draft.line_start,
                    line_end=draft.line_end,
                    evidence=draft.evidence,
                    confidence=draft.confidence,
                    impact=draft.impact,
                    recommended_action=draft.recommended_action,
                    auto_fix_allowed=draft.auto_fix_allowed,
                    source_tool=draft.source_tool,
                    source_agent=None,
                    rule_id=_truncate(draft.rule_id, 80) or "unknown",
                    fingerprint=draft.fingerprint,
                    evidence_kind="deterministic",
                    status=FindingStatus.open.value,
                    details=draft.details or {},
                )
            )
        await session.commit()
        if findings:
            await self._events.emit(
                scan_id,
                "scan.finding_created",
                stage=f"running_{result.tool_name}",
                status="completed",
                summary=f"{result.tool_name} 产生 {len(findings)} 条确定性发现。",
                payload={
                    "tool": result.tool_name,
                    "count": len(findings),
                    "source": "deterministic",
                },
            )

    async def _set_waiting(
        self,
        session: AsyncSession,
        scan_id: uuid.UUID,
        ai_status: str,
        ai_error: str | None,
    ) -> None:
        await session.execute(
            update(Scan)
            .where(Scan.id == scan_id)
            .values(
                status=ScanStatus.waiting_for_approval.value,
                current_stage="waiting_for_approval",
                progress=99,
                finished_at=None,
                ai_status=ai_status,
                ai_error=_truncate(ai_error, 1000),
                updated_at=func.now(),
            )
        )
        await session.commit()

    async def _set_stage(
        self,
        session: AsyncSession,
        scan_id: uuid.UUID,
        stage: str,
        progress: int,
        *,
        event_status: str = "running",
    ) -> None:
        await session.execute(
            update(Scan)
            .where(Scan.id == scan_id)
            .values(
                current_stage=stage,
                progress=max(0, min(100, progress)),
                updated_at=func.now(),
            )
        )
        await session.commit()
        event_type = (
            "scan.stage_started"
            if stage.startswith("running_") or stage == "preparing"
            else "scan.stage_completed"
        )
        await self._events.emit(
            scan_id,
            event_type,
            stage=stage,
            status=event_status,
            summary=(
                f"开始 {stage}。"
                if event_type == "scan.stage_started"
                else f"{stage} 完成（{event_status}）。"
            ),
        )

    async def _finalize(
        self,
        session: AsyncSession,
        scan_id: uuid.UUID,
        *,
        status: str,
        stage: str,
        progress: int,
        error_summary: str | None,
        ai_status: str = "disabled",
        ai_error: str | None = None,
    ) -> None:
        await session.execute(
            update(Scan)
            .where(Scan.id == scan_id)
            .values(
                status=status,
                current_stage=stage,
                progress=max(0, min(100, progress)),
                error_summary=_truncate(error_summary, 1000),
                ai_status=ai_status,
                ai_error=_truncate(ai_error, 1000),
                finished_at=func.now(),
                updated_at=func.now(),
            )
        )
        await session.commit()
        if status == ScanStatus.completed.value:
            event_type = "scan.completed"
        elif status == ScanStatus.blocked.value:
            event_type = "scan.blocked"
        else:
            event_type = "scan.failed"
        await self._events.emit(
            scan_id,
            event_type,
            stage=stage,
            status=status,
            summary=(
                "扫描完成。" if status == ScanStatus.completed.value else "扫描失败。"
            ),
            payload={"ai_status": ai_status},
        )

    async def _mark_failed(self, scan_id: uuid.UUID, message: str) -> None:
        try:
            async with self._session_factory() as session:
                await self._finalize(
                    session,
                    scan_id,
                    status=ScanStatus.failed.value,
                    stage="failed",
                    progress=100,
                    error_summary=f"扫描执行异常：{message}",
                )
        except Exception:  # pragma: no cover - last-resort logging
            logger.exception("could not mark scan %s as failed", scan_id)

    @staticmethod
    def _failure_summary(failures: list[AnalyzerResult]) -> str | None:
        if not failures:
            return None
        parts = [
            f"{item.tool_name}: {item.error_summary or '执行失败'}" for item in failures
        ]
        return _truncate("；".join(parts), 1000)


def _truncate(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    return value[:limit]
