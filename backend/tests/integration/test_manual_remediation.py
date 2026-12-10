"""M5: architecture findings require manual remediation approval."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import text

from app.graph.workflow import WorkflowService
from app.services.scan_runner import ScanRunner
from tests.helpers import build_zip, layered_python_project


@pytest.fixture(autouse=True)
async def clean_manual_remediation_data(app) -> None:
    async with app.state.db.session_factory() as session:
        for table in (
            "audit_events",
            "verification_results",
            "patch_records",
            "approval_requests",
            "scan_events",
            "remediation_plans",
            "scan_agent_runs",
            "findings",
            "scan_analyzer_runs",
            "scans",
            "projects",
        ):
            await session.execute(text(f"DELETE FROM {table}"))
        await session.commit()
    yield


async def upload_and_run(app, client: httpx.AsyncClient, settings) -> tuple[str, str]:
    response = await client.post(
        "/api/v1/projects",
        data={"name": "manual-remediation"},
        files={
            "archive": (
                "project.zip",
                build_zip(layered_python_project()),
                "application/zip",
            )
        },
    )
    assert response.status_code == 201, response.text
    project_id = response.json()["data"]["id"]
    scan_response = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert scan_response.status_code == 202, scan_response.text
    scan_id = scan_response.json()["data"]["id"]

    workflow = WorkflowService(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        None,
        app.state.scan_events,
    )
    runner = ScanRunner(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))
    return project_id, scan_id


async def test_architecture_plan_waits_for_manual_approval(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id, scan_id = await upload_and_run(app, client, test_settings)

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "waiting_for_approval"
    assert detail["current_stage"] == "waiting_for_approval"

    actions = detail["remediation_plan"]["actions"]
    architecture = [item for item in actions if item.get("approval_required")]
    assert architecture
    assert all(item["patch"] is None for item in architecture)
    assert all(
        item["required_permission"] == "manual_approval"
        for item in architecture
    )

    approvals = detail["approvals"]
    assert len(approvals) == len(architecture)
    assert all(
        item["action_snapshot"]["approval_required"] is True
        for item in approvals
    )

    original = (
        test_settings.project_storage_root / project_id / "original" / "app"
        / "api" / "orders.py"
    )
    before = original.read_text(encoding="utf-8")

    for approval in approvals:
        decision = await client.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={"decision": "approved", "decided_by": "tester"},
        )
        assert decision.status_code == 200, decision.text

    resumed = await client.post(f"/api/v1/scans/{scan_id}/resume")
    assert resumed.status_code == 200, resumed.text
    result = resumed.json()["data"]
    assert result["status"] == "completed"
    assert result["current_stage"] == "completed"
    assert result["patches"] == []
    assert result["remediation_plan"]["status"] == "manual_approved"
    assert original.read_text(encoding="utf-8") == before

    findings = (
        await client.get(f"/api/v1/scans/{scan_id}/findings?limit=100")
    ).json()["data"]["items"]
    architecture_findings = [
        item for item in findings if item["rule_id"].startswith("arch.")
    ]
    assert architecture_findings
    assert all(item["status"] == "open" for item in architecture_findings)


async def test_rejected_manual_plan_blocks_without_code_changes(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id, scan_id = await upload_and_run(app, client, test_settings)
    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "waiting_for_approval"

    approvals = detail["approvals"]
    assert approvals
    original = (
        test_settings.project_storage_root / project_id / "original" / "app"
        / "api" / "orders.py"
    )
    before = original.read_text(encoding="utf-8")

    for approval in approvals:
        decision = await client.post(
            f"/api/v1/approvals/{approval['id']}/decision",
            json={
                "decision": "rejected",
                "decided_by": "tester",
                "reason": "计划不符合当前架构方向",
            },
        )
        assert decision.status_code == 200, decision.text

    resumed = await client.post(f"/api/v1/scans/{scan_id}/resume")
    assert resumed.status_code == 200, resumed.text
    result = resumed.json()["data"]
    assert result["status"] == "blocked"
    assert result["current_stage"] == "approval_rejected"
    assert result["patches"] == []
    assert result["remediation_plan"]["status"] == "rejected"
    assert original.read_text(encoding="utf-8") == before
