"""System metadata endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.core.responses import success_envelope
from app.schemas.common import ApiResponse
from app.schemas.system import SystemInfo
from app.services.system_service import build_system_info

router = APIRouter(tags=["system"])


@router.get(
    "/system/info",
    response_model=ApiResponse[SystemInfo],
    summary="Describe this deployment and its current capabilities",
)
async def system_info(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> dict:
    info = build_system_info(settings)
    return success_envelope(info.model_dump(mode="json"), request=request)
