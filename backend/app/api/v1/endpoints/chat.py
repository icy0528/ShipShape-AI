"""Authenticated, project/scan-scoped AI assistant endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.authorization import require_project, require_scan
from app.api.deps import get_current_user, get_session
from app.core.errors import NotFoundError
from app.core.responses import success_envelope
from app.models.project import Project
from app.models.user import User
from app.schemas.chat import ChatRequest, ChatThreadData
from app.schemas.common import ApiResponse
from app.services.chat_service import (
    ask,
    load_thread,
    thread_to_data,
)

router = APIRouter(prefix="/projects", tags=["chat"])


async def _scan_for_project(
    session: AsyncSession,
    *,
    project: Project,
    scan_id: uuid.UUID,
    user: User,
):
    scan = await require_scan(session, scan_id, user)
    if scan.project_id != project.id:
        raise NotFoundError("扫描不存在。", code="scan_not_found")
    return scan


@router.get(
    "/{project_id}/chat",
    response_model=ApiResponse[ChatThreadData | None],
    summary="Get the current project/scan conversation",
)
async def get_chat(
    request: Request,
    project_id: str,
    scan_id: uuid.UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _project_id(project_id)
    project = await require_project(session, project_uuid, user)
    if scan_id is not None:
        await _scan_for_project(
            session, project=project, scan_id=scan_id, user=user
        )
    thread = await load_thread(
        session,
        project_id=project.id,
        scan_id=scan_id,
        user_id=user.id,
    )
    data = await thread_to_data(session, thread) if thread else None
    return success_envelope(
        data.model_dump(mode="json") if data else None,
        request=request,
    )


@router.post(
    "/{project_id}/chat",
    response_model=ApiResponse[ChatThreadData],
    summary="Ask the project assistant (non-streaming, persisted)",
)
async def post_chat(
    request: Request,
    project_id: str,
    payload: ChatRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _project_id(project_id)
    project = await require_project(session, project_uuid, user)
    scan = None
    if payload.scan_id is not None:
        scan = await _scan_for_project(
            session,
            project=project,
            scan_id=payload.scan_id,
            user=user,
        )
    data = await ask(
        session,
        project=project,
        scan=scan,
        finding_id=payload.finding_id,
        user_id=user.id,
        question=payload.message.strip(),
        provider=request.app.state.llm_provider,
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


def _project_id(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise NotFoundError("项目不存在。", code="project_not_found") from exc
