"""Real scan history filtering and same-project version comparison."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import text

from app.models.scan import Finding, Scan
from tests.auth_helpers import auth_client, create_user_token
from tests.helpers import build_zip, unused_import_project


@pytest.fixture(autouse=True)
async def clean_history_data(app):
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM chat_messages"))
        await session.execute(text("DELETE FROM chat_threads"))
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def _project(client: httpx.AsyncClient, name: str) -> str:
    response = await client.post(
        "/api/v1/projects",
        data={"name": name},
        files={
            "archive": (
                "project.zip",
                build_zip(unused_import_project()),
                "application/zip",
            )
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _finding(scan_id: str, title: str, fingerprint: str) -> Finding:
    return Finding(
        scan_id=uuid.UUID(scan_id),
        category="security",
        severity="high",
        title=title,
        description=f"{title} description",
        file_path="app.py",
        line_start=1,
        confidence="high",
        impact="Potential impact.",
        recommended_action="Fix it.",
        source_tool="bandit",
        rule_id="B999",
        fingerprint=fingerprint,
        evidence_kind="deterministic",
        status="open",
    )


async def test_scan_list_filters_and_cross_user_guard(
    app, client: httpx.AsyncClient
) -> None:
    project_a = await _project(client, "history-a")
    project_b = await _project(client, "history-b")
    async with app.state.db.session_factory() as session:
        now = datetime.now(UTC)
        session.add_all(
            [
                Scan(
                    project_id=uuid.UUID(project_a),
                    status="completed",
                    current_stage="completed",
                    progress=100,
                    created_at=now,
                ),
                Scan(
                    project_id=uuid.UUID(project_b),
                    status="waiting_for_approval",
                    current_stage="waiting_for_approval",
                    progress=99,
                    created_at=now - timedelta(minutes=1),
                ),
            ]
        )
        await session.commit()

    response = await client.get("/api/v1/scans", params={"project_id": project_a})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["project_id"] == project_a

    response = await client.get(
        "/api/v1/scans", params={"status": "waiting_for_approval"}
    )
    assert response.status_code == 200
    assert [item["project_id"] for item in response.json()["data"]["items"]] == [
        project_b
    ]

    _, token_b = await create_user_token(app, email="history-b@example.test")
    async with auth_client(app, token_b) as client_b:
        forbidden = await client_b.get(
            "/api/v1/scans", params={"project_id": project_a}
        )
    assert forbidden.status_code == 404


async def test_compare_two_scans_from_same_project(
    app, client: httpx.AsyncClient
) -> None:
    project_id = await _project(client, "history-diff")
    other_project = await _project(client, "history-other")
    async with app.state.db.session_factory() as session:
        now = datetime.now(UTC)
        previous = Scan(
            project_id=uuid.UUID(project_id),
            status="completed",
            current_stage="completed",
            progress=100,
            created_at=now - timedelta(hours=1),
        )
        current = Scan(
            project_id=uuid.UUID(project_id),
            status="completed",
            current_stage="completed",
            progress=100,
            created_at=now,
        )
        foreign = Scan(
            project_id=uuid.UUID(other_project),
            status="completed",
            current_stage="completed",
            progress=100,
            created_at=now,
        )
        session.add_all([previous, current, foreign])
        await session.flush()
        session.add_all(
            [
                _finding(str(previous.id), "Old finding", "old-fingerprint"),
                _finding(str(current.id), "New finding", "new-fingerprint"),
            ]
        )
        await session.commit()
        previous_id, current_id, foreign_id = (
            str(previous.id),
            str(current.id),
            str(foreign.id),
        )

    response = await client.get(
        f"/api/v1/scans/{current_id}/diff",
        params={"against_scan_id": previous_id},
    )
    assert response.status_code == 200, response.text
    diff = response.json()["data"]
    assert diff["previous_scan_id"] == previous_id
    assert [item["title"] for item in diff["new_findings"]] == ["New finding"]
    assert [item["title"] for item in diff["no_longer_detected"]] == ["Old finding"]

    cross_project = await client.get(
        f"/api/v1/scans/{current_id}/diff",
        params={"against_scan_id": foreign_id},
    )
    assert cross_project.status_code == 404

    missing = await client.get(
        f"/api/v1/scans/{current_id}/diff",
        params={"against_scan_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert missing.status_code == 404
