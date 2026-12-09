"""Phase 5 approval, rejection, isolation and verification tests."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from app.graph.workflow import WorkflowService
from app.services.scan_runner import ScanRunner
from tests.helpers import build_zip, unused_import_project


@pytest.fixture(autouse=True)
async def clean_phase5_data(app) -> None:
    async with app.state.db.session_factory() as session:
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


async def upload_and_run(app, client: httpx.AsyncClient, settings, name: str) -> tuple[str, str]:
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
    project_id = response.json()["data"]["id"]
    scan_response = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert scan_response.status_code == 202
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


async def test_approval_required_then_approved_patch_is_verified(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id, scan_id = await upload_and_run(
        app, client, test_settings, "unused-import"
    )

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "waiting_for_approval"
    assert detail["current_stage"] == "waiting_for_approval"
    assert len(detail["approvals"]) == 1
    assert detail["approvals"][0]["status"] == "pending"
    assert detail["remediation_plan"]["actions"][0]["patch"] is not None

    original = (
        test_settings.project_storage_root / project_id / "original" / "app.py"
    )
    assert "import os" in original.read_text(encoding="utf-8")
    workspace = test_settings.workspace_root / scan_id / "repo"
    assert not workspace.exists()

    # The interrupt checkpoint is durable and readable by a new service instance.
    async with app.state.db.session_factory() as session:
        from app.models.scan import Scan

        stored_scan = await session.get(Scan, uuid.UUID(scan_id))
        assert stored_scan is not None and stored_scan.workflow_thread_id
        thread_id = stored_scan.workflow_thread_id
    workflow2 = WorkflowService(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        None,
        app.state.scan_events,
    )
    checkpoint = await workflow2.checkpoint_state(thread_id)
    assert checkpoint.get("plan_id")

    approval_id = detail["approvals"][0]["id"]
    decision = await client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"decision": "approved", "decided_by": "tester"},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["data"]["status"] == "approved"

    resumed = await client.post(f"/api/v1/scans/{scan_id}/resume")
    assert resumed.status_code == 200, resumed.text
    result = resumed.json()["data"]
    assert result["status"] == "completed", result
    assert result["current_stage"] in {"verification_completed", "completed"}
    assert result["patches"]
    assert result["patches"][0]["execution_status"] == "applied"
    assert result["patches"][0]["verification_status"] == "verified"
    assert result["verification"]
    assert any(item["check_type"] == "command" for item in result["verification"])
    assert any(item["check_type"] == "rescan" for item in result["verification"])

    fixed = (await client.get(f"/api/v1/scans/{scan_id}/findings")).json()["data"][
        "items"
    ]
    target = [item for item in fixed if item["rule_id"] == "F401"]
    assert target and target[0]["status"] == "fixed"

    assert "import os" in original.read_text(encoding="utf-8"), "original must not change"
    patched = workspace / "app.py"
    assert patched.is_file()
    assert "import os" not in patched.read_text(encoding="utf-8")

    patches = (await client.get(f"/api/v1/scans/{scan_id}/patches")).json()["data"]
    verification = (
        await client.get(f"/api/v1/scans/{scan_id}/verification")
    ).json()["data"]
    assert patches and verification
    assert any(item["command_name"] == "pytest" for item in verification)
    assert any(item["command_name"] == "compileall" for item in verification)
    assert any(item["check_type"] == "rescan" for item in verification)

    events = await client.get(f"/api/v1/scans/{scan_id}/events")
    event_types = [
        json.loads(line[6:])["event_type"]
        for block in events.text.strip().split("\n\n")
        for line in block.splitlines()
        if line.startswith("data: ")
    ]
    assert "scan.approval_required" in event_types
    assert "scan.patch_applied" in event_types
    assert "scan.verification_completed" in event_types
    assert "scan.completed" in event_types


async def test_rejection_blocks_execution_and_keeps_original(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id, scan_id = await upload_and_run(
        app, client, test_settings, "rejected-patch"
    )
    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    approval_id = detail["approvals"][0]["id"]

    rejected = await client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"decision": "rejected", "decided_by": "tester", "reason": "not safe"},
    )
    assert rejected.status_code == 200

    resumed = await client.post(f"/api/v1/scans/{scan_id}/resume")
    assert resumed.status_code == 200, resumed.text
    result = resumed.json()["data"]
    assert result["status"] == "blocked"
    assert result["patches"] == []
    assert result["remediation_plan"]["status"] == "rejected"

    original = (
        test_settings.project_storage_root / project_id / "original" / "app.py"
    )
    assert "import os" in original.read_text(encoding="utf-8")
    assert not (test_settings.workspace_root / scan_id / "repo").exists()

    # A second resume must not run anything again.
    again = await client.post(f"/api/v1/scans/{scan_id}/resume")
    assert again.status_code == 409


async def test_expired_or_tampered_approval_cannot_execute(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_run(app, client, test_settings, "stale-approval")
    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    approval = detail["approvals"][0]

    async with app.state.db.session_factory() as session:
        await session.execute(
            text(
                "UPDATE approval_requests SET expires_at = :past WHERE id = :id"
            ),
            {"past": datetime.now(UTC) - timedelta(minutes=1), "id": approval["id"]},
        )
        await session.commit()
    expired = await client.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approved"},
    )
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "approval_expired"

    async with app.state.db.session_factory() as session:
        await session.execute(
            text(
                "UPDATE approval_requests SET status='pending', expires_at=:future, "
                "action_hash=:hash WHERE id=:id"
            ),
            {
                "future": datetime.now(UTC) + timedelta(minutes=10),
                "hash": "0" * 64,
                "id": approval["id"],
            },
        )
        await session.commit()
    tampered = await client.post(
        f"/api/v1/approvals/{approval['id']}/decision",
        json={"decision": "approved"},
    )
    assert tampered.status_code == 409
    assert tampered.json()["error"]["code"] == "approval_stale"


async def test_resume_rejects_pending_approvals(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_run(app, client, test_settings, "pending-resume")

    response = await client.post(f"/api/v1/scans/{scan_id}/resume")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "approval_pending"
    assert not (test_settings.workspace_root / scan_id / "repo").exists()


def test_policy_blocks_paths_outside_the_project(tmp_path: Path) -> None:
    from app.models.scan import RemediationPlan
    from app.policies.engine import evaluate_plan
    from app.schemas.scan import PatchProposal, RemediationAction

    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("print(1)\n", encoding="utf-8")
    plan = RemediationPlan(
        scan_id=uuid.uuid4(),
        version=1,
        title="t",
        summary="s",
        actions=[
            RemediationAction(
                finding_id=None,
                title="t",
                severity="low",
                target_files=["../outside.py"],
                strategy="s",
                required_permission="L2",
                rollback_plan="restore copy",
                patch=PatchProposal(
                    file_path="../outside.py",
                    original_sha256="a" * 64,
                    line_start=1,
                    line_end=1,
                    replacement="",
                ),
            ).model_dump()
        ],
        risk_level="low",
        status="proposed",
        generator="test",
    )
    plan.id = uuid.uuid4()
    evaluation = evaluate_plan(
        scan_id=plan.scan_id, plan=plan, project_path=project
    )
    assert evaluation.executable == []
    assert evaluation.forbidden
    assert "不在项目目录内" in evaluation.forbidden[0].reason
