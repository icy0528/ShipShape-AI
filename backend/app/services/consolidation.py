"""Deterministic consolidation of AI findings with tool evidence."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analyzers.base import (
    build_fingerprint,
    read_source_line,
    relative_project_path,
    sanitize_text,
)
from app.models.scan import Finding, ScanAgentRun
from app.schemas.scan import PatchProposal, RemediationAction

logger = logging.getLogger(__name__)

SEVERITY_CAP = {"critical": "medium", "high": "medium"}
MAX_INFERRED = 40


@dataclass
class ConsolidationOutcome:
    inserted: int
    duplicates: int
    rejected: int
    limitations: list[str]


def _normalize_key(file_path: str | None, line: int | None, category: str) -> tuple:
    return (file_path, line, category)


def _title_key(file_path: str | None, category: str, title: str) -> tuple:
    return (file_path, category, title.strip().lower()[:80])


async def consolidate_agent_findings(
    session: AsyncSession,
    *,
    scan_id: uuid.UUID,
    project_path: Path,
    agent_results: list[dict[str, Any]],
) -> ConsolidationOutcome:
    """Insert inferred findings that do not duplicate tool evidence.

    LLM severity cannot exceed ``medium`` and confidence cannot exceed
    ``medium``; both require human review. Deterministic findings are never
    modified.
    """

    await session.execute(
        delete(Finding).where(
            Finding.scan_id == scan_id,
            Finding.evidence_kind == "inferred",
        )
    )
    deterministic = list(
        (
            await session.scalars(
                select(Finding).where(
                    Finding.scan_id == scan_id,
                    Finding.evidence_kind == "deterministic",
                )
            )
        ).all()
    )
    seen_locations = {
        _normalize_key(item.file_path, item.line_start, item.category)
        for item in deterministic
        if item.file_path is not None or item.line_start is not None
    }
    seen_titles = {
        _title_key(item.file_path, item.category, item.title)
        for item in deterministic
    }

    inserted = 0
    duplicates = 0
    rejected = 0
    limitations: list[str] = []
    accepted_by_agent: dict[str, int] = {}

    for result in agent_results:
        if result.get("status") != "completed":
            continue
        agent_name = str(result.get("agent_name") or "unknown")
        for raw in result.get("findings") or []:
            if inserted >= MAX_INFERRED:
                limitations.append(
                    f"AI 推断发现超过 {MAX_INFERRED} 条上限，其余未入库。"
                )
                break
            if not isinstance(raw, dict):
                rejected += 1
                continue
            category = _category_for(agent_name)
            file_path = relative_project_path(raw.get("file_path"), project_path)
            line_start = _positive_int(raw.get("line_start"))
            line_end = _positive_int(raw.get("line_end")) or line_start
            if line_start and line_end and line_end < line_start:
                line_end = line_start
            if file_path is None and raw.get("file_path"):
                rejected += 1
                continue
            if (
                file_path
                and line_start
                and read_source_line(project_path, file_path, line_start) is None
            ):
                line_start = None
                line_end = None

            title = sanitize_text(str(raw.get("title") or ""), limit=300)
            if not title:
                rejected += 1
                continue
            location_key = (
                _normalize_key(file_path, line_start, category)
                if file_path is not None or line_start is not None
                else None
            )
            title_key = _title_key(file_path, category, title)
            if (
                location_key is not None
                and location_key in seen_locations
            ) or title_key in seen_titles:
                duplicates += 1
                continue

            severity = _cap_severity(str(raw.get("severity") or "low"))
            confidence = _cap_confidence(str(raw.get("confidence") or "low"))
            description = sanitize_text(
                str(raw.get("description") or "模型推断，未提供详细说明。"),
                limit=2000,
            )
            uncertainty = sanitize_text(
                str(raw.get("uncertainty") or ""), limit=500
            )
            description = (
                f"{description}\n\n模型推断，需人工复核。"
                + (f" 不确定性：{uncertainty}" if uncertainty else "")
            )
            fingerprint = build_fingerprint(
                "agent", agent_name, file_path, line_start, title
            )
            session.add(
                Finding(
                    scan_id=scan_id,
                    category=category,
                    severity=severity,
                    title=title,
                    description=description,
                    file_path=file_path,
                    line_start=line_start,
                    line_end=line_end,
                    evidence=sanitize_text(
                        str(raw.get("evidence") or ""), limit=1000
                    )
                    or None,
                    confidence=confidence,
                    impact=sanitize_text(
                        str(raw.get("impact") or "需人工复核影响。"), limit=1500
                    ),
                    recommended_action=sanitize_text(
                        str(raw.get("recommended_action") or "结合上下文人工修复。"),
                        limit=1500,
                    ),
                    auto_fix_allowed=False,
                    source_tool="llm",
                    source_agent=agent_name,
                    rule_id=f"{agent_name}.inference",
                    fingerprint=fingerprint,
                    evidence_kind="inferred",
                    status="open",
                )
            )
            if location_key is not None:
                seen_locations.add(location_key)
            seen_titles.add(title_key)
            inserted += 1
            accepted_by_agent[agent_name] = accepted_by_agent.get(agent_name, 0) + 1

    await session.commit()

    runs = list(
        (
            await session.scalars(
                select(ScanAgentRun).where(ScanAgentRun.scan_id == scan_id)
            )
        ).all()
    )
    for run in runs:
        accepted = accepted_by_agent.get(run.agent_name, 0)
        run.finding_count = accepted
    if duplicates:
        limitations.append(f"{duplicates} 条 AI 发现与既有证据重复，已合并忽略。")
    if rejected:
        limitations.append(f"{rejected} 条 AI 发现位置或结构无效，未入库。")
    await session.commit()
    return ConsolidationOutcome(
        inserted=inserted,
        duplicates=duplicates,
        rejected=rejected,
        limitations=limitations,
    )


def _category_for(agent_name: str) -> str:
    return {
        "security": "security",
        "architecture": "architecture",
        "reliability": "reliability",
        "deployment": "deployment",
    }.get(agent_name, "reliability")


def _cap_severity(value: str) -> str:
    normalized = value if value in {"critical", "high", "medium", "low", "info"} else "low"
    return SEVERITY_CAP.get(normalized, normalized)


def _cap_confidence(value: str) -> str:
    return "medium" if value == "high" else (value if value in {"medium", "low"} else "low")


def _positive_int(value: object) -> int | None:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def action_for_finding(
    finding: Finding, patch: PatchProposal | None = None
) -> RemediationAction:
    # Architecture findings are high-risk refactors: approval confirms the
    # manual plan only and never applies a patch to the project.
    approval_required = (
        patch is None
        and finding.source_tool == "structure"
        and finding.category == "architecture"
    )
    if patch:
        strategy = (
            "在隔离副本中移除该行未使用导入；审批通过后执行，原始项目保持不变。"
        )
        side_effects = [
            "补丁只应用于隔离工作副本；原始项目保持不变。",
            "应用前需要审批；失败时保留失败记录。",
        ]
        test_plan = [
            "运行固定编译检查。",
            "如果项目包含测试，在隔离副本中运行 pytest。",
            "对修改文件重新运行 Ruff。",
        ]
        rollback_plan = "在隔离副本中应用补丁；原始项目保留用于回滚。"
    elif approval_required:
        strategy = finding.recommended_action
        side_effects = [
            "批准只确认人工修复方案，不会修改任何文件或自动重构。",
            "修复需由人工实施，并重新扫描确认该结构发现不再出现。",
        ]
        test_plan = [
            "按方案由人工完成结构调整。",
            "重新扫描项目，确认该架构发现已消除。",
        ]
        rollback_plan = "修复前使用版本控制保留基线；本系统不执行自动回滚。"
    else:
        strategy = finding.recommended_action
        side_effects = [
            "计划本身不修改文件；获批后才在隔离副本执行。",
            "没有安全的结构化补丁，需人工处理。",
        ]
        test_plan = ["需要人工修改并重新扫描。"]
        rollback_plan = "在隔离副本中应用补丁；原始项目保留用于回滚。"
    return RemediationAction(
        finding_id=str(finding.id),
        title=finding.title,
        severity=finding.severity,  # type: ignore[arg-type]
        category=finding.category,
        source_tool=finding.source_tool,
        rule_id=finding.rule_id,
        target_files=[finding.file_path] if finding.file_path else [],
        strategy=strategy,
        side_effects=side_effects,
        required_permission="L2"
        if patch
        else ("manual_approval" if approval_required else "manual"),
        test_plan=test_plan,
        rollback_plan=rollback_plan,
        auto_fix_allowed=patch is not None,
        approval_required=approval_required,
        patch=patch,
    )
