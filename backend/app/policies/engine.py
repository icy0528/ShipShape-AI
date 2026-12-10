"""Deterministic policy gate for remediation actions.

The LLM never decides permissions. Phase 5 is intentionally conservative:
every executable structured patch requires explicit approval (L2). Actions
without a safe patch remain manual and never execute.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.analyzers.base import relative_project_path
from app.models.scan import RemediationPlan
from app.schemas.scan import PatchProposal, RemediationAction

BLOCKED_FILES = {".env", ".env.local", "id_rsa", "id_ed25519"}
BLOCKED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
BLOCKED_PARTS = {".git"}


@dataclass(frozen=True)
class PolicyItem:
    index: int
    action: RemediationAction
    action_hash: str
    level: str
    executable: bool
    requires_approval: bool
    reason: str


@dataclass(frozen=True)
class PolicyEvaluation:
    items: list[PolicyItem]
    executable: list[PolicyItem]
    forbidden: list[PolicyItem]

    @property
    def requires_approval(self) -> bool:
        return any(item.requires_approval for item in self.items)

    @property
    def approval_items(self) -> list[PolicyItem]:
        """Executable patches plus manual structural plans needing sign-off."""

        return [item for item in self.items if item.requires_approval]


def action_hash(
    *,
    scan_id: uuid.UUID,
    plan_id: uuid.UUID,
    plan_version: int,
    index: int,
    action: RemediationAction,
) -> str:
    payload = {
        "scan_id": str(scan_id),
        "plan_id": str(plan_id),
        "plan_version": plan_version,
        "index": index,
        "finding_id": action.finding_id,
        "patch": action.patch.model_dump() if action.patch else None,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate_plan(
    *,
    scan_id: uuid.UUID,
    plan: RemediationPlan,
    project_path: Path,
) -> PolicyEvaluation:
    items: list[PolicyItem] = []
    for index, raw in enumerate(plan.actions or []):
        action = RemediationAction.model_validate(raw)
        if action.patch is None:
            manual_approval = action.approval_required
            items.append(
                PolicyItem(
                    index=index,
                    action=action,
                    action_hash=action_hash(
                        scan_id=scan_id,
                        plan_id=plan.id,
                        plan_version=plan.version,
                        index=index,
                        action=action,
                    ),
                    level="manual_approval" if manual_approval else "manual",
                    executable=False,
                    requires_approval=manual_approval,
                    reason=(
                        "架构类结构修复为人工方案，需确认后由人工实施；"
                        "系统不会修改代码。"
                        if manual_approval
                        else "没有安全的结构化补丁，需人工处理。"
                    ),
                )
            )
            continue

        reason = _validate_patch(action.patch, project_path)
        if reason:
            items.append(
                PolicyItem(
                    index=index,
                    action=action,
                    action_hash=action_hash(
                        scan_id=scan_id,
                        plan_id=plan.id,
                        plan_version=plan.version,
                        index=index,
                        action=action,
                    ),
                    level="L3",
                    executable=False,
                    requires_approval=False,
                    reason=reason,
                )
            )
            continue

        items.append(
            PolicyItem(
                index=index,
                action=action,
                action_hash=action_hash(
                    scan_id=scan_id,
                    plan_id=plan.id,
                    plan_version=plan.version,
                    index=index,
                    action=action,
                ),
                level="L2",
                executable=True,
                requires_approval=True,
                reason="结构化补丁必须在审批后应用于隔离副本。",
            )
        )

    return PolicyEvaluation(
        items=items,
        executable=[item for item in items if item.executable],
        forbidden=[item for item in items if item.level == "L3"],
    )


def _validate_patch(patch: PatchProposal, project_path: Path) -> str | None:
    relative = relative_project_path(patch.file_path, project_path)
    if relative is None:
        return "补丁路径不在项目目录内。"
    path = (project_path / relative).resolve()
    if not path.is_relative_to(project_path.resolve()) or not path.is_file():
        return "补丁目标文件不存在或越界。"
    if path.name in BLOCKED_FILES or path.suffix.lower() in BLOCKED_SUFFIXES:
        return "禁止修改凭据或私钥文件。"
    if any(part in BLOCKED_PARTS for part in path.relative_to(project_path).parts):
        return "禁止修改版本控制内部文件。"
    if patch.line_start < 1 or patch.line_end < patch.line_start:
        return "补丁行范围无效。"
    if len(patch.original_sha256) != 64:
        return "补丁缺少有效的原始文件摘要。"
    return None
