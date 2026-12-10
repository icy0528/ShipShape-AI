"""Phase 4 workflow, AI consolidation, plans and SSE tests."""

from __future__ import annotations

import asyncio
import json
import re
import uuid

import httpx
import pytest
from sqlalchemy import func, select, text

from app.agents.structure_triage import TRIAGE_SYSTEM_MARKER
from app.graph.workflow import WorkflowService
from app.llm.base import LLMProviderError, LLMResult
from app.models.scan import Finding, Scan
from app.services.scan_runner import ScanRunner
from tests.helpers import build_zip, layered_python_project, vulnerable_python_project


@pytest.fixture(autouse=True)
async def clean_phase4_data(app) -> None:
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM scan_events"))
        await session.execute(text("DELETE FROM remediation_plans"))
        await session.execute(text("DELETE FROM scan_agent_runs"))
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scan_analyzer_runs"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


class FakeProvider:
    name = "fake"
    model = "fake-audit-1"
    available = True
    unavailable_reason = None

    async def generate_json(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
        del user_prompt
        if "Agent key: security" in system_prompt:
            findings = [
                {
                    "title": "Possible hardcoded password (AI duplicate)",
                    "description": "模型认为 line 3 存在硬编码密码。",
                    "severity": "critical",
                    "confidence": "high",
                    "file_path": "app.py",
                    "line_start": 3,
                    "line_end": 3,
                    "evidence": "password = 'secret'",
                    "impact": "凭据可能泄露。",
                    "recommended_action": "移除硬编码凭据。",
                    "uncertainty": "需人工确认。",
                },
                {
                    "title": "AI security observation",
                    "description": "入口文件包含危险执行模式。",
                    "severity": "high",
                    "confidence": "high",
                    "file_path": "app.py",
                    "line_start": 1,
                    "line_end": 1,
                    "evidence": "import subprocess",
                    "impact": "需人工复核。",
                    "recommended_action": "审查命令执行路径。",
                    "uncertainty": "未验证可利用性。",
                },
            ]
        else:
            findings = [
                {
                    "title": f"{system_prompt.split('Agent key: ')[1].splitlines()[0]} observation",
                    "description": "基于文件清单与清单摘要的模型观察。",
                    "severity": "high",
                    "confidence": "high",
                    "file_path": "app.py",
                    "line_start": 1,
                    "line_end": 1,
                    "evidence": "import subprocess",
                    "impact": "需结合业务上下文复核。",
                    "recommended_action": "补充相应配置或测试。",
                    "uncertainty": "未运行验证。",
                }
            ]
        return LLMResult(
            text=json.dumps(
                {
                    "summary": "fake structured output",
                    "findings": findings,
                    "limitations": ["fake provider limitation"],
                }
            ),
            provider=self.name,
            model=self.model,
            duration_ms=5,
        )


class FailingProvider(FakeProvider):
    async def generate_json(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
        del system_prompt, user_prompt
        raise LLMProviderError("fake provider unavailable")


class TriageAwareProvider(FakeProvider):
    """Classify structure findings while keeping the regular agent responses."""

    async def generate_json(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult:
        if TRIAGE_SYSTEM_MARKER in system_prompt:
            refs = re.findall(r'"ref":\s*"([0-9a-f]{32})"', user_prompt)
            items = []
            if refs:
                items = [
                    {
                        "finding_ref": refs[0],
                        "is_actionable": True,
                        "confidence": "high",
                        "evidence_refs": [refs[0]],
                        "suggestion": "把编排下沉到 Service 层。",
                        "reason": "入口层直接依赖了数据访问层。",
                        "manual_review_required": False,
                    },
                    {
                        "finding_ref": "0" * 32,
                        "is_actionable": True,
                        "confidence": "high",
                        "evidence_refs": [refs[0]],
                        "suggestion": "不存在的发现。",
                        "reason": "应被程序丢弃。",
                    },
                ]
            return LLMResult(
                text=json.dumps(
                    {
                        "summary": "结构解读完成",
                        "items": items,
                        "limitations": ["fake triage limitation"],
                    }
                ),
                provider=self.name,
                model=self.model,
                duration_ms=2,
            )
        return await super().generate_json(
            system_prompt=system_prompt, user_prompt=user_prompt
        )


async def upload_and_queue(client: httpx.AsyncClient, app, name: str) -> tuple[str, str]:
    response = await client.post(
        "/api/v1/projects",
        data={"name": name},
        files={
            "archive": (
                "project.zip",
                build_zip(vulnerable_python_project()),
                "application/zip",
            )
        },
    )
    assert response.status_code == 201, response.text
    project_id = response.json()["data"]["id"]
    scan_response = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert scan_response.status_code == 202
    return project_id, scan_response.json()["data"]["id"]


async def test_workflow_with_fake_provider_creates_agents_findings_and_plan(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id, scan_id = await upload_and_queue(client, app, "workflow-fake")
    workflow = WorkflowService(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        FakeProvider(),
        app.state.scan_events,
    )
    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "completed"
    assert detail["current_stage"] == "completed"
    assert detail["ai_status"] == "completed"
    assert len(detail["agent_runs"]) == 4
    assert {run["status"] for run in detail["agent_runs"]} == {"completed"}
    assert {run["mode"] for run in detail["agent_runs"]} == {"ai"}
    assert detail["remediation_plan"] is not None
    assert detail["remediation_plan"]["generator"] == "deterministic_rules"

    findings = (
        await client.get(f"/api/v1/scans/{scan_id}/findings", params={"limit": 100})
    ).json()["data"]
    inferred = [item for item in findings["items"] if item["evidence_kind"] == "inferred"]
    assert inferred
    assert all(item["source_agent"] for item in inferred)
    assert all(item["severity"] in {"medium", "low", "info"} for item in inferred)
    assert all(item["confidence"] in {"medium", "low"} for item in inferred)
    assert all(item["description"].endswith("模型推断，需人工复核。") or "模型推断" in item["description"] for item in inferred)

    async with app.state.db.session_factory() as session:
        scan = await session.get(Scan, uuid.UUID(scan_id))
        assert scan is not None
        assert scan.workflow_thread_id
        thread_id = scan.workflow_thread_id
        count = await session.scalar(
            select(func.count()).select_from(Finding).where(
                Finding.scan_id == scan.id,
                Finding.evidence_kind == "inferred",
            )
        )
        assert count == len(inferred)

    state = await workflow.checkpoint_state(thread_id)
    assert len(state.get("agent_results", [])) == 4
    assert state.get("plan_id")

    project = (await client.get(f"/api/v1/projects/{project_id}")).json()["data"]
    assert project["latest_scan"]["ai_status"] == "completed"

    plan_response = await client.get(f"/api/v1/scans/{scan_id}/remediation-plan")
    assert plan_response.status_code == 200
    plan = plan_response.json()["data"]
    assert plan["version"] == 1
    assert plan["actions"]

    refreshed = await client.post(f"/api/v1/scans/{scan_id}/remediation-plan")
    assert refreshed.status_code == 201
    assert refreshed.json()["data"]["version"] == 2


async def test_workflow_persists_structure_triage_without_touching_findings(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    response = await client.post(
        "/api/v1/projects",
        data={"name": "workflow-triage"},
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
    scan_id = scan_response.json()["data"]["id"]

    workflow = WorkflowService(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        TriageAwareProvider(),
        app.state.scan_events,
    )
    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "waiting_for_approval"
    assert len(detail["agent_runs"]) == 4

    triage = detail["structure_triage"]
    assert triage is not None
    assert triage["status"] == "completed"
    assert len(triage["items"]) == 1
    assert triage["stats"]["dropped_items"] == 1
    assert triage["items"][0]["is_actionable"] is True
    assert triage["items"][0]["manual_review_required"] is False

    async with app.state.db.session_factory() as session:
        rows = (
            await session.scalars(
                select(Finding).where(
                    Finding.scan_id == uuid.UUID(scan_id),
                    Finding.source_tool == "structure",
                )
            )
        ).all()
        assert rows
        refs = {row.fingerprint for row in rows}
        assert triage["items"][0]["finding_ref"] in refs
        assert all(row.status == "open" for row in rows)
        assert all(row.evidence_kind == "deterministic" for row in rows)


async def test_workflow_without_provider_marks_agents_skipped(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_queue(client, app, "workflow-no-key")
    workflow = WorkflowService(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        None,
        app.state.scan_events,
    )
    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "completed"
    assert detail["ai_status"] == "disabled"
    assert len(detail["agent_runs"]) == 4
    assert {run["status"] for run in detail["agent_runs"]} == {"skipped"}
    assert {run["mode"] for run in detail["agent_runs"]} == {"skipped"}
    assert detail["remediation_plan"] is not None

    inferred = (
        await client.get(f"/api/v1/scans/{scan_id}/findings", params={"limit": 100})
    ).json()["data"]["items"]
    assert not [item for item in inferred if item["evidence_kind"] == "inferred"]


async def test_agent_failure_is_recorded_but_scan_keeps_deterministic_results(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_queue(client, app, "workflow-failing")
    workflow = WorkflowService(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        FailingProvider(),
        app.state.scan_events,
    )
    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
        workflow=workflow,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))

    detail = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert detail["status"] == "completed"
    assert detail["ai_status"] == "failed"
    assert len(detail["agent_runs"]) == 4
    assert {run["status"] for run in detail["agent_runs"]} == {"failed"}
    assert detail["total_findings"] > 0
    assert detail["ai_error"]


async def test_sse_events_are_persisted_and_replayable(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    _, scan_id = await upload_and_queue(client, app, "workflow-sse")
    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
        events=app.state.scan_events,
    )
    await runner.run(uuid.UUID(scan_id))

    response = await asyncio.wait_for(
        client.get(f"/api/v1/scans/{scan_id}/events"), timeout=20
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in response.text.strip().split("\n\n"):
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    event_types = [event["event_type"] for event in events]
    assert "scan.created" in event_types
    assert "scan.stage_started" in event_types
    assert "scan.finding_created" in event_types
    assert "scan.completed" in event_types
    assert all(
        {"scan_id", "event_type", "timestamp", "stage", "status", "safe_summary"}
        <= set(event)
        for event in events
    )

    middle = events[len(events) // 2]["id"]
    replay = await asyncio.wait_for(
        client.get(
            f"/api/v1/scans/{scan_id}/events",
            headers={"Last-Event-ID": str(middle)},
        ),
        timeout=20,
    )
    replay_events = [
        json.loads(line[6:])
        for block in replay.text.strip().split("\n\n")
        for line in block.splitlines()
        if line.startswith("data: ")
    ]
    assert replay_events
    assert all(event["id"] > middle for event in replay_events)


async def test_unknown_scan_events_and_plan_return_404(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(f"/api/v1/scans/{uuid.uuid4()}/events")
    plan = await client.post(f"/api/v1/scans/{uuid.uuid4()}/remediation-plan")
    assert response.status_code == 404
    assert plan.status_code == 404
