"""P0 authentication, ownership, approval identity and audit tests."""

from __future__ import annotations

import uuid
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, text

from app.auth.security import create_access_token
from app.models.user import SecurityAuditEvent
from app.services.scan_runner import ScanRunner
from tests.auth_helpers import (
    DEFAULT_TEST_PASSWORD,
    auth_client,
    create_user_token,
)
from tests.helpers import build_zip, unused_import_project


@pytest.fixture(autouse=True)
async def clean_auth_data(app) -> None:
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM security_audit_events"))
        await session.execute(text("DELETE FROM architecture_blueprints"))
        await session.execute(text("DELETE FROM audit_events"))
        await session.execute(text("DELETE FROM verification_results"))
        await session.execute(text("DELETE FROM patch_records"))
        await session.execute(text("DELETE FROM approval_requests"))
        await session.execute(text("DELETE FROM scan_events"))
        await session.execute(text("DELETE FROM remediation_plans"))
        await session.execute(text("DELETE FROM scan_agent_runs"))
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scan_analyzer_runs"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def _upload_unused(client: httpx.AsyncClient, name: str) -> str:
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


async def _waiting_scan(client: httpx.AsyncClient, project_id: str) -> str:
    response = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert response.status_code == 202, response.text
    return response.json()["data"]["id"]


async def _run_workflow(app, settings, scan_id: str) -> None:
    runner = ScanRunner(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=app.state.workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))


async def test_unauthenticated_sensitive_endpoints_return_401(
    anon_client: httpx.AsyncClient, client: httpx.AsyncClient
) -> None:
    assert (await anon_client.get("/health/live")).status_code == 200
    assert (await anon_client.get("/api/v1/projects")).status_code == 401
    assert (await anon_client.get("/api/v1/scans")).status_code == 401

    project_id = await _upload_unused(client, "auth-anon")
    scan_response = await client.post(f"/api/v1/projects/{project_id}/scans")
    scan_id = scan_response.json()["data"]["id"]

    for path in (
        f"/api/v1/projects/{project_id}",
        f"/api/v1/scans/{scan_id}",
        f"/api/v1/scans/{scan_id}/findings",
        f"/api/v1/scans/{scan_id}/report",
        f"/api/v1/scans/{scan_id}/events",
    ):
        response = await anon_client.get(path)
        assert response.status_code == 401, (path, response.text)
        assert response.json()["error"]["code"] in {
            "unauthenticated",
            "invalid_token",
            "session_revoked",
        }


async def test_user_cannot_read_another_users_project_scan_or_report(
    app, client: httpx.AsyncClient, test_settings
) -> None:
    _, token_b = await create_user_token(
        app, email="owner-b@example.test"
    )
    async with auth_client(app, token_b) as client_b:
        project_b = await _upload_unused(client_b, "owner-b-project")
        scan_b = await _waiting_scan(client_b, project_b)

        assert (await client_b.get(f"/api/v1/projects/{project_b}")).status_code == 200
        assert (await client_b.get(f"/api/v1/scans/{scan_b}")).status_code == 200
        assert (await client_b.get(f"/api/v1/scans/{scan_b}/report")).status_code == 200

        for path in (
            f"/api/v1/projects/{project_b}",
            f"/api/v1/projects/{project_b}/scans",
            f"/api/v1/scans/{scan_b}",
            f"/api/v1/scans/{scan_b}/findings",
            f"/api/v1/scans/{scan_b}/report",
            f"/api/v1/scans/{scan_b}/report.md",
            f"/api/v1/scans/{scan_b}/approvals",
        ):
            response = await client.get(path)
            assert response.status_code == 404, (path, response.text)
            assert response.json()["error"]["code"] in {
                "project_not_found",
                "scan_not_found",
            }

        # The owner's global approval list must not leak into user A's list.
        assert (await client.get("/api/v1/approvals")).json()["data"] == []


