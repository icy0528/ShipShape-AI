"""End-to-end scan API tests with real Bandit/Ruff and PostgreSQL."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from app.analyzers.base import Analyzer, AnalyzerContext, AnalyzerResult
from app.services.scan_runner import ScanRunner
from app.services.scan_service import ScanService
from tests.helpers import build_zip, sample_react_project, vulnerable_python_project


@pytest.fixture(autouse=True)
async def clean_scan_data(app) -> None:
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scan_analyzer_runs"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def upload_zip(client: httpx.AsyncClient, files: dict[str, str], name: str) -> str:
    response = await client.post(
        "/api/v1/projects",
        data={"name": name},
        files={"archive": ("project.zip", build_zip(files), "application/zip")},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


async def trigger_scan(client: httpx.AsyncClient, project_id: str) -> httpx.Response:
    return await client.post(f"/api/v1/projects/{project_id}/scans")


async def run_scan(app, settings, scan_id: str) -> None:
    runner = ScanRunner(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.analyzer_registry,
    )
    await runner.run(uuid.UUID(scan_id))


async def test_scan_flow_persists_real_findings(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "vulnerable")

    first = await trigger_scan(client, project_id)
    assert first.status_code == 202, first.text
    scan_id = first.json()["data"]["id"]
    assert first.json()["data"]["status"] == "queued"
    assert first.json()["meta"]["reused"] is False

    duplicate = await trigger_scan(client, project_id)
    assert duplicate.status_code == 202
    assert duplicate.json()["data"]["id"] == scan_id
    assert duplicate.json()["meta"]["reused"] is True

    await run_scan(app, test_settings, scan_id)

    detail = await client.get(f"/api/v1/scans/{scan_id}")
    assert detail.status_code == 200
    scan = detail.json()["data"]
    assert scan["status"] == "completed"
    assert scan["progress"] == 100
    assert scan["current_stage"] == "completed"
    assert scan["total_findings"] >= 4
    assert scan["severity_counts"]["high"] >= 1
    runs = {run["tool_name"]: run for run in scan["analyzer_runs"]}
    assert runs["bandit"]["status"] == "completed"
    assert runs["ruff"]["status"] == "completed"
    assert runs["structure"]["status"] == "completed"
    assert runs["bandit"]["finding_count"] > 0
    assert runs["bandit"]["duration_ms"] >= 0

    findings_response = await client.get(
        f"/api/v1/scans/{scan_id}/findings", params={"limit": 100}
    )
    assert findings_response.status_code == 200
    data = findings_response.json()["data"]
    assert data["total"] == scan["total_findings"]
    assert data["severity_counts"] == scan["severity_counts"]
    rules = {finding["rule_id"] for finding in data["items"]}
    assert {"B105", "B602", "B307", "F821"} <= rules
    assert all(
        finding["source_tool"] in {"bandit", "ruff", "structure", "dependency"}
        for finding in data["items"]
    )
    assert scan["structure_profile"] is not None
    assert scan["structure_profile"]["status"] in {"completed", "partial"}
    assert scan["structure_profile"]["files_scanned"] >= 1
    assert all(finding["status"] == "open" for finding in data["items"])
    assert all(finding["finding_id"] == finding["id"] for finding in data["items"])
    assert all(finding["auto_fix_allowed"] is False for finding in data["items"])
    assert all(
        finding["file_path"] is None or not finding["file_path"].startswith("/")
        for finding in data["items"]
    )
    assert "super-secret-password-123" not in findings_response.text
    assert "CWE-" in next(
        finding["impact"] for finding in data["items"] if finding["rule_id"] == "B105"
    )

    high_only = await client.get(
        f"/api/v1/scans/{scan_id}/findings", params={"severity": "high"}
    )
    assert high_only.status_code == 200
    assert all(item["severity"] == "high" for item in high_only.json()["data"]["items"])

    security_only = await client.get(
        f"/api/v1/scans/{scan_id}/findings", params={"category": "security"}
    )
    assert security_only.status_code == 200
    assert all(
        item["category"] == "security"
        for item in security_only.json()["data"]["items"]
    )

    page = await client.get(
        f"/api/v1/scans/{scan_id}/findings", params={"limit": 1, "offset": 1}
    )
    assert len(page.json()["data"]["items"]) == 1
    assert page.json()["data"]["total"] == data["total"]

    project_detail = await client.get(f"/api/v1/projects/{project_id}")
    latest = project_detail.json()["data"]["latest_scan"]
    assert latest["id"] == scan_id
    assert latest["status"] == "completed"
    assert latest["total_findings"] == scan["total_findings"]
    assert latest["severity_counts"] == scan["severity_counts"]

    project_list = await client.get("/api/v1/projects")
    assert project_list.json()["data"]["items"][0]["latest_scan"]["id"] == scan_id

    scans = await client.get("/api/v1/scans")
    assert scans.status_code == 200
    assert scans.json()["data"]["total"] == 1
    assert scans.json()["data"]["items"][0]["project_name"] == "vulnerable"

    completed_again = await trigger_scan(client, project_id)
    assert completed_again.status_code == 202
    assert completed_again.json()["meta"]["reused"] is False
    assert completed_again.json()["data"]["id"] != scan_id


async def test_js_only_project_is_skipped_not_faked(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_zip(client, sample_react_project(), "react-ui")
    response = await trigger_scan(client, project_id)
    scan_id = response.json()["data"]["id"]

    await run_scan(app, test_settings, scan_id)

    scan = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert scan["status"] == "completed"
    assert scan["total_findings"] == 0
    assert all(run["status"] == "skipped" for run in scan["analyzer_runs"])
    assert "没有可执行的分析器" in (scan["error_summary"] or "")

    findings = (await client.get(f"/api/v1/scans/{scan_id}/findings")).json()["data"]
    assert findings["total"] == 0
    assert findings["items"] == []


async def test_structure_endpoint_returns_profile_and_raw_output(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "structure")
    created = await trigger_scan(client, project_id)
    assert created.status_code == 202
    scan_id = created.json()["data"]["id"]

    await run_scan(app, test_settings, scan_id)

    response = await client.get(f"/api/v1/scans/{scan_id}/structure")
    assert response.status_code == 200
    data = response.json()["data"]

    assert data["status"] in {"completed", "partial"}
    assert data["files_scanned"] >= 1
    assert data["inferred"] is True
    assert data["raw_output"]["modules"]
    assert any(rule["rule_id"] == "dup.block" for rule in data["rules"])


async def test_scanner_availability_endpoint(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/system/scanners")

    assert response.status_code == 200
    tools = {tool["name"]: tool for tool in response.json()["data"]["tools"]}
    assert tools["bandit"]["status"] == "available"
    assert tools["ruff"]["status"] == "available"
    assert tools["semgrep"]["status"] == "unavailable"
    assert tools["dependency"]["status"] == "available"
    assert tools["bandit"]["version"]


async def test_scan_worker_completes_queued_scan(
    client: httpx.AsyncClient, app
) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "worker-flow")
    await app.state.scan_worker.start()
    try:
        response = await trigger_scan(client, project_id)
        scan_id = response.json()["data"]["id"]
        for _ in range(100):
            detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
            if detail["status"] in {"completed", "failed"}:
                break
            await asyncio.sleep(0.1)
        assert detail["status"] == "completed", detail
        assert detail["total_findings"] > 0
        assert detail["ai_status"] == "disabled"
        assert len(detail["agent_runs"]) == 4
        assert {run["status"] for run in detail["agent_runs"]} == {"skipped"}
        assert detail["remediation_plan"] is not None
    finally:
        await app.state.scan_worker.stop()


async def test_running_scan_is_requeued_on_recovery(
    client: httpx.AsyncClient, app
) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "recovery")
    scan_id = (await trigger_scan(client, project_id)).json()["data"]["id"]
    async with app.state.db.session_factory() as session:
        await session.execute(
            text(
                "UPDATE scans SET status='running', progress=40, "
                "current_stage='running_bandit' WHERE id = :id"
            ),
            {"id": scan_id},
        )
        await session.commit()

    await app.state.scan_worker.recover()

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "queued"
    assert detail["progress"] == 0
    assert detail["current_stage"] == "queued"


async def test_analyzer_crash_fails_scan_without_fake_findings(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "crash")
    scan_id = (await trigger_scan(client, project_id)).json()["data"]["id"]

    class ExplodingAnalyzer(Analyzer):
        name = "exploding"
        base_limitations = ("test analyzer",)

        def can_run(self, profile) -> bool:
            return True

        def analyze(self, context: AnalyzerContext) -> AnalyzerResult:
            raise RuntimeError("boom from analyzer")

        def normalize_results(self, raw_results, context):
            return []

    class FakeRegistry:
        analyzers = [ExplodingAnalyzer()]

    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        FakeRegistry(),  # type: ignore[arg-type]
    )
    await runner.run(uuid.UUID(scan_id))

    scan = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert scan["status"] == "failed"
    assert scan["total_findings"] == 0
    assert "exploding" in (scan["error_summary"] or "")
    assert "boom from analyzer" in (scan["error_summary"] or "")
    assert scan["analyzer_runs"][0]["status"] == "failed"


async def test_unknown_scan_and_project_ids_return_404(
    client: httpx.AsyncClient,
) -> None:
    unknown_scan = await client.get(f"/api/v1/scans/{uuid.uuid4()}")
    malformed_scan = await client.get("/api/v1/scans/not-a-uuid")
    unknown_project = await client.post(f"/api/v1/projects/{uuid.uuid4()}/scans")
    malformed_project = await client.post("/api/v1/projects/nope/scans")

    for response in (unknown_scan, malformed_scan):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "scan_not_found"
    for response in (unknown_project, malformed_project):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "project_not_found"


async def test_invalid_finding_filter_returns_422(client: httpx.AsyncClient) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "filters")
    scan_id = (await trigger_scan(client, project_id)).json()["data"]["id"]

    response = await client.get(
        f"/api/v1/scans/{scan_id}/findings", params={"severity": "catastrophic"}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_scan_detail_counts_are_consistent(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_zip(client, vulnerable_python_project(), "counts")
    scan_id = (await trigger_scan(client, project_id)).json()["data"]["id"]
    await run_scan(app, test_settings, scan_id)

    async with app.state.db.session_factory() as session:
        service = ScanService(session)
        findings = await service.list_findings(
            uuid.UUID(scan_id),
            severity=None,
            category=None,
            status="open",
            limit=200,
            offset=0,
        )
    assert sum(findings.severity_counts.values()) == findings.total


def test_vulnerable_fixture_file_is_not_executed() -> None:
    assert not Path("/tmp/shipshape-scan-must-not-execute").exists()
