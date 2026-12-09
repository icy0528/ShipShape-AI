"""System info endpoint tests."""

from __future__ import annotations

import httpx

from app.core.config import Settings
from app.main import create_app


async def test_system_info_reports_phase3_capabilities(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/api/v1/system/info")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["version"] == "0.7.0"
    assert data["environment"] == "test"
    assert data["phase"] == "Phase 7"
    assert data["api_prefix"] == "/api/v1"
    assert data["database_driver"] == "postgresql+asyncpg"
    assert data["ai_analysis_enabled"] is False

    capabilities = {item["key"]: item for item in data["capabilities"]}
    assert capabilities["health"]["status"] == "available"
    assert capabilities["zip_import"]["status"] == "available"
    assert capabilities["stack_detection"]["status"] == "available"
    assert capabilities["deterministic_scan"]["status"] == "available"
    assert capabilities["multi_agent"]["status"] == "available"
    assert capabilities["approval_and_patch"]["status"] == "available"
    assert capabilities["report"]["status"] == "available"
    assert capabilities["production_hardening"]["status"] == "available"

    planned = {item["phase"] for item in data["roadmap"] if item["status"] == "planned"}
    completed = {
        item["phase"] for item in data["roadmap"] if item["status"] == "completed"
    }
    assert "Phase 2" in completed
    assert "Phase 3" in completed
    assert "Phase 4" in completed
    assert "Phase 5" in completed
    assert "Phase 6" in completed
    assert "Phase 7" in completed
    assert planned == set()
    assert data["limitations"]


async def test_system_info_reports_ai_enabled_without_leaking_key(
    test_settings,
) -> None:
    settings = Settings(
        _env_file=None,
        app_env=test_settings.app_env,
        database_url=test_settings.database_url,
        log_level="WARNING",
        llm_provider="openai",
        llm_model="gpt-4o-mini",
        llm_api_key="sk-must-not-leak-123456",
    )
    app = create_app(settings)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as async_client:
            response = await async_client.get("/api/v1/system/info")
    finally:
        await app.state.db.dispose()

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["ai_analysis_enabled"] is True
    assert data["llm_provider"] == "openai"
    assert data["llm_model"] == "gpt-4o-mini"
    assert "sk-must-not-leak" not in response.text


async def test_root_endpoint_lists_probes(client: httpx.AsyncClient) -> None:
    response = await client.get("/")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["health"]["live"] == "/health/live"
    assert body["data"]["health"]["ready"] == "/health/ready"
