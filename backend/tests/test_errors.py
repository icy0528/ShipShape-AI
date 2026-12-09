"""Global error-handling tests."""

from __future__ import annotations

import httpx
import pytest

from app.main import create_app


async def test_unknown_route_returns_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "not_found"
    assert body["data"] is None
    assert body["meta"]["request_id"]
    assert response.headers["X-Request-ID"] == body["meta"]["request_id"]


async def test_validation_error_returns_field_details(app) -> None:
    @app.get("/_test/validate")
    async def _validate(item_id: int) -> dict:
        return {"item_id": item_id}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as async_client:
        response = await async_client.get("/_test/validate", params={"item_id": "abc"})

    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"][0]["field"] == "query.item_id"
    assert body["meta"]["request_id"]


async def test_unexpected_error_is_masked(client_app_factory) -> None:
    app = client_app_factory()
    secret = "super-secret-token-value"

    @app.get("/_test/boom")
    async def _boom() -> dict:
        raise RuntimeError(f"failure while using token={secret}")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as async_client:
        response = await async_client.get("/_test/boom")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert secret not in response.text


@pytest.fixture
async def client_app_factory(test_settings):
    created = []

    def factory():
        application = create_app(test_settings)
        created.append(application)
        return application

    yield factory

    for application in created:
        await application.state.db.dispose()


async def test_method_not_allowed_uses_envelope(client: httpx.AsyncClient) -> None:
    response = await client.post("/health/live")

    assert response.status_code == 405
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "http_error"
