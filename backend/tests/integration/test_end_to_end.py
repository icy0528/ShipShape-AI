"""Phase 7 end-to-end acceptance flow."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import text

from app.services.scan_runner import ScanRunner
from tests.auth_helpers import auth_client, create_user_token
from tests.helpers import build_zip, unused_import_project


@pytest.fixture(autouse=True)
async def clean_e2e_data(app) -> None:
    async with app.state.db.session_factory() as session:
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


async def test_upload_scan_approve_verify_report(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    upload = await client.post(
        "/api/v1/projects",
        data={"name": "E2E Demo", "description": "Phase 7 acceptance"},
        files={
            "archive": (
                "project.zip",
                build_zip(unused_import_project()),
                "application/zip",
            )
        },
    )
    assert upload.status_code == 201, upload.text
    project_id = upload.json()["data"]["id"]

    created = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert created.status_code == 202
    scan_id = created.json()["data"]["id"]

    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=app.state.workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))

    waiting = await client.get(f"/api/v1/scans/{scan_id}")
    assert waiting.status_code == 200
    detail = waiting.json()["data"]
    assert detail["status"] == "waiting_for_approval"
    assert (await client.get(f"/api/v1/scans/{scan_id}/fix.patch")).status_code == 409
    approval = detail["approvals"][0]
    assert approval["status"] == "pending"

    # Unapproved work writes nothing.
    assert not (test_settings.workspace_root / scan_id / "repo").exists()

    approved = await client.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approved", "decided_by": "e2e"},
    )
    assert approved.status_code == 200

    resumed = await client.post(f"/api/v1/scans/{scan_id}/resume")
    assert resumed.status_code == 200, resumed.text
    final = resumed.json()["data"]
    assert final["status"] == "completed"
    assert final["patches"] and final["patches"][0]["verification_status"] == "verified"
    assert any(item["command_name"] == "pytest" for item in final["verification"])

    report_response = await client.get(f"/api/v1/scans/{scan_id}/report")
    assert report_response.status_code == 200
    report = report_response.json()["data"]
    assert report["blueprint"]["version"] >= 1
    assert report["patches"][0]["verification_status"] == "verified"
    assert report["diff"]["previous_scan_id"] is None
    assert report["remaining_risks"]
    assert report_response.headers["X-Content-Type-Options"] == "nosniff"

    markdown = await client.get(f"/api/v1/scans/{scan_id}/report.md")
    assert markdown.status_code == 200
    assert "# ShipShape AI 审查报告" in markdown.text
    assert "验证" in markdown.text
    assert "不是安全认证" in report["conclusion"]

    exported = await client.get(f"/api/v1/scans/{scan_id}/report.json")
    assert exported.status_code == 200
    assert exported.headers["content-disposition"].startswith("attachment;")

    sarif = await client.get(f"/api/v1/scans/{scan_id}/report.sarif")
    assert sarif.status_code == 200
    assert sarif.json()["version"] == "2.1.0"
    assert len(sarif.json()["runs"][0]["results"]) == final["total_findings"]

    # Tests can write to their workspace. Export must use approval-bound changes,
    # rather than trusting or zipping the live workspace contents.
    workspace = test_settings.workspace_root / scan_id / "repo"
    (workspace / "app.py").write_text("print('unexpected test output')\n")
    patch = await client.get(f"/api/v1/scans/{scan_id}/fix.patch")
    assert patch.status_code == 200, patch.text
    assert "-import os" in patch.text
    assert "unexpected test output" not in patch.text

    _, other_token = await create_user_token(app, email="export-other@example.test")
    async with auth_client(app, other_token) as other:
        for suffix in ("fix.patch", "report.sarif"):
            assert (await other.get(f"/api/v1/scans/{scan_id}/{suffix}")).status_code == 404
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as anonymous:
        for suffix in ("fix.patch", "report.sarif"):
            assert (await anonymous.get(f"/api/v1/scans/{scan_id}/{suffix}")).status_code == 401

    # A later original-file mutation invalidates the approval snapshot.
    original = test_settings.project_storage_root / project_id / "original" / "app.py"
    original.write_text("changed after approval\n")
    rejected = await client.get(f"/api/v1/scans/{scan_id}/fix.patch")
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "patch_source_changed"
