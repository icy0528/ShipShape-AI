"""Phase 4 LangGraph workflow.

Deterministic tools run before the graph in ``ScanRunner``. The graph loads
those persisted results, runs four audit agents, consolidates findings and
generates a remediation plan. Phase 5 will extend this graph with policy gates
and approval interrupts.
"""

from __future__ import annotations

import asyncio
import logging
import operator
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.audit import AGENT_SPECS, AgentRunResult, AgentSpec, run_agent
from app.agents.context import build_project_context
from app.agents.structure_triage import run_structure_triage
from app.core.config import Settings
from app.execution.executor import RestrictedExecutor
from app.llm.base import LLMProvider
from app.models.project import Project
from app.models.scan import (
    ApprovalRequest,
    AuditEvent,
    Finding,
    RemediationPlan,
    Scan,
    ScanAgentRun,
)
from app.policies.engine import evaluate_plan
from app.schemas.project import ProjectProfile
from app.services.approvals import create_or_reuse_approvals, list_scan_approvals
from app.services.consolidation import consolidate_agent_findings
from app.services.project_storage import ProjectStorage
from app.services.remediation import generate_plan
from app.services.scan_events import ScanEventService

logger = logging.getLogger(__name__)


class WorkflowState(TypedDict, total=False):
    scan_id: str
    project_id: str
    project_name: str
    project_path: str
    profile: dict[str, Any]
    deterministic_findings: list[dict[str, Any]]
    structure_triage: dict[str, Any] | None
    agent_results: Annotated[list[dict[str, Any]], operator.add]
    consolidated: int
    plan_id: str
    policy_status: str
    approved_indices: list[int]
    execution: dict[str, Any]
    errors: Annotated[list[str], operator.add]


@dataclass
class WorkflowOutcome:
    ai_status: str
    ai_error: str | None
    agent_count: int
    consolidated: int
    plan_id: str | None
    failed_agents: int
    waiting: bool = False
    blocked: bool = False
    policy_status: str | None = None
    execution: dict[str, Any] | None = None


