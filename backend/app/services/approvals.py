"""Approval records, decisions and action-hash validation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models.project import Project
from app.models.scan import (
    ApprovalRequest,
    AuditEvent,
    RemediationPlan,
    Scan,
)
from app.policies.engine import PolicyEvaluation, action_hash
from app.schemas.scan import ApprovalData, RemediationAction


def approval_to_data(approval: ApprovalRequest) -> ApprovalData:
    return ApprovalData(
        id=approval.id,
        scan_id=approval.scan_id,
        plan_id=approval.plan_id,
        plan_version=approval.plan_version,
        action_index=approval.action_index,
        action_hash=approval.action_hash,
        action_title=approval.action_title,
        action_snapshot=approval.action_snapshot,
        requested_by=approval.requested_by,
        status=approval.status,  # type: ignore[arg-type]
        decision=approval.decision,
        decided_by=approval.decided_by,
        decision_at=approval.decision_at,
        expires_at=approval.expires_at,
        created_at=approval.created_at,
    )


def _action(plan: RemediationPlan, index: int) -> RemediationAction | None:
    if index < 0 or index >= len(plan.actions or []):
        return None
    try:
        return RemediationAction.model_validate(plan.actions[index])
    except Exception:  # noqa: BLE001
        return None


async def create_or_reuse_approvals(
    session: AsyncSession,
    *,
    scan_id: uuid.UUID,
    plan: RemediationPlan,
    evaluation: PolicyEvaluation,
    expiry_minutes: int,
) -> list[ApprovalRequest]:
    now = datetime.now(UTC)
    current_hashes = {item.action_hash for item in evaluation.approval_items}

    existing = list(
        (
            await session.scalars(
                select(ApprovalRequest).where(ApprovalRequest.scan_id == scan_id)
            )
        ).all()
    )
    by_hash = {approval.action_hash: approval for approval in existing}
    for approval in existing:
        if approval.status == "pending" and approval.action_hash not in current_hashes:
            approval.status = "expired"
            approval.decision = "expired"
            approval.decision_at = now

    approvals: list[ApprovalRequest] = []
    for item in evaluation.approval_items:
        approval = by_hash.get(item.action_hash)
        if approval is not None and approval.status == "approved":
            approvals.append(approval)
            continue
        if approval is None:
            approval = ApprovalRequest(
                scan_id=scan_id,
                plan_id=plan.id,
                plan_version=plan.version,
                action_index=item.index,
                action_hash=item.action_hash,
                action_title=item.action.title,
                action_snapshot=item.action.model_dump(mode="json"),
                requested_by="system",
                status="pending",
                expires_at=now + timedelta(minutes=expiry_minutes),
            )
            session.add(approval)
        elif approval.status == "expired":
            approval.plan_id = plan.id
            approval.plan_version = plan.version
            approval.action_index = item.index
            approval.action_title = item.action.title
            approval.action_snapshot = item.action.model_dump(mode="json")
            approval.status = "pending"
            approval.decision = None
            approval.decided_by = None
            approval.decision_at = None
            approval.expires_at = now + timedelta(minutes=expiry_minutes)
        approvals.append(approval)
    await session.commit()
    for approval in approvals:
        await session.refresh(approval)
    return approvals


async def list_scan_approvals(
    session: AsyncSession, scan_id: uuid.UUID
) -> list[ApprovalRequest]:
    return list(
        (
            await session.scalars(
                select(ApprovalRequest)
                .where(ApprovalRequest.scan_id == scan_id)
                .order_by(ApprovalRequest.action_index)
            )
        ).all()
    )


async def list_approvals(
    session: AsyncSession,
    owner_id: uuid.UUID,
    status: str | None = None,
) -> list[ApprovalRequest]:
    statement = (
        select(ApprovalRequest)
        .join(Scan, Scan.id == ApprovalRequest.scan_id)
        .join(Project, Project.id == Scan.project_id)
        .where(Project.owner_id == owner_id)
        .order_by(ApprovalRequest.created_at.desc())
        .limit(200)
    )
    if status:
        statement = statement.where(ApprovalRequest.status == status)
    return list((await session.scalars(statement)).all())


async def decide_approval(
    session: AsyncSession,
    *,
    approval_id: uuid.UUID,
    decision: str,
    actor_id: uuid.UUID,
    decided_by: str,
    reason: str | None,
) -> ApprovalRequest:
    approval = await session.get(ApprovalRequest, approval_id)
    if approval is None:
        raise NotFoundError("审批请求不存在。", code="approval_not_found")
    now = datetime.now(UTC)
    if approval.status != "pending":
        raise ConflictError(
            "审批请求已处理，不能重复决定。", code="approval_not_pending"
        )
    if approval.expires_at <= now:
        approval.status = "expired"
        approval.decision = "expired"
        approval.decision_at = now
        await session.commit()
        raise ConflictError("审批已过期。", code="approval_expired")

    plan = await session.get(RemediationPlan, approval.plan_id)
    if plan is None or plan.version != approval.plan_version:
        raise ConflictError(
            "修复计划已变化，审批失效。", code="approval_stale"
        )
    action = _action(plan, approval.action_index)
    if action is None:
        raise ConflictError(
            "修复动作已变化，审批失效。", code="approval_stale"
        )
    expected = action_hash(
        scan_id=approval.scan_id,
        plan_id=plan.id,
        plan_version=plan.version,
        index=approval.action_index,
        action=action,
    )
    if expected != approval.action_hash:
        raise ConflictError(
            "动作摘要与审批不一致，审批失效。", code="approval_stale"
        )

    approval.status = decision
    approval.decision = decision
    approval.decided_by = decided_by
    approval.decision_at = now
    session.add(
        AuditEvent(
            scan_id=approval.scan_id,
            actor_type="user",
            actor_id=str(actor_id),
            action=f"approval.{decision}",
            target_type="approval",
            target_id=str(approval.id),
            details={
                "reason": (reason or "")[:500],
                "action_hash": approval.action_hash,
                "actor_email": decided_by,
            },
        )
    )
    await session.commit()
    await session.refresh(approval)
    return approval


async def expire_pending(session: AsyncSession, scan_id: uuid.UUID) -> int:
    now = datetime.now(UTC)
    approvals = list(
        (
            await session.scalars(
                select(ApprovalRequest).where(
                    ApprovalRequest.scan_id == scan_id,
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.expires_at <= now,
                )
            )
        ).all()
    )
    for approval in approvals:
        approval.status = "expired"
        approval.decision = "expired"
        approval.decision_at = now
    if approvals:
        await session.commit()
    return len(approvals)


async def pending_count(session: AsyncSession, scan_id: uuid.UUID) -> int:
    approvals = await list_scan_approvals(session, scan_id)
    return sum(1 for approval in approvals if approval.status == "pending")


def require_decided(approvals: list[ApprovalRequest]) -> None:
    if any(approval.status == "pending" for approval in approvals):
        raise BadRequestError(
            "仍有待审批动作，不能恢复工作流。", code="approval_pending"
        )
