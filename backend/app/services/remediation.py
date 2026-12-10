"""Deterministic remediation plan generation (no file changes)."""

from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.base import relative_project_path
from app.models.scan import Finding, RemediationPlan
from app.schemas.scan import PatchProposal, RemediationAction, RemediationPlanData
from app.services.consolidation import action_for_finding

SIMPLE_IMPORT = re.compile(
    r"^\s*(?:from\s+[A-Za-z0-9_.]+\s+import\s+|import\s+)"
    r"[A-Za-z0-9_.]+(?:\s+as\s+\w+)?\s*$"
)

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
MAX_ACTIONS = 20


def plan_to_data(plan: RemediationPlan) -> RemediationPlanData:
    return RemediationPlanData(
        id=plan.id,
        scan_id=plan.scan_id,
        version=plan.version,
        title=plan.title,
        summary=plan.summary,
        actions=[RemediationAction.model_validate(action) for action in plan.actions],
        risk_level=plan.risk_level,
        status=plan.status,
        generator=plan.generator,
        created_at=plan.created_at,
    )


async def get_latest_plan(
    session: AsyncSession, scan_id: uuid.UUID
) -> RemediationPlan | None:
    return await session.scalar(
        select(RemediationPlan)
        .where(RemediationPlan.scan_id == scan_id)
        .order_by(RemediationPlan.version.desc())
        .limit(1)
    )


def build_safe_patch(
    finding: Finding, project_path: Path | None
) -> PatchProposal | None:
    """Only generate a patch for a single-line unused import.

    The change is intentionally narrow and still requires approval.
    """

    if project_path is None or finding.rule_id != "F401":
        return None
    if not finding.file_path or not finding.line_start:
        return None
    relative = relative_project_path(finding.file_path, project_path)
    if relative is None:
        return None
    path = (project_path / relative).resolve()
    if not path.is_relative_to(project_path.resolve()) or not path.is_file():
        return None
    if path.name == "__init__.py":
        return None
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    lines = text.splitlines(keepends=True)
    index = finding.line_start - 1
    if index < 0 or index >= len(lines):
        return None
    line = lines[index].strip()
    if not SIMPLE_IMPORT.fullmatch(line):
        return None
    return PatchProposal(
        file_path=relative,
        original_sha256=hashlib.sha256(raw).hexdigest(),
        line_start=finding.line_start,
        line_end=finding.line_start,
        replacement="",
        summary=f"移除未使用的导入：{line[:120]}",
    )


async def generate_plan(
    session: AsyncSession,
    scan_id: uuid.UUID,
    project_path: Path | None = None,
) -> RemediationPlan:
    severity_order = case(
        {severity: rank for severity, rank in SEVERITY_RANK.items()},
        value=Finding.severity,
        else_=99,
    )
    findings = list(
        (
            await session.scalars(
                select(Finding)
                .where(Finding.scan_id == scan_id, Finding.status == "open")
                .order_by(severity_order, Finding.file_path, Finding.line_start)
                .limit(MAX_ACTIONS)
            )
        ).all()
    )
    current = await session.scalar(
        select(func.max(RemediationPlan.version)).where(
            RemediationPlan.scan_id == scan_id
        )
    )
    version = int(current or 0) + 1
    patched_files: set[str] = set()
    actions = []
    for finding in findings:
        patch = build_safe_patch(finding, project_path)
        if patch is not None:
            if patch.file_path in patched_files:
                patch = None
            else:
                patched_files.add(patch.file_path)
        actions.append(action_for_finding(finding, patch))
    risk_level = (
        min(
            (finding.severity for finding in findings),
            key=lambda item: SEVERITY_RANK.get(item, 99),
        )
        if findings
        else "info"
    )
    inferred = sum(1 for finding in findings if finding.evidence_kind == "inferred")
    manual_approvals = sum(1 for action in actions if action.approval_required)
    summary = (
        f"基于 {len(findings)} 项发现生成 {len(actions)} 个动作建议"
        + (f"（其中 {inferred} 项来自模型推断）" if inferred else "")
        + (
            f"；{manual_approvals} 个架构类人工方案需审批确认，确认后不会自动修改代码"
            if manual_approvals
            else ""
        )
        + "。生成计划不会修改代码；获批的补丁才在隔离副本中执行并验证。"
    )
    plan = RemediationPlan(
        scan_id=scan_id,
        version=version,
        title=f"修复计划 v{version}",
        summary=summary,
        actions=[action.model_dump() for action in actions],
        risk_level=risk_level,
        status="proposed",
        generator="deterministic_rules",
    )
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return plan