class WorkflowService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        storage: ProjectStorage,
        provider: LLMProvider | None,
        events: ScanEventService | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._storage = storage
        self._provider = provider
        self._events = events or ScanEventService(session_factory)

    async def run(self, scan_id: uuid.UUID) -> WorkflowOutcome:
        return await self._invoke(scan_id, resume=False)

    async def resume(self, scan_id: uuid.UUID) -> WorkflowOutcome:
        return await self._invoke(scan_id, resume=True)

    async def _invoke(self, scan_id: uuid.UUID, *, resume: bool) -> WorkflowOutcome:
        try:
            thread_id = await self._ensure_thread_id(scan_id)
            dsn = self._settings.database_url.replace(
                "postgresql+asyncpg://", "postgresql://", 1
            )
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
                await saver.setup()
                graph = self._build_graph(saver)
                graph_input = (
                    Command(resume={"acknowledged": True})
                    if resume
                    else {"scan_id": str(scan_id)}
                )
                final_state = await graph.ainvoke(
                    graph_input,
                    config={
                        "configurable": {"thread_id": thread_id},
                        "recursion_limit": 60,
                    },
                )
            results = list(final_state.get("agent_results") or [])
            ai_status, ai_error = self._aggregate_status(results)
            failed = sum(1 for item in results if item.get("status") == "failed")
            waiting = bool(final_state.get("__interrupt__"))
            policy_status = final_state.get("policy_status")
            blocked = policy_status in {"rejected", "blocked"}
            if waiting:
                return WorkflowOutcome(
                    ai_status=ai_status,
                    ai_error=ai_error,
                    agent_count=len(results),
                    consolidated=int(final_state.get("consolidated") or 0),
                    plan_id=final_state.get("plan_id"),
                    failed_agents=failed,
                    waiting=True,
                    policy_status=policy_status,
                )
            await self._update_scan_ai(scan_id, ai_status, ai_error)
            return WorkflowOutcome(
                ai_status=ai_status,
                ai_error=ai_error,
                agent_count=len(results),
                consolidated=int(final_state.get("consolidated") or 0),
                plan_id=final_state.get("plan_id"),
                failed_agents=failed,
                blocked=blocked,
                policy_status=policy_status,
                execution=final_state.get("execution"),
            )
        except Exception as exc:  # noqa: BLE001 - workflow failure must be visible
            logger.exception("AI workflow failed for scan %s", scan_id)
            message = f"{type(exc).__name__}: {str(exc)[:300]}"
            await self._update_scan_ai(scan_id, "failed", message)
            await self._emit(
                scan_id,
                "scan.stage_completed",
                stage="ai_workflow",
                status="failed",
                summary="AI 工作流执行失败；确定性扫描结果仍然保留。",
                payload={"error": message},
            )
            return WorkflowOutcome(
                ai_status="failed",
                ai_error=message,
                agent_count=0,
                consolidated=0,
                plan_id=None,
                failed_agents=0,
                blocked=False,
                policy_status="failed",
            )

    async def checkpoint_state(self, thread_id: str) -> dict[str, Any]:
        """Read persisted graph state for tests/diagnostics (no node execution)."""

        dsn = self._settings.database_url.replace(
            "postgresql+asyncpg://", "postgresql://", 1
        )
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            await saver.setup()
            graph = self._build_graph(saver)
            snapshot = await graph.aget_state(
                {"configurable": {"thread_id": thread_id}}
            )
            return dict(snapshot.values or {})

    async def _ensure_thread_id(self, scan_id: uuid.UUID) -> str:
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is None:
                raise RuntimeError("scan does not exist")
            if not scan.workflow_thread_id:
                scan.workflow_thread_id = str(uuid.uuid4())
                await session.commit()
            return scan.workflow_thread_id

    async def _update_scan_ai(
        self, scan_id: uuid.UUID, status: str, error: str | None
    ) -> None:
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is not None:
                scan.ai_status = status
                scan.ai_error = (error or "")[:1000] or None
                await session.commit()

    async def _emit(
        self,
        scan_id: uuid.UUID,
        event_type: str,
        *,
        stage: str,
        status: str,
        summary: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        await self._events.emit(
            scan_id,
            event_type,
            stage=stage,
            status=status,
            summary=summary,
            payload=payload,
        )

    def _build_graph(self, checkpointer: AsyncPostgresSaver):
        builder = StateGraph(WorkflowState)
        builder.add_node("intake_project", self._intake)
        builder.add_node("inspect_project", self._inspect)
        builder.add_node("run_deterministic_scans", self._load_deterministic)
        builder.add_node("structure_triage", self._structure_triage)
        builder.add_node("parallel_agent_audit", self._agent_stage)
        for spec in AGENT_SPECS:
            builder.add_node(f"agent_{spec.name}", self._agent_node(spec))
        builder.add_node("consolidate_findings", self._consolidate)
        builder.add_node("plan_remediation", self._plan)
        builder.add_node("policy_gate", self._policy)
        builder.add_node("execute_approved", self._execute)

        builder.add_edge(START, "intake_project")
        builder.add_edge("intake_project", "inspect_project")
        builder.add_edge("inspect_project", "run_deterministic_scans")
        builder.add_edge("run_deterministic_scans", "structure_triage")
        builder.add_edge("structure_triage", "parallel_agent_audit")
        builder.add_conditional_edges("parallel_agent_audit", self._fan_out)
        builder.add_edge(
            [f"agent_{spec.name}" for spec in AGENT_SPECS], "consolidate_findings"
        )
        builder.add_edge("consolidate_findings", "plan_remediation")
        builder.add_edge("plan_remediation", "policy_gate")
        builder.add_conditional_edges("policy_gate", self._after_policy)
        builder.add_edge("execute_approved", END)
        return builder.compile(checkpointer=checkpointer)

    @staticmethod
    def _after_policy(state: WorkflowState) -> str:
        return "execute_approved" if state.get("policy_status") == "approved" else END

    async def _intake(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is None:
                raise RuntimeError("scan does not exist")
            project = await session.get(Project, scan.project_id)
            if project is None:
                raise RuntimeError("project does not exist")
            scan.project_profile = project.profile
            scan.structure_triage = None
            await session.execute(
                delete(ScanAgentRun).where(ScanAgentRun.scan_id == scan_id)
            )
            await session.commit()
            profile = ProjectProfile.model_validate(project.profile)
            await self._set_stage(
                session, scan_id, "intake_project", 96, "intake_project", "completed"
            )
            return {
                "project_id": str(project.id),
                "project_name": project.name,
                "project_path": str((self._storage.root / project.source_path).resolve()),
                "profile": profile.model_dump(mode="json"),
            }

    async def _inspect(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        project_path = Path(state["project_path"])
        root = self._storage.root.resolve()
        if not project_path.is_relative_to(root) or not project_path.is_dir():
            raise RuntimeError("project files are unavailable")
        async with self._session_factory() as session:
            await self._set_stage(
                session, scan_id, "inspect_project", 96, "inspect_project", "completed"
            )
        return {}

    async def _load_deterministic(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        async with self._session_factory() as session:
            findings = (
                await session.scalars(
                    select(Finding).where(
                        Finding.scan_id == scan_id,
                        Finding.evidence_kind == "deterministic",
                    )
                )
            ).all()
            items = [
                {
                    "title": item.title,
                    "category": item.category,
                    "severity": item.severity,
                    "file_path": item.file_path,
                    "line_start": item.line_start,
                    "description": item.description,
                    "evidence": item.evidence,
                    "confidence": item.confidence,
                    "rule_id": item.rule_id,
                    "source_tool": item.source_tool,
                    "fingerprint": item.fingerprint,
                    "details": item.details or {},
                }
                for item in findings
            ]
            await self._set_stage(
                session,
                scan_id,
                "deterministic_results_loaded",
                96,
                "run_deterministic_scans",
                "completed",
                summary=f"已加载 {len(items)} 条确定性发现，进入结构解读与多 Agent 审查。",
            )
        return {"deterministic_findings": items}

    async def _structure_triage(self, state: WorkflowState) -> dict[str, Any]:
        """Classify structure findings with the LLM without touching them."""

        scan_id = uuid.UUID(state["scan_id"])
        structure_findings = [
            item
            for item in (state.get("deterministic_findings") or [])
            if str(item.get("source_tool") or "") == "structure"
        ]
        result = await run_structure_triage(
            self._provider,
            structure_findings,
            Path(state["project_path"]),
            self._settings,
        )
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is not None:
                scan.structure_triage = result
                await session.commit()
        await self._emit(
            scan_id,
            "scan.stage_completed",
            stage="structure_triage",
            status=str(result.get("status") or "completed"),
            summary=(
                f"结构发现 AI 解读：{result.get('status')}，"
                f"{len(result.get('items') or [])} 条已分类。"
            ),
            payload={"stats": result.get("stats") or {}},
        )
        return {"structure_triage": result}

    async def _agent_stage(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        async with self._session_factory() as session:
            await self._set_stage(
                session,
                scan_id,
                "parallel_agent_audit",
                97,
                "parallel_agent_audit",
                "running",
            )
        return {}

    def _fan_out(self, state: WorkflowState) -> list[Send]:
        payload = {
            "scan_id": state["scan_id"],
            "project_path": state["project_path"],
            "profile": state["profile"],
            "deterministic_findings": state.get("deterministic_findings", []),
        }
        return [
            Send(f"agent_{spec.name}", {**payload, "agent_name": spec.name})
            for spec in AGENT_SPECS
        ]

    def _agent_node(self, spec: AgentSpec):
        async def node(state: WorkflowState) -> dict[str, Any]:
            scan_id = uuid.UUID(state["scan_id"])
            project_path = Path(state["project_path"])
            profile = ProjectProfile.model_validate(state["profile"])
            try:
                context = await asyncio.to_thread(
                    build_project_context,
                    project_path,
                    profile,
                    state.get("deterministic_findings", []),
                    max_chars=self._settings.agent_max_context_chars,
                )
            except Exception as exc:  # noqa: BLE001
                context_text = ""
                context_error = f"context build failed: {type(exc).__name__}"
            else:
                context_text = context.text
                context_error = None

            if context_error:
                result = AgentRunResult(
                    agent_name=spec.name,
                    label=spec.label,
                    status="failed",
                    mode="ai",
                    findings=[],
                    summary="无法构建项目上下文。",
                    error_summary=context_error,
                    limitations=list(spec.base_limitations),
                    output={},
                )
            else:
                result = await run_agent(
                    spec,
                    self._provider,
                    context_text,
                    project_path,
                    self._settings,
                )

            async with self._session_factory() as session:
                session.add(
                    ScanAgentRun(
                        scan_id=scan_id,
                        agent_name=result.agent_name,
                        status=result.status,
                        mode=result.mode,
                        provider=result.provider,
                        model=result.model,
                        duration_ms=result.duration_ms,
                        summary=result.summary,
                        error_summary=result.error_summary,
                        finding_count=len(result.findings),
                        output=result.output,
                        limitations=result.limitations,
                    )
                )
                await session.commit()
                await self._set_stage(
                    session,
                    scan_id,
                    f"agent_{spec.name}",
                    97,
                    f"agent_{spec.name}",
                    result.status,
                    summary=f"{spec.label}：{result.status}，{len(result.findings)} 条建议。",
                    emit=False,
                )
            await self._emit(
                scan_id,
                "scan.stage_completed",
                stage=f"agent_{spec.name}",
                status=result.status,
                summary=f"{spec.label} 完成（{result.status}）。",
                payload={"agent": spec.name, "finding_count": len(result.findings)},
            )
            return {
                "agent_results": [
                    {
                        "agent_name": result.agent_name,
                        "label": result.label,
                        "status": result.status,
                        "mode": result.mode,
                        "summary": result.summary,
                        "error_summary": result.error_summary,
                        "limitations": result.limitations,
                        "findings": [finding.model_dump() for finding in result.findings],
                    }
                ]
            }

        return node

    async def _consolidate(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        project_path = Path(state["project_path"])
        async with self._session_factory() as session:
            outcome = await consolidate_agent_findings(
                session,
                scan_id=scan_id,
                project_path=project_path,
                agent_results=list(state.get("agent_results") or []),
            )
            await self._set_stage(
                session,
                scan_id,
                "consolidate_findings",
                98,
                "consolidate_findings",
                "completed",
                summary=(
                    f"归并完成：新增 {outcome.inserted} 条 AI 推断，"
                    f"忽略 {outcome.duplicates} 条重复。"
                ),
            )
        await self._emit(
            scan_id,
            "scan.finding_created",
            stage="consolidate_findings",
            status="completed",
            summary=f"新增 {outcome.inserted} 条 AI 推断发现。",
            payload={"count": outcome.inserted, "source": "agent"},
        )
        return {"consolidated": outcome.inserted}

    async def _plan(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        async with self._session_factory() as session:
            plan = await generate_plan(
                session, scan_id, Path(state.get("project_path", ""))
            )
            plan_id = str(plan.id)
            await self._set_stage(
                session,
                scan_id,
                "plan_remediation",
                99,
                "plan_remediation",
                "completed",
                summary=f"已生成修复计划 v{plan.version}（仅计划，不执行）。",
            )
        await self._emit(
            scan_id,
            "scan.stage_completed",
            stage="plan_remediation",
            status="completed",
            summary="修复计划已生成；尚未修改任何文件。",
            payload={"plan_id": plan_id},
        )
        return {"plan_id": plan_id}

    async def _policy(self, state: WorkflowState) -> dict[str, Any]:
        scan_id = uuid.UUID(state["scan_id"])
        project_path = Path(state["project_path"])
        await self._emit(
            scan_id,
            "scan.stage_started",
            stage="policy_gate",
            status="running",
            summary="策略引擎正在评估修复动作。",
        )

        pending: list[ApprovalRequest] = []
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is None:
                raise RuntimeError("scan does not exist")
            plan = await session.scalar(
                select(RemediationPlan)
                .where(RemediationPlan.scan_id == scan_id)
                .order_by(RemediationPlan.version.desc())
                .limit(1)
            )
            if plan is None:
                scan.current_stage = "policy_no_action"
                scan.progress = 99
                await session.commit()
                return {"policy_status": "no_action"}

            evaluation = evaluate_plan(
                scan_id=scan_id, plan=plan, project_path=project_path
            )
            if evaluation.forbidden:
                plan.status = "blocked"
                scan.status = "blocked"
                scan.current_stage = "policy_blocked"
                scan.progress = 99
                session.add(
                    AuditEvent(
                        scan_id=scan_id,
                        actor_type="system",
                        actor_id="policy",
                        action="policy.blocked",
                        target_type="plan",
                        target_id=str(plan.id),
                        details={
                            "reasons": [
                                item.reason for item in evaluation.forbidden
                            ][:5]
                        },
                    )
                )
                await session.commit()
                await self._emit(
                    scan_id,
                    "scan.stage_completed",
                    stage="policy_gate",
                    status="blocked",
                    summary="策略引擎阻止了计划中的高风险动作。",
                )
                return {"policy_status": "blocked"}

            if not evaluation.approval_items:
                plan.status = "manual_only"
                scan.current_stage = "policy_no_action"
                scan.progress = 99
                session.add(
                    AuditEvent(
                        scan_id=scan_id,
                        actor_type="system",
                        actor_id="policy",
                        action="policy.no_action",
                        target_type="plan",
                        target_id=str(plan.id),
                        details={"manual_actions": len(evaluation.items)},
                    )
                )
                await session.commit()
                return {"policy_status": "no_action"}

            approvals = await create_or_reuse_approvals(
                session,
                scan_id=scan_id,
                plan=plan,
                evaluation=evaluation,
                expiry_minutes=self._settings.approval_expiry_minutes,
            )
            pending = [item for item in approvals if item.status == "pending"]
            if pending:
                scan.status = "waiting_for_approval"
                scan.current_stage = "waiting_for_approval"
                scan.progress = 99
                scan.finished_at = None
                await session.commit()
                session.add(
                    AuditEvent(
                        scan_id=scan_id,
                        actor_type="system",
                        actor_id="policy",
                        action="approval.requested",
                        target_type="plan",
                        target_id=str(plan.id),
                        details={"count": len(pending)},
                    )
                )
                await session.commit()

        if pending:
            for approval in pending:
                await self._events.emit(
                    scan_id,
                    "scan.approval_required",
                    stage="waiting_for_approval",
                    status="pending",
                    summary=f"待审批：{approval.action_title}",
                    payload={
                        "approval_id": str(approval.id),
                        "action_hash": approval.action_hash,
                        "expires_at": approval.expires_at.isoformat(),
                    },
                )
            interrupt(
                {
                    "scan_id": str(scan_id),
                    "approval_ids": [str(item.id) for item in pending],
                    "status": "waiting",
                }
            )

        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            plan = await session.scalar(
                select(RemediationPlan)
                .where(RemediationPlan.scan_id == scan_id)
                .order_by(RemediationPlan.version.desc())
                .limit(1)
            )
            approvals = await list_scan_approvals(session, scan_id)
            if scan is None or plan is None:
                raise RuntimeError("scan or plan disappeared")
            current_hashes = {
                item.action_hash for item in evaluation.approval_items
            }
            if any(
                approval.status == "rejected"
                and approval.action_hash in current_hashes
                for approval in approvals
            ):
                plan.status = "rejected"
                scan.status = "blocked"
                scan.current_stage = "approval_rejected"
                scan.progress = 99
                await session.commit()
                await self._emit(
                    scan_id,
                    "scan.stage_completed",
                    stage="policy_gate",
                    status="rejected",
                    summary="审批被拒绝，未执行任何补丁。",
                )
                return {"policy_status": "rejected"}

            approved = [
                approval
                for approval in approvals
                if approval.status == "approved"
                and approval.action_hash in current_hashes
            ]
            if not approved:
                plan.status = "manual_only"
                scan.current_stage = "policy_no_action"
                await session.commit()
                return {"policy_status": "no_action"}

            executable_hashes = {
                item.action_hash for item in evaluation.executable
            }
            approved_executable = [
                approval
                for approval in approved
                if approval.action_hash in executable_hashes
            ]
            if not approved_executable:
                plan.status = "manual_approved"
                scan.current_stage = "manual_remediation_approved"
                scan.progress = 99
                session.add(
                    AuditEvent(
                        scan_id=scan_id,
                        actor_type="system",
                        actor_id="policy",
                        action="policy.manual_approved",
                        target_type="plan",
                        target_id=str(plan.id),
                        details={"approved": len(approved)},
                    )
                )
                await session.commit()
                await self._emit(
                    scan_id,
                    "scan.stage_completed",
                    stage="policy_gate",
                    status="manual_approved",
                    summary=(
                        f"{len(approved)} 个人工修复方案已确认；"
                        "未修改任何代码，请人工实施后重新扫描。"
                    ),
                )
                return {"policy_status": "manual_approved"}

            plan.status = "approved"
            scan.status = "running"
            scan.current_stage = "apply_patch"
            scan.progress = 99
            session.add(
                AuditEvent(
                    scan_id=scan_id,
                    actor_type="system",
                    actor_id="policy",
                    action="policy.approved",
                    target_type="plan",
                    target_id=str(plan.id),
                    details={"approved": len(approved)},
                )
            )
            await session.commit()
            await self._emit(
                scan_id,
                "scan.stage_completed",
                stage="policy_gate",
                status="approved",
                summary=f"{len(approved_executable)} 个补丁已获批准，进入隔离副本执行。",
            )
            return {
                "policy_status": "approved",
                "approved_indices": sorted(
                    approval.action_index
                    for approval in approved_executable
                ),
            }

    async def _execute(self, state: WorkflowState) -> dict[str, Any]:
        if state.get("policy_status") != "approved":
            return {}
        scan_id = uuid.UUID(state["scan_id"])
        project_path = Path(state["project_path"])
        profile = ProjectProfile.model_validate(state["profile"])
        executor = RestrictedExecutor(
            self._session_factory, self._settings, None
        )
        outcome = await executor.execute(
            scan_id=scan_id,
            project_path=project_path,
            profile=profile,
            action_indices=list(state.get("approved_indices") or []),
        )
        if outcome.applied:
            await self._emit(
                scan_id,
                "scan.patch_applied",
                stage="apply_patch",
                status="applied",
                summary=f"{outcome.applied} 个补丁已应用到隔离副本。",
                payload={
                    "changed_files": outcome.changed_files,
                    "verification": outcome.verification_summary,
                },
            )
        await self._emit(
            scan_id,
            "scan.verification_completed",
            stage="verification",
            status="passed" if outcome.failed == 0 else "failed",
            summary=outcome.verification_summary or "验证完成。",
            payload={
                "verified": outcome.verified,
                "failed": outcome.failed,
                "errors": outcome.errors[:5],
            },
        )
        async with self._session_factory() as session:
            scan = await session.get(Scan, scan_id)
            if scan is not None:
                scan.current_stage = (
                    "verification_failed"
                    if outcome.failed
                    else "verification_completed"
                )
                scan.progress = 99
                if outcome.failed:
                    scan.error_summary = (
                        "补丁验证未完全通过；原始项目未被修改。"
                    )[:1000]
                await session.commit()
        return {
            "execution": {
                "applied": outcome.applied,
                "verified": outcome.verified,
                "failed": outcome.failed,
                "skipped": outcome.skipped,
                "changed_files": outcome.changed_files,
                "errors": outcome.errors,
                "verification_summary": outcome.verification_summary,
            }
        }

    async def _set_stage(
        self,
        session: AsyncSession,
        scan_id: uuid.UUID,
        stage: str,
        progress: int,
        event_stage: str,
        event_status: str,
        *,
        summary: str | None = None,
        emit: bool = True,
    ) -> None:
        scan = await session.get(Scan, scan_id)
        if scan is not None:
            scan.current_stage = stage[:64]
            scan.progress = max(0, min(100, progress))
            await session.commit()
        if emit:
            await self._emit(
                scan_id,
                "scan.stage_completed",
                stage=event_stage,
                status=event_status,
                summary=summary or f"{stage} 完成。",
            )

    def _aggregate_status(
        self, results: list[dict[str, Any]]
    ) -> tuple[str, str | None]:
        if self._provider is None:
            return "disabled", None
        statuses = [item.get("status") for item in results]
        failed = [item for item in results if item.get("status") == "failed"]
        if not statuses:
            return "failed", "没有 Agent 产生结果。"
        if len(failed) == len(statuses):
            errors = [str(item.get("error_summary") or "") for item in failed]
            return "failed", "；".join(errors)[:1000] or "所有 Agent 均失败。"
        if failed:
            return "partial", f"{len(failed)} 个 Agent 失败；其余结果仍可用。"[:1000]
        return "completed", None


async def latest_plan_id(
    session: AsyncSession, scan_id: uuid.UUID
) -> RemediationPlan | None:
    return await session.scalar(
        select(RemediationPlan)
        .where(RemediationPlan.scan_id == scan_id)
        .order_by(RemediationPlan.version.desc())
        .limit(1)
    )
