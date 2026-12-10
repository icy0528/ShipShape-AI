"""Manual remediation approvals for architecture findings."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.models.scan import Finding, RemediationPlan
from app.policies.engine import evaluate_plan
from app.services.consolidation import action_for_finding


def finding(**overrides) -> Finding:
    values = {
        "scan_id": uuid.uuid4(),
        "title": "入口层直接依赖数据访问层",
        "severity": "medium",
        "category": "architecture",
        "source_tool": "structure",
        "rule_id": "arch.layer.forbidden_dependency",
        "recommended_action": "把编排下沉到 Service 层。",
        "file_path": "app/api/orders.py",
        "line_start": 1,
        "status": "open",
        "evidence_kind": "deterministic",
        "fingerprint": "fp-arch",
    }
    values.update(overrides)
    return Finding(**values)


def plan_for(action, scan_id: uuid.UUID) -> RemediationPlan:
    return RemediationPlan(
        id=uuid.uuid4(),
        scan_id=scan_id,
        version=1,
        title="修复计划",
        summary="测试计划",
        actions=[action.model_dump()],
        risk_level="medium",
        status="proposed",
        generator="test",
    )


def test_architecture_finding_requires_manual_approval(tmp_path: Path) -> None:
    item = finding()
    action = action_for_finding(item)

    assert action.patch is None
    assert action.approval_required is True
    assert action.required_permission == "manual_approval"
    assert action.category == "architecture"
    assert action.source_tool == "structure"

    evaluation = evaluate_plan(
        scan_id=item.scan_id,
        plan=plan_for(action, item.scan_id),
        project_path=tmp_path,
    )

    assert evaluation.executable == []
    assert len(evaluation.approval_items) == 1
    assert evaluation.approval_items[0].level == "manual_approval"
    assert evaluation.approval_items[0].requires_approval is True
    assert evaluation.requires_approval is True


def test_maintainability_finding_stays_manual_without_approval(
    tmp_path: Path,
) -> None:
    item = finding(
        category="maintainability",
        rule_id="dead.function.suspected",
        title="疑似未使用函数",
    )
    action = action_for_finding(item)

    assert action.approval_required is False
    assert action.required_permission == "manual"

    evaluation = evaluate_plan(
        scan_id=item.scan_id,
        plan=plan_for(action, item.scan_id),
        project_path=tmp_path,
    )

    assert evaluation.executable == []
    assert evaluation.approval_items == []
    assert evaluation.requires_approval is False
