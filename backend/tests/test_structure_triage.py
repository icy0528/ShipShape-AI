"""Structure triage validation: evidence refs, manual review, immutability."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from app.agents.structure_triage import (
    build_triage_inputs,
    run_structure_triage,
)
from app.core.config import AppEnv, Settings
from app.llm.base import LLMProviderError, LLMResult


def triage_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env=AppEnv.test,
        database_url="postgresql+asyncpg://shipshape@127.0.0.1:55432/shipshape_test",
        project_storage_root=tmp_path / "projects",
        workspace_root=tmp_path / "workspaces",
        llm_provider=None,
        llm_model=None,
        llm_api_key=None,
        agent_max_findings=10,
    )


def structure_finding(ref: str = "ref-a", **overrides: Any) -> dict[str, Any]:
    finding: dict[str, Any] = {
        "title": "入口层直接依赖数据访问层",
        "category": "architecture",
        "severity": "medium",
        "file_path": "app/api/orders.py",
        "line_start": 1,
        "description": "入口层直接依赖了数据访问层。",
        "evidence": "OrderController -> OrderRepository",
        "confidence": "medium",
        "rule_id": "arch.layer.controller_to_repository",
        "source_tool": "structure",
        "fingerprint": ref,
        "details": {
            "dependency_chain": ["OrderController", "OrderRepository"],
            "confirmed": False,
        },
    }
    finding.update(overrides)
    return finding


class FakeProvider:
    name = "fake"
    model = "fake-triage"
    available = True
    unavailable_reason = None

    def __init__(self, payload: dict[str, Any] | str) -> None:
        self.payload = payload
        self.system_prompt = ""
        self.user_prompt = ""

    async def generate_json(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult:
        self.system_prompt = system_prompt
        self.user_prompt = user_prompt
        text = (
            self.payload
            if isinstance(self.payload, str)
            else json.dumps(self.payload, ensure_ascii=False)
        )
        return LLMResult(
            text=text, provider=self.name, model=self.model, duration_ms=3
        )


async def test_triage_skipped_without_findings_or_provider(tmp_path: Path) -> None:
    settings = triage_settings(tmp_path)
    provider = FakeProvider({"summary": "", "items": []})

    empty = await run_structure_triage(
        provider, [], tmp_path, settings
    )
    assert empty["status"] == "skipped"
    assert empty["items"] == []
    assert provider.user_prompt == ""

    disabled = await run_structure_triage(
        None, [structure_finding()], tmp_path, settings
    )
    assert disabled["status"] == "skipped"
    assert disabled["stats"]["input_findings"] == 1


async def test_invalid_refs_and_evidence_are_rejected(tmp_path: Path) -> None:
    settings = triage_settings(tmp_path)
    provider = FakeProvider(
        {
            "summary": "结构解读",
            "items": [
                {
                    "finding_ref": "ref-a",
                    "is_actionable": True,
                    "confidence": "high",
                    "evidence_refs": ["ref-a"],
                    "suggestion": "下沉到 Service。",
                    "reason": "入口层直接依赖 Repository。",
                    "manual_review_required": False,
                },
                {
                    "finding_ref": "ghost",
                    "is_actionable": True,
                    "confidence": "high",
                    "evidence_refs": ["ref-a"],
                    "suggestion": "不存在的发现。",
                    "reason": "应被丢弃。",
                },
                {
                    "finding_ref": "ref-a",
                    "is_actionable": True,
                    "confidence": "medium",
                    "evidence_refs": ["ghost"],
                    "suggestion": "重复引用。",
                    "reason": "重复项应被忽略。",
                },
            ],
            "limitations": ["fake limitation"],
        }
    )

    result = await run_structure_triage(
        provider, [structure_finding(), structure_finding("ref-b")], tmp_path, settings
    )

    assert result["status"] == "completed"
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["finding_ref"] == "ref-a"
    assert item["is_actionable"] is True
    assert item["evidence_refs"] == ["ref-a"]
    assert item["manual_review_required"] is False
    assert result["stats"] == {
        "input_findings": 2,
        "triaged": 1,
        "dropped_items": 1,
        "invalid_evidence_refs": 0,
        "duplicate_items": 1,
    }
    assert any("不存在的发现" in note for note in result["limitations"])
    assert "fake limitation" in result["limitations"]


async def test_actionable_without_valid_evidence_falls_back_to_review(
    tmp_path: Path,
) -> None:
    settings = triage_settings(tmp_path)
    provider = FakeProvider(
        {
            "summary": "结构解读",
            "items": [
                {
                    "finding_ref": "ref-a",
                    "is_actionable": True,
                    "confidence": "high",
                    "evidence_refs": ["ghost"],
                    "suggestion": "看似可修复。",
                    "reason": "证据引用无效。",
                },
                {
                    "finding_ref": "ref-b",
                    "is_actionable": True,
                    "confidence": "low",
                    "evidence_refs": ["ref-b"],
                    "suggestion": "低置信度建议。",
                    "reason": "上下文不足。",
                },
            ],
        }
    )

    result = await run_structure_triage(
        provider, [structure_finding("ref-a"), structure_finding("ref-b")], tmp_path, settings
    )

    by_ref = {item["finding_ref"]: item for item in result["items"]}
    assert by_ref["ref-a"]["is_actionable"] is False
    assert by_ref["ref-a"]["evidence_refs"] == []
    assert by_ref["ref-a"]["manual_review_required"] is True
    assert "人工复核" in by_ref["ref-a"]["reason"]

    assert by_ref["ref-b"]["is_actionable"] is True
    assert by_ref["ref-b"]["confidence"] == "low"
    assert by_ref["ref-b"]["manual_review_required"] is True


async def test_triage_never_mutates_deterministic_findings(tmp_path: Path) -> None:
    settings = triage_settings(tmp_path)
    findings = [structure_finding("ref-a")]
    before = copy.deepcopy(findings)
    provider = FakeProvider(
        {
            "summary": "结构解读",
            "items": [
                {
                    "finding_ref": "ref-a",
                    "is_actionable": True,
                    "confidence": "high",
                    "evidence_refs": ["ref-a"],
                    "suggestion": "下沉到 Service。",
                    "reason": "入口层直接依赖 Repository。",
                }
            ],
        }
    )

    await run_structure_triage(provider, findings, tmp_path, settings)

    assert findings == before


async def test_provider_failure_and_invalid_output_are_recorded(
    tmp_path: Path,
) -> None:
    settings = triage_settings(tmp_path)

    class FailingProvider(FakeProvider):
        async def generate_json(self, **kwargs: Any) -> LLMResult:
            del kwargs
            raise LLMProviderError("fake provider unavailable")

    failed = await run_structure_triage(
        FailingProvider({}), [structure_finding()], tmp_path, settings
    )
    assert failed["status"] == "failed"
    assert failed["items"] == []
    assert failed["error_summary"]

    invalid = await run_structure_triage(
        FakeProvider("not a json object"), [structure_finding()], tmp_path, settings
    )
    assert invalid["status"] == "failed"
    assert invalid["error_summary"]


def test_prompt_inputs_are_bounded_and_carry_source_lines(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / "app" / "api").mkdir(parents=True)
    (root / "app" / "api" / "orders.py").write_text(
        "from app.repositories.order_repo import OrderRepository\n",
        encoding="utf-8",
    )
    findings = [structure_finding(f"ref-{index}") for index in range(60)]

    entries, allowed = build_triage_inputs(findings, root)

    assert len(entries) == 40
    assert len(allowed) == 40
    assert entries[0]["dependency_chain"] == ["OrderController", "OrderRepository"]
    assert entries[0]["source_line"].startswith("from app.repositories")
