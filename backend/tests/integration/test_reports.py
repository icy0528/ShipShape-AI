"""Phase 6 blueprint, report, export and diff tests."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import text

from app.schemas.scan import FindingItem
from app.services.reports import compute_diff
from app.services.scan_runner import ScanRunner
from tests.helpers import build_zip, sample_fastapi_project, unused_import_project


@pytest.fixture(autouse=True)
async def clean_report_data(app) -> None:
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


async def upload_and_scan(
    client: httpx.AsyncClient, app, settings, project_factory, name: str
) -> tuple[str, str]:
    response = await client.post(
        "/api/v1/projects",
        data={"name": name},
        files={
            "archive": (
                "project.zip",
                build_zip(project_factory()),
                "application/zip",
            )
        },
    )
    assert response.status_code == 201, response.text
    project_id = response.json()["data"]["id"]
    scan_response = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert scan_response.status_code == 202
    scan_id = scan_response.json()["data"]["id"]
    runner = ScanRunner(
        app.state.db.session_factory,
        settings,
        app.state.storage,
        app.state.analyzer_registry,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))
    return project_id, scan_id


async def test_report_blueprint_and_exports(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_scan(
        client, app, test_settings, unused_import_project, "report-project"
    )

    response = await client.get(f"/api/v1/scans/{scan_id}/report")
    assert response.status_code == 200, response.text
    report = response.json()["data"]
    assert report["project"]["name"] == "report-project"
    assert report["scan"]["status"] == "completed"
    assert report["blueprint"]["version"] == 1
    assert report["blueprint"]["generator"] == "deterministic_rules"
    assert report["blueprint"]["steps"]
    assert report["blueprint"]["acceptance_criteria"]
    assert report["unverified"]
    assert any("AI 多 Agent" in item["area"] for item in report["unverified"])
    assert report["diff"]["previous_scan_id"] is None
    assert "安全认证" in report["conclusion"]

    middleware = {item["key"]: item for item in report["blueprint"]["middleware"]}
    assert "redis_cache" in middleware
    assert middleware["redis_cache"]["conditions"]
    assert middleware["redis_cache"]["alternatives"]
    assert middleware["redis_cache"]["cost"]
    assert middleware["redis_cache"]["status"] in {"conditional", "not_needed"}
    assert len({item["status"] for item in middleware.values()}) > 1

    blueprint = await client.get(f"/api/v1/scans/{scan_id}/blueprint")
    assert blueprint.status_code == 200
    assert blueprint.json()["data"]["version"] == 1

    regenerated = await client.post(f"/api/v1/scans/{scan_id}/blueprint")
    assert regenerated.status_code == 201
    assert regenerated.json()["data"]["version"] == 2

    markdown = await client.get(f"/api/v1/scans/{scan_id}/report.md")
    assert markdown.status_code == 200
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "attachment" in markdown.headers["content-disposition"]
    for phrase in (
        "# ShipShape AI 审查报告",
        "剩余风险与未验证项",
        "架构蓝图",
        "条件性中间件建议",
        "不是安全认证",
    ):
        assert phrase in markdown.text

    exported = await client.get(f"/api/v1/scans/{scan_id}/report.json")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("application/json")
    parsed = json.loads(exported.text)
    assert parsed["scan"]["id"] == scan_id
    assert parsed["blueprint"]["version"] == 2


async def test_blueprint_makes_middleware_conditional(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_scan(
        client, app, test_settings, sample_fastapi_project, "fastapi-blueprint"
    )

    response = await client.post(f"/api/v1/scans/{scan_id}/blueprint")
    assert response.status_code == 201, response.text
    blueprint = response.json()["data"]
    middleware = {item["key"]: item for item in blueprint["middleware"]}
    assert middleware["observability"]["status"] == "recommended"
    assert middleware["deployment_health"]["status"] == "recommended"
    assert middleware["redis_cache"]["status"] == "conditional"
    assert middleware["redis_cache"]["conditions"]
    assert middleware["redis_cache"]["alternatives"]
    assert middleware["connection_pool"]["status"] == "conditional"
    assert len({item["status"] for item in middleware.values()}) >= 2
    assert "必须引入" not in blueprint["summary"]
    assert len(blueprint["steps"]) == 5


def test_compute_diff_tracks_new_fixed_open_and_missing() -> None:
    scan_id = uuid.uuid4()
    now = datetime.now(UTC)
    previous_scan = SimpleNamespace(id=uuid.uuid4(), created_at=now)

    def finding(rule_id: str, title: str, status: str) -> FindingItem:
        return FindingItem(
            id=uuid.uuid4(),
            scan_id=scan_id,
            category="security",
            severity="high",
            title=title,
            description="test",
            file_path="app.py",
            line_start=3,
            confidence="high",
            impact="impact",
            recommended_action="fix",
            source_tool="ruff",
            rule_id=rule_id,
            status=status,  # type: ignore[arg-type]
            created_at=now,
        )

    previous = [
        finding("F401", "old fixed", "open"),
        finding("B101", "still open", "open"),
        finding("B602", "no longer detected", "open"),
    ]
    current = [
        finding("F401", "old fixed", "fixed"),
        finding("B101", "still open", "open"),
        finding("B105", "new finding", "open"),
    ]
    diff = compute_diff(current, previous, previous_scan)

    assert diff.previous_scan_id == previous_scan.id
    assert [item.rule_id for item in diff.fixed_findings] == ["F401"]
    assert [item.rule_id for item in diff.still_open] == ["B101"]
    assert [item.rule_id for item in diff.no_longer_detected] == ["B602"]
    assert [item.rule_id for item in diff.new_findings] == ["B105"]
    assert diff.severity_delta["high"] == 0


async def test_unknown_scan_report_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/api/v1/scans/{uuid.uuid4()}/report")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "scan_not_found"
