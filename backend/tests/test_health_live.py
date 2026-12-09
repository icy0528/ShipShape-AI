"""Liveness probe tests (no database required)."""

from __future__ import annotations

from datetime import datetime

import httpx


async def test_live_returns_process_status(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "alive"
    assert body["service"] == "ShipShape AI"
    assert body["version"] == "0.7.0"
    assert body["environment"] == "test"
    assert body["phase"] == "Phase 7"
    assert body["request_id"]
    parsed = datetime.fromisoformat(body["timestamp"])
    assert parsed.tzinfo is not None


async def test_live_echoes_request_id(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live", headers={"X-Request-ID": "abc-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "abc-123"
    assert response.json()["request_id"] == "abc-123"
    assert float(response.headers["X-Response-Time-ms"]) >= 0


async def test_live_generates_request_id_when_missing(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")

    generated = response.headers["X-Request-ID"]
    assert generated
    assert generated == response.json()["request_id"]
