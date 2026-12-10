"""Project import and read endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.authorization import require_project
from app.api.deps import (
    get_app_settings,
    get_current_user,
    get_project_storage,
    get_session,
)
from app.core.config import Settings
from app.core.errors import NotFoundError
from app.core.responses import success_envelope
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.project import (
    ArchitectureRuleData,
    ArchitectureRuleUpdate,
    ProjectDetail,
    ProjectListData,
    ProjectProfile,
)
from app.services import architecture_rules as architecture_rules_service
from app.services.project_service import (
    ProjectService,
    project_to_detail,
)
from app.services.project_storage import ProjectStorage

router = APIRouter(prefix="/projects", tags=["projects"])


def _parse_project_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except (ValueError, AttributeError, TypeError):
        raise NotFoundError("项目不存在。", code="project_not_found") from None


def _service(session: AsyncSession, settings: Settings, storage: ProjectStorage) -> ProjectService:
    return ProjectService(session, settings, storage)


@router.post(
    "",
    status_code=201,
    response_model=ApiResponse[ProjectDetail],
    summary="Upload a ZIP project and detect its stack",
    description=(
        "Accepts a single .zip archive with a name and optional description. "
        "The archive is validated and extracted into an isolated project "
        "directory; no project code is executed."
    ),
)
async def create_project(
    request: Request,
    name: Annotated[str, Form(min_length=1, max_length=120)],
    archive: Annotated[UploadFile, File(description="Project ZIP archive")],
    description: Annotated[str | None, Form(max_length=2000)] = None,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    storage: ProjectStorage = Depends(get_project_storage),
    user: User = Depends(get_current_user),
) -> dict:
    project = await _service(session, settings, storage).create_from_zip(
        owner_id=user.id,
        name=name,
        description=description,
        upload=archive,
    )
    return success_envelope(project_to_detail(project).model_dump(mode="json"), request=request)


@router.get(
    "",
    response_model=ApiResponse[ProjectListData],
    summary="List imported projects",
)
async def list_projects(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    storage: ProjectStorage = Depends(get_project_storage),
    user: User = Depends(get_current_user),
) -> dict:
    data = await _service(session, settings, storage).list_projects(
        user.id, limit, offset
    )
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.get(
    "/{project_id}",
    response_model=ApiResponse[ProjectDetail],
    summary="Get a project with its technology profile",
)
async def get_project(
    request: Request,
    project_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    storage: ProjectStorage = Depends(get_project_storage),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _parse_project_id(project_id)
    await require_project(session, project_uuid, user)
    detail = await _service(session, settings, storage).get_detail(project_uuid)
    return success_envelope(detail.model_dump(mode="json"), request=request)


@router.get(
    "/{project_id}/profile",
    response_model=ApiResponse[ProjectProfile],
    summary="Get a project's technology profile",
)
async def get_project_profile(
    request: Request,
    project_id: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_app_settings),
    storage: ProjectStorage = Depends(get_project_storage),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _parse_project_id(project_id)
    await require_project(session, project_uuid, user)
    profile = await _service(session, settings, storage).get_profile(project_uuid)
    return success_envelope(profile.model_dump(mode="json"), request=request)


@router.get(
    "/{project_id}/architecture-rules",
    response_model=ApiResponse[ArchitectureRuleData],
    summary="Get the project's architecture convention",
)
async def get_architecture_rules(
    request: Request,
    project_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _parse_project_id(project_id)
    await require_project(session, project_uuid, user)
    rule = await architecture_rules_service.get_rule(session, project_uuid)
    inferred = await architecture_rules_service.latest_inferred_layers(
        session, project_uuid
    )
    data = architecture_rules_service.rule_to_data(rule, project_uuid, inferred)
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.put(
    "/{project_id}/architecture-rules",
    response_model=ApiResponse[ArchitectureRuleData],
    summary="Save the architecture convention as a draft",
)
async def update_architecture_rules(
    request: Request,
    project_id: str,
    payload: ArchitectureRuleUpdate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _parse_project_id(project_id)
    await require_project(session, project_uuid, user)
    rule = await architecture_rules_service.save_draft(
        session, project_uuid, user.id, payload
    )
    inferred = await architecture_rules_service.latest_inferred_layers(
        session, project_uuid
    )
    data = architecture_rules_service.rule_to_data(rule, project_uuid, inferred)
    return success_envelope(data.model_dump(mode="json"), request=request)


@router.post(
    "/{project_id}/architecture-rules/confirm",
    response_model=ApiResponse[ArchitectureRuleData],
    summary="Confirm the draft so future scans judge violations",
)
async def confirm_architecture_rules(
    request: Request,
    project_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict:
    project_uuid = _parse_project_id(project_id)
    await require_project(session, project_uuid, user)
    rule = await architecture_rules_service.confirm(
        session, project_uuid, user.id
    )
    inferred = await architecture_rules_service.latest_inferred_layers(
        session, project_uuid
    )
    data = architecture_rules_service.rule_to_data(rule, project_uuid, inferred)
    return success_envelope(data.model_dump(mode="json"), request=request)
