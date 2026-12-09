"""Object-level authorization helpers.

All helpers return 404 for resources outside the current user's ownership so
callers cannot distinguish "not found" from "belongs to another user".
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.audit import record_security_event
from app.core.errors import NotFoundError
from app.models.project import Project
from app.models.scan import ApprovalRequest, Scan
from app.models.user import User


async def require_project(
    session: AsyncSession, project_id: uuid.UUID, user: User
) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == user.id,
        )
    )
    if project is None:
        await record_security_event(
            session,
            action="authz.project",
            target_type="project",
            target_id=str(project_id),
            result="denied",
            actor_id=user.id,
        )
        raise NotFoundError("项目不存在。", code="project_not_found")
    return project


async def require_scan(
    session: AsyncSession, scan_id: uuid.UUID, user: User
) -> Scan:
    scan = await session.scalar(
        select(Scan)
        .join(Project, Project.id == Scan.project_id)
        .where(
            Scan.id == scan_id,
            Project.owner_id == user.id,
        )
    )
    if scan is None:
        await record_security_event(
            session,
            action="authz.scan",
            target_type="scan",
            target_id=str(scan_id),
            result="denied",
            actor_id=user.id,
        )
        raise NotFoundError("扫描不存在。", code="scan_not_found")
    return scan


async def require_approval(
    session: AsyncSession, approval_id: uuid.UUID, user: User
) -> ApprovalRequest:
    approval = await session.scalar(
        select(ApprovalRequest)
        .join(Scan, Scan.id == ApprovalRequest.scan_id)
        .join(Project, Project.id == Scan.project_id)
        .where(
            ApprovalRequest.id == approval_id,
            Project.owner_id == user.id,
        )
    )
    if approval is None:
        await record_security_event(
            session,
            action="authz.approval",
            target_type="approval",
            target_id=str(approval_id),
            result="denied",
            actor_id=user.id,
        )
        raise NotFoundError("审批请求不存在。", code="approval_not_found")
    return approval
