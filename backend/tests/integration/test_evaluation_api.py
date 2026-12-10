"""Evaluation API integration tests."""

from __future__ import annotations

import httpx

from tests.conftest import requires_database

pytestmark = requires_database


async def test_structure_evaluation_endpoint(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/evaluation/structure")

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["dataset"] == "structure-rules-v1"
    assert data["samples"] == 8
    assert data["precision"] == 1.0
    assert data["recall"] == 1.0
    assert len(data["rules"]) >= 7
    assert {item["category"] for item in data["categories"]} == {
        "architecture",
        "maintainability",
    }
    assert data["sample_results"]


async def test_structure_evaluation_requires_auth(
    anon_client: httpx.AsyncClient,
) -> None:
    response = await anon_client.get("/api/v1/evaluation/structure")

    assert response.status_code == 401
