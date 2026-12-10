"""Architecture convention API and scan integration tests."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import text

from app.services.scan_runner import ScanRunner
from tests.helpers import build_zip, layered_python_project


@pytest.fixture(autouse=True)
async def clean_architecture_data(app) -> None:
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scan_analyzer_runs"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def upload_project(client: httpx.AsyncClient) -> str:
    response = await client.post(
        "/api/v1/projects",
        data={"name": "layered"},
        files={
            "archive": (
                "project.zip",
                build_zip(layered_python_project()),
                "application/zip",
            )
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


async def scan_project(client: httpx.AsyncClient, app, settings, project_id: str) -> str:
    created = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert created.status_code == 202, created.text
    scan_id = created.json()["data"]["id"]
    runner = ScanRunner(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.analyzer_registry,
    )
    await runner.run(uuid.UUID(scan_id))
    return scan_id


async def structure_findings(
    client: httpx.AsyncClient, scan_id: str
) -> list[dict]:
    response = await client.get(f"/api/v1/scans/{scan_id}/findings?limit=100")
    assert response.status_code == 200, response.text
    return [
        item
        for item in response.json()["data"]["items"]
        if item["source_tool"] == "structure"
    ]


async def test_default_rules_are_builtin_suggestions(
    client: httpx.AsyncClient,
) -> None:
    project_id = await upload_project(client)

    response = await client.get(
        f"/api/v1/projects/{project_id}/architecture-rules"
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["exists"] is False
    assert data["status"] == "draft"
    assert data["version"] == 0
    assert ["controller", "repository"] in data["forbidden_edges"]
    assert data["inferred_layers"] == []


async def test_draft_and_confirmed_rules_change_scan_judgement(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_project(client)
    payload = {
        "architecture_type": "custom",
        "layers": {
            "controller": ["app/api"],
            "repository": ["app/repositories"],
        },
        "allowed_edges": [],
        "forbidden_edges": [["controller", "repository"]],
    }

    saved = await client.put(
        f"/api/v1/projects/{project_id}/architecture-rules", json=payload
    )
    assert saved.status_code == 200, saved.text
    draft = saved.json()["data"]
    assert draft["exists"] is True
    assert draft["status"] == "draft"
    assert draft["version"] == 0

    first_scan = await scan_project(client, app, test_settings, project_id)
    draft_findings = [
        item
        for item in await structure_findings(client, first_scan)
        if item["rule_id"] == "arch.layer.forbidden_dependency"
    ]
    assert draft_findings
    assert draft_findings[0]["details"]["confirmed"] is False
    assert draft_findings[0]["details"]["config_version"] == 0

    rules = await client.get(
        f"/api/v1/projects/{project_id}/architecture-rules"
    )
    assert set(rules.json()["data"]["inferred_layers"]) == {
        "controller",
        "repository",
        "service",
    }

    confirmed = await client.post(
        f"/api/v1/projects/{project_id}/architecture-rules/confirm"
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["data"]["status"] == "confirmed"
    assert confirmed.json()["data"]["version"] == 1

    second_scan = await scan_project(client, app, test_settings, project_id)
    confirmed_findings = [
        item
        for item in await structure_findings(client, second_scan)
        if item["rule_id"] == "arch.layer.forbidden_dependency"
    ]
    assert confirmed_findings
    assert confirmed_findings[0]["details"]["confirmed"] is True
    assert confirmed_findings[0]["details"]["config_version"] == 1
    assert confirmed_findings[0]["details"]["config"] == "project-confirmed"


async def test_overlapping_edges_are_rejected(client: httpx.AsyncClient) -> None:
    project_id = await upload_project(client)

    response = await client.put(
        f"/api/v1/projects/{project_id}/architecture-rules",
        json={
            "allowed_edges": [["controller", "repository"]],
            "forbidden_edges": [["controller", "repository"]],
        },
    )

    assert response.status_code == 422


async def test_confirm_requires_saved_draft(client: httpx.AsyncClient) -> None:
    project_id = await upload_project(client)

    response = await client.post(
        f"/api/v1/projects/{project_id}/architecture-rules/confirm"
    )

    assert response.status_code == 400
