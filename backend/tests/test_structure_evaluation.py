"""Labeled structure-rule evaluation dataset metrics."""

from __future__ import annotations

import pytest

from app.evaluation.structure_eval import _Actual, _match, run_structure_evaluation
from app.schemas.evaluation import ExpectedRuleRef


def test_dataset_reaches_expected_metrics() -> None:
    report = run_structure_evaluation()

    assert report.dataset == "structure-rules-v1"
    assert report.samples == 8
    assert report.total_expected == 7
    assert report.total_detected == 7
    assert report.true_positives == 7
    assert report.false_positives == 0
    assert report.false_negatives == 0
    assert report.precision == 1.0
    assert report.recall == 1.0
    assert report.f1 == 1.0
    assert report.accuracy == 1.0

    rule_ids = {item.rule_id for item in report.rules}
    assert {
        "arch.layer.controller_to_repository",
        "arch.layer.repository_to_service",
        "arch.layer.forbidden_dependency",
        "arch.cycle.module",
        "arch.cycle.package",
        "dup.block",
        "dead.function.suspected",
    } <= rule_ids

    assert all(item.status == "passed" for item in report.sample_results)
    control = next(
        item for item in report.sample_results if item.role == "control"
    )
    assert control.detected == 0
    assert control.precision is None
    assert control.recall is None

    categories = {item.category: item for item in report.categories}
    assert set(categories) == {"architecture", "maintainability"}
    assert categories["architecture"].expected == 5
    assert categories["architecture"].precision == 1.0
    assert categories["maintainability"].expected == 2
    assert categories["maintainability"].recall == 1.0


def test_matcher_counts_false_positives_and_negatives() -> None:
    false_positives, false_negatives, matched = _match(
        (
            ExpectedRuleRef(rule_id="rule-a"),
            ExpectedRuleRef(rule_id="rule-b", file_path="app/b.py"),
        ),
        [
            _Actual(rule_id="rule-a", file_path="app/a.py"),
            _Actual(rule_id="rule-b", file_path="app/other.py"),
            _Actual(rule_id="rule-c", file_path="app/c.py"),
        ],
    )

    assert [item.rule_id for item in matched] == ["rule-a"]
    assert [item.rule_id for item in false_negatives] == ["rule-b"]
    assert [(item.rule_id, item.file_path) for item in false_positives] == [
        ("rule-b", "app/other.py"),
        ("rule-c", "app/c.py"),
    ]


def test_missing_dataset_raises(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        run_structure_evaluation(tmp_path)
