"""Liveness and readiness probes.

Paths are intentionally fixed (``/health/live``, ``/health/ready``) and are not
prefixed with the API version so probes stay stable across versions.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import get_app_settings, get_database
from app.core.config import Settings
from app.core.responses import get_request_id
from app.db.session import Database
from app.schemas.health import LiveHealth, ReadyHealth
from app.services.health_service import HealthService

router = APIRouter(tags=["health"])


@router.get(
    "/health/live",
    response_model=LiveHealth,
    summary="Process liveness probe",
    description="Returns success while the process is able to serve HTTP.",
)
async def live_health(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    database: Database = Depends(get_database),
) -> LiveHealth:
    service = HealthService(settings, database)
    return service.live(get_request_id(request) or "-")


@router.get(
    "/health/ready",
    response_model=ReadyHealth,
    summary="Dependency readiness probe",
    description=(
        "Runs a real, time-boxed PostgreSQL query and reports the applied "
        "Alembic revision. Returns HTTP 503 when a dependency is unavailable."
    ),
    responses={503: {"model": ReadyHealth, "description": "A dependency is unavailable"}},
)
async def ready_health(
    response: Response,
    settings: Settings = Depends(get_app_settings),
    database: Database = Depends(get_database),
) -> ReadyHealth:
    payload, status_code = await HealthService(settings, database).ready()
    response.status_code = status_code
    return payload
