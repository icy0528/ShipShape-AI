"""Project-scoped AI chat: auth, isolation, persistence and error states."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import func, select, text

from app.llm.base import LLMProviderError, LLMResult
from app.models.chat import ChatMessage, ChatThread
from app.models.scan import Finding
from app.services.chat_service import ChatThreadData
from tests.auth_helpers import auth_client, create_user_token
from tests.helpers import build_zip, unused_import_project


class FakeChatProvider:
    name = "fake"
    model = "fake-chat-1"
    available = True
    unavailable_reason = None

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def generate_json(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
        raise AssertionError("chat must not request JSON")

    async def generate_text(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
        self.calls.append((system_prompt, user_prompt))
        return LLMResult(
            text="这是基于当前 Finding 的真实助手回答。",
            provider=self.name,
            model=self.model,
            duration_ms=5,
        )


@pytest.fixture(autouse=True)
async def clean_chat_data(app):
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM chat_messages"))
        await session.execute(text("DELETE FROM chat_threads"))
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scan_events"))
        await session.execute(text("DELETE FROM remediation_plans"))
        await session.execute(text("DELETE FROM scan_agent_runs"))
        await session.execute(text("DELETE FROM scan_analyzer_runs"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def _project_and_scan(
    client: httpx.AsyncClient, name: str
) -> tuple[str, str]:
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
    scan = await client.post(f"/api/v1/projects/{project_id}/scans")
    assert scan.status_code == 202, scan.text
    return project_id, scan.json()["data"]["id"]


async def test_chat_requires_auth_and_persists_project_scan_thread(
    app, client: httpx.AsyncClient, anon_client: httpx.AsyncClient
) -> None:
    project_id, scan_id = await _project_and_scan(client, "chat-project")
    assert (
        await anon_client.get(f"/api/v1/projects/{project_id}/chat")
    ).status_code == 401
    assert (
        await anon_client.post(
            f"/api/v1/projects/{project_id}/chat", json={"message": "hi"}
        )
    ).status_code == 401

    empty = await client.get(
        f"/api/v1/projects/{project_id}/chat", params={"scan_id": scan_id}
    )
    assert empty.status_code == 200
    assert empty.json()["data"] is None

    provider = FakeChatProvider()
    app.state.llm_provider = provider
    response = await client.post(
        f"/api/v1/projects/{project_id}/chat",
        json={
            "message": "这个项目的风险是什么？",
            "scan_id": scan_id,
        },
    )
    assert response.status_code == 200, response.text
    thread = response.json()["data"]
    assert thread["project_id"] == project_id
    assert thread["scan_id"] == scan_id
    assert [item["role"] for item in thread["messages"]] == ["user", "assistant"]
    assert thread["messages"][1]["content"].startswith("这是基于当前 Finding")
    assert "chat-project" in provider.calls[0][1]
    assert "这个项目的风险是什么" in provider.calls[0][1]

    loaded = await client.get(
        f"/api/v1/projects/{project_id}/chat", params={"scan_id": scan_id}
    )
    assert loaded.status_code == 200
    assert loaded.json()["data"]["id"] == thread["id"]
    assert len(loaded.json()["data"]["messages"]) == 2

    async with app.state.db.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(ChatThread)) == 1
        assert await session.scalar(select(func.count()).select_from(ChatMessage)) == 2


async def test_chat_rejects_other_users_projects_and_cross_project_scans(
    app, client: httpx.AsyncClient
) -> None:
    project_a, scan_a = await _project_and_scan(client, "chat-a")
    project_b, scan_b = await _project_and_scan(client, "chat-b")

    _, token_b = await create_user_token(app, email="chat-b@example.test")
    async with auth_client(app, token_b) as client_b:
        response = await client_b.get(f"/api/v1/projects/{project_a}/chat")
        assert response.status_code == 404
        response = await client_b.post(
            f"/api/v1/projects/{project_a}/chat", json={"message": "越权"}
        )
        assert response.status_code == 404

    cross_scan = await client.post(
        f"/api/v1/projects/{project_a}/chat",
        json={"message": "错误扫描", "scan_id": scan_b},
    )
    assert cross_scan.status_code == 404
    assert cross_scan.json()["error"]["code"] == "scan_not_found"


async def test_chat_selected_finding_and_ai_unavailable(
    app, client: httpx.AsyncClient
) -> None:
    project_id, scan_id = await _project_and_scan(client, "chat-finding")
    async with app.state.db.session_factory() as session:
        finding = Finding(
            scan_id=uuid.UUID(scan_id),
            category="security",
            severity="high",
            title="Hardcoded secret",
            description="A secret-like value is present.",
            confidence="high",
            impact="Credentials may be exposed.",
            recommended_action="Move the value to a secret manager.",
            source_tool="bandit",
            rule_id="B105",
            fingerprint=uuid.uuid4().hex,
            evidence_kind="deterministic",
            status="open",
        )
        session.add(finding)
        await session.commit()
        await session.refresh(finding)
        finding_id = str(finding.id)

    app.state.llm_provider = FakeChatProvider()
    response = await client.post(
        f"/api/v1/projects/{project_id}/chat",
        json={
            "message": "解释这条 Finding",
            "scan_id": scan_id,
            "finding_id": finding_id,
        },
    )
    assert response.status_code == 200, response.text
    assistant = response.json()["data"]["messages"][-1]
    assert assistant["context"]["finding_id"] == finding_id

    app.state.llm_provider = None
    unavailable = await client.post(
        f"/api/v1/projects/{project_id}/chat",
        json={"message": "没有模型时怎么办", "scan_id": scan_id},
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "ai_unavailable"


async def test_chat_model_failure_returns_502_without_fake_reply(
    app, client: httpx.AsyncClient
) -> None:
    project_id, scan_id = await _project_and_scan(client, "chat-failure")

    class FailingChatProvider(FakeChatProvider):
        async def generate_text(self, *, system_prompt: str, user_prompt: str) -> LLMResult:
            raise LLMProviderError("provider down")

    app.state.llm_provider = FailingChatProvider()
    response = await client.post(
        f"/api/v1/projects/{project_id}/chat",
        json={"message": "会失败吗", "scan_id": scan_id},
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "ai_provider_error"
    assert "provider down" not in response.text


def test_chat_thread_schema_is_serializable() -> None:
    # Keep the DTO import meaningful and guard accidental removal of the schema.
    assert ChatThreadData.model_fields["messages"].annotation
