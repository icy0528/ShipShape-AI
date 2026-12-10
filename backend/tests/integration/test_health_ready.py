"""Readiness probe tests against a real PostgreSQL instance."""

from __future__ import annotations

import httpx
import pytest

from app.main import create_app

pytestmark = pytest.mark.integration


async def test_ready_reports_database_and_schema(
    migrated_database, client: httpx.AsyncClient
) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["schema_revision"] == "0010_architecture_rules"
    assert body["ai_analysis_enabled"] is False
    assert body["duration_ms"] >= 0

    checks = {check["name"]: check for check in body["checks"]}
    assert checks["database"]["status"] == "ok"
    assert checks["database"]["latency_ms"] is not None
    assert checks["schema"]["status"] == "ok"
    assert "shipshape:shipshape" not in response.text


async def test_ready_returns_503_when_database_is_unreachable(test_settings) -> None:
    settings = test_settings.model_copy(
        update={
            "database_url": (
                "postgresql+asyncpg://shipshape:shipshape@127.0.0.1:59999/shipshape"
            )
        }
    )
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as async_client:
            response = await async_client.get("/health/ready")
            live_response = await async_client.get("/health/live")
    finally:
        await app.state.db.dispose()

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    checks = {check["name"]: check for check in body["checks"]}
    assert checks["database"]["status"] == "unavailable"
    assert checks["database"]["error"]
    assert "shipshape:shipshape" not in response.text
    assert "password" not in response.text.lower()

    # Liveness must stay independent from dependency health.
    assert live_response.status_code == 200
    assert live_response.json()["status"] == "alive"
