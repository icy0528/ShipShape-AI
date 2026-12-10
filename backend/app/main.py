"""FastAPI application factory.

This module only wires components together; business logic lives in
``app.services`` and the API layer.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.analyzers.registry import AnalyzerRegistry
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.core.responses import success_envelope
from app.db.session import Database
from app.execution.maintenance import cleanup_stale_workspaces
from app.graph.workflow import WorkflowService
from app.llm.provider import build_llm_provider
from app.services.project_storage import ProjectStorage
from app.services.scan_events import ScanEventService
from app.services.scan_worker import ScanWorker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    logger.info(
        "starting %s v%s (env=%s, phase=%s)",
        settings.app_name,
        settings.app_version,
        settings.app_env.value,
        settings.app_phase,
    )
    logger.info(
        "ai_analysis_enabled=%s provider=%s model=%s",
        app.state.llm_provider is not None,
        settings.llm_provider or "none",
        settings.llm_model or "none",
    )
    try:
        app.state.storage.ensure_ready()
        app.state.storage.cleanup_stale_temp()
    except OSError as exc:
        logger.error("project storage is not writable: %s", exc)

    if settings.workspace_cleanup_enabled:
        try:
            removed = cleanup_stale_workspaces(
                settings.workspace_root, settings.workspace_retention_hours
            )
            if removed:
                logger.info("cleaned %s stale workspace(s)", removed)
        except OSError as exc:
            logger.warning("workspace cleanup failed: %s", exc)

    if settings.is_production:
        logger.warning(
            "production mode: approvals are single-user and there is no "
            "authentication; do not expose this service to the public internet"
        )

    await app.state.scan_worker.start()
    try:
        yield
    finally:
        await app.state.scan_worker.stop()
        await app.state.db.dispose()
        logger.info("database engine disposed")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an application instance.

    ``settings`` is injectable so tests can point at an isolated database
    without mutating global state.
    """

    settings = settings or get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description=(
            "ShipShape AI engineering review platform. Phases 0–7 cover "
            "import, deterministic scanning, multi-agent audit, approval, "
            "isolated execution, verification, reports and hardening."
        ),
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_visible else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_visible else None,
    )

    app.state.settings = settings
    app.state.db = Database(settings)
    app.state.storage = ProjectStorage(settings.project_storage_root)
    app.state.analyzer_registry = AnalyzerRegistry(settings)
    app.state.llm_provider = build_llm_provider(settings)
    app.state.scan_events = ScanEventService(app.state.db.session_factory)
    app.state.workflow = WorkflowService(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.llm_provider,
        app.state.scan_events,
    )
    app.state.scan_worker = ScanWorker(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=app.state.workflow,
        events=app.state.scan_events,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Response-Time-ms"],
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", include_in_schema=False)
    async def root(request: Request) -> dict:
        return success_envelope(
            {
                "service": settings.app_name,
                "version": settings.app_version,
                "environment": settings.app_env.value,
                "phase": settings.app_phase,
                "docs": "/docs" if settings.docs_visible else None,
                "health": {"live": "/health/live", "ready": "/health/ready"},
                "api": settings.api_v1_prefix,
                "projects": f"{settings.api_v1_prefix}/projects",
                "scans": f"{settings.api_v1_prefix}/scans",
            },
            request=request,
        )

    return app


app = create_app()