async def test_approval_ownership_and_server_actor_are_enforced(
    app, client: httpx.AsyncClient, test_settings
) -> None:
    user_b, token_b = await create_user_token(
        app, email="approver-b@example.test"
    )
    async with auth_client(app, token_b) as client_b:
        project_b = await _upload_unused(client_b, "approval-b-project")
        scan_b = await _waiting_scan(client_b, project_b)
        await _run_workflow(app, test_settings, scan_b)
        detail = (await client_b.get(f"/api/v1/scans/{scan_b}")).json()["data"]
        assert detail["status"] == "waiting_for_approval"
        approval = detail["approvals"][0]

        # A cannot even see/decide B's approval.
        assert (await client.get("/api/v1/approvals")).json()["data"] == []
        blocked = await client.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approved"},
        )
        assert blocked.status_code == 404
        assert blocked.json()["error"]["code"] == "approval_not_found"

        # Owner cannot resume while approval is pending.
        blocked_resume = await client_b.post(f"/api/v1/scans/{scan_b}/resume")
        assert blocked_resume.status_code == 409
        assert blocked_resume.json()["error"]["code"] == "approval_pending"

        # Client-supplied decided_by is ignored; server identity wins.
        decided = await client_b.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approved", "decided_by": "spoofed-admin"},
        )
        assert decided.status_code == 200, decided.text
        assert decided.json()["data"]["decided_by"] == user_b.email

        async with app.state.db.session_factory() as session:
            event = await session.scalar(
                select(SecurityAuditEvent)
                .where(SecurityAuditEvent.action == "approval.decision")
                .order_by(SecurityAuditEvent.id.desc())
                .limit(1)
            )
        assert event is not None
        assert event.actor_id == user_b.id
        assert event.result == "approved"
        assert "spoofed-admin" not in str(event.details)

        resumed = await client_b.post(f"/api/v1/scans/{scan_b}/resume")
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["data"]["status"] == "completed"


async def test_replanned_scan_invalidates_previous_approval(
    app, client: httpx.AsyncClient, test_settings
) -> None:
    async with auth_client(app, (await create_user_token(app, email="replan@example.test"))[1]) as client_b:
        project_b = await _upload_unused(client_b, "replan-project")
        scan_b = await _waiting_scan(client_b, project_b)
        await _run_workflow(app, test_settings, scan_b)
        detail = (await client_b.get(f"/api/v1/scans/{scan_b}")).json()["data"]
        approval = detail["approvals"][0]

        replanned = await client_b.post(
            f"/api/v1/scans/{scan_b}/remediation-plan"
        )
        assert replanned.status_code == 201, replanned.text

        decided = await client_b.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approved"},
        )
        assert decided.status_code == 409
        assert decided.json()["error"]["code"] in {
            "approval_not_pending",
            "approval_stale",
        }

        approvals = (await client_b.get(f"/api/v1/scans/{scan_b}/approvals")).json()[
            "data"
        ]
        assert approvals[0]["status"] == "expired"


async def test_login_failure_expiry_and_logout(
    app, anon_client: httpx.AsyncClient, auth_identity
) -> None:
    user, _ = auth_identity
    failed = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "wrong-password"},
    )
    assert failed.status_code == 401
    assert failed.json()["error"]["code"] == "invalid_credentials"

    async with app.state.db.session_factory() as session:
        event = await session.scalar(
            select(SecurityAuditEvent)
            .where(SecurityAuditEvent.action == "auth.login")
            .order_by(SecurityAuditEvent.id.desc())
            .limit(1)
        )
    assert event is not None
    assert event.result == "failure"
    assert "wrong-password" not in str(event.details)
    assert event.request_id

    logged_in = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": DEFAULT_TEST_PASSWORD},
    )
    assert logged_in.status_code == 200, logged_in.text
    assert logged_in.json()["data"]["user"]["email"] == user.email
    # HttpOnly cookie is used by the browser; the token is also available for
    # non-browser clients.
    me_cookie = await anon_client.get("/api/v1/auth/me")
    assert me_cookie.status_code == 200
    assert me_cookie.json()["data"]["email"] == user.email

    token = logged_in.json()["data"]["access_token"]
    async with auth_client(app, token) as token_client:
        assert (await token_client.get("/api/v1/auth/me")).status_code == 200
        assert (await token_client.post("/api/v1/auth/logout")).status_code == 200
        after_logout = await token_client.get("/api/v1/auth/me")
        assert after_logout.status_code == 401

    expired_token, _, _ = create_access_token(
        user_id=user.id,
        settings=app.state.settings,
        expires_delta=timedelta(seconds=-1),
    )
    async with auth_client(app, expired_token) as expired_client:
        expired = await expired_client.get("/api/v1/auth/me")
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "token_expired"

    # A fresh cookie login can be logged out and immediately loses access.
    second_login = await anon_client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": DEFAULT_TEST_PASSWORD},
    )
    assert second_login.status_code == 200
    assert (await anon_client.get("/api/v1/auth/me")).status_code == 200
    logout = await anon_client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert (await anon_client.get("/api/v1/auth/me")).status_code == 401
