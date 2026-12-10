"""Run the labeled structure-rule evaluation dataset.

The dataset contains tiny, read-only sample projects with expected findings.
The evaluator never executes sample code: it only runs the deterministic
structure analyzer and compares findings with the labels.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.analyzers.base import AnalyzerContext, ArchitectureConfig
from app.analyzers.structure.analyzer import StructureAnalyzer
from app.analyzers.structure.catalog import rule_summaries
from app.schemas.evaluation import (
    CategoryEvaluationData,
    ExpectedRuleRef,
    RuleEvaluationData,
    SampleEvaluationData,
    StructureEvaluationData,
)
from app.schemas.project import DetectedTechnology, ProjectProfile

DEFAULT_DATASET_ROOT = Path(__file__).resolve().parents[2] / "evals" / "structure"
MAX_ANALYZER_FINDINGS = 100

BASE_LIMITATIONS = (
    "评测集只包含少量人工标注样本，指标用于回归与趋势观察，不代表生产环境绝对准确率。",
    "样本为最小复现项目，未覆盖大型仓库、动态导入、反射和框架回调等场景。",
)


@dataclass(frozen=True)
class _Actual:
    rule_id: str
    file_path: str | None


@dataclass(frozen=True)
class _Sample:
    id: str
    role: str
    project: Path
    expected: tuple[ExpectedRuleRef, ...]
    architecture: ArchitectureConfig
    notes: str


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _metrics(tp: int, fp: int, fn: int) -> dict[str, float | None]:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    if precision is None or recall is None:
        f1 = 0.0 if (tp + fp + fn) else None
    elif precision + recall == 0:
        f1 = 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)
    accuracy = tp / (tp + fp + fn) if tp + fp + fn else None
    return {
        "precision": _round(precision),
        "recall": _round(recall),
        "f1": _round(f1),
        "accuracy": _round(accuracy),
    }


def _edges(raw: Any) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, list):
        return ()
    result: list[tuple[str, str]] = []
    for item in raw:
        if isinstance(item, list) and len(item) == 2:
            result.append((str(item[0]), str(item[1])))
    return tuple(result)


def _architecture(raw: Any) -> ArchitectureConfig:
    if not isinstance(raw, dict):
        return ArchitectureConfig()
    raw_layers = raw.get("layers")
    layers = (
        {
            str(layer): tuple(str(value) for value in values)
            for layer, values in raw_layers.items()
            if isinstance(values, list)
        }
        if isinstance(raw_layers, dict)
        else {}
    )
    return ArchitectureConfig(
        source=str(raw.get("source") or "builtin-default"),
        version=int(raw.get("version") or 0),
        confirmed=bool(raw.get("confirmed")),
        layers=layers,
        allowed_edges=_edges(raw.get("allowed_edges")),
        forbidden_edges=_edges(raw.get("forbidden_edges")),
    )


def _technology(key: str, name: str) -> DetectedTechnology:
    return DetectedTechnology(
        key=key,
        name=name,
        category="language",
        confidence="high",
        confidence_reason="评测样本中的源文件扩展名",
    )


def _profile(project: Path) -> ProjectProfile:
    languages: list[DetectedTechnology] = []
    if any(project.rglob("*.py")):
        languages.append(_technology("python", "Python"))
    if any(project.rglob("*.java")):
        languages.append(_technology("java", "Java"))
    return ProjectProfile(
        primary_language=languages[0].name if languages else None,
        languages=languages,
    )


def _load_manifest(root: Path) -> dict[str, Any]:
    return json.loads((root / "manifest.json").read_text(encoding="utf-8"))


def _load_samples(root: Path, manifest: dict[str, Any]) -> list[_Sample]:
    samples: list[_Sample] = []
    for raw in manifest.get("samples") or []:
        if not isinstance(raw, dict):
            continue
        project = (root / str(raw.get("project") or "")).resolve()
        if not project.is_dir() or not project.is_relative_to(root.resolve()):
            raise ValueError(f"evaluation sample missing: {raw.get('project')}")
        expected = tuple(
            ExpectedRuleRef(
                rule_id=str(item.get("rule_id")),
                file_path=item.get("file_path"),
            )
            for item in (raw.get("expected") or [])
            if isinstance(item, dict) and item.get("rule_id")
        )
        samples.append(
            _Sample(
                id=str(raw.get("id") or project.name),
                role=str(raw.get("role") or "positive"),
                project=project,
                expected=expected,
                architecture=_architecture(raw.get("architecture")),
                notes=str(raw.get("notes") or ""),
            )
        )
    return samples


def _match(
    expected: tuple[ExpectedRuleRef, ...], actual: list[_Actual]
) -> tuple[list[ExpectedRuleRef], list[ExpectedRuleRef], list[ExpectedRuleRef]]:
    """One-to-one match by rule id and optional file path."""

    used: set[int] = set()
    false_negatives: list[ExpectedRuleRef] = []
    matched: list[ExpectedRuleRef] = []
    for item in expected:
        index = next(
            (
                index
                for index, candidate in enumerate(actual)
                if index not in used
                and candidate.rule_id == item.rule_id
                and (item.file_path is None or candidate.file_path == item.file_path)
            ),
            None,
        )
        if index is None:
            false_negatives.append(item)
        else:
            used.add(index)
            matched.append(item)
    false_positives = [
        ExpectedRuleRef(rule_id=item.rule_id, file_path=item.file_path)
        for index, item in enumerate(actual)
        if index not in used
    ]
    return false_positives, false_negatives, matched


def run_structure_evaluation(
    dataset_root: Path | None = None,
) -> StructureEvaluationData:
    root = (dataset_root or DEFAULT_DATASET_ROOT).resolve()
    started = time.perf_counter()
    manifest = _load_manifest(root)
    samples = _load_samples(root, manifest)
    analyzer = StructureAnalyzer()

    rule_meta = {item["rule_id"]: item for item in rule_summaries()}
    counters: dict[str, dict[str, int]] = {
        rule_id: {
            "expected": 0,
            "detected": 0,
            "tp": 0,
            "fp": 0,
            "fn": 0,
        }
        for rule_id in rule_meta
    }
    sample_results: list[SampleEvaluationData] = []
    limitations = list(BASE_LIMITATIONS)
    failed_samples = 0

    for sample in samples:
        sample_started = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="shipshape-eval-") as temp:
            work = Path(temp) / "project"
            shutil.copytree(sample.project, work, dirs_exist_ok=True)
            profile = _profile(work)
            context = AnalyzerContext(
                project_path=work,
                profile=profile,
                timeout_seconds=30,
                max_findings=MAX_ANALYZER_FINDINGS,
                structure_max_files=200,
                structure_max_duplicate_clusters=10,
                structure_max_dead_functions=10,
                architecture=sample.architecture,
            )
            result = analyzer.analyze(context)
        duration_ms = int((time.perf_counter() - sample_started) * 1000)

        actual = [
            _Actual(rule_id=finding.rule_id, file_path=finding.file_path)
            for finding in result.findings
        ]
        if result.status == "failed":
            failed_samples += 1
            limitations.append(
                f"样本 {sample.id} 分析失败：{result.error_summary or '未知错误'}"
            )
        false_positives, false_negatives, matched = _match(
            sample.expected, actual
        )

        for item in sample.expected:
            counters.setdefault(
                item.rule_id,
                {"expected": 0, "detected": 0, "tp": 0, "fp": 0, "fn": 0},
            )["expected"] += 1
        for item in actual:
            counters.setdefault(
                item.rule_id,
                {"expected": 0, "detected": 0, "tp": 0, "fp": 0, "fn": 0},
            )["detected"] += 1
        for item in false_negatives:
            counters[item.rule_id]["fn"] += 1
        for item in false_positives:
            counters[item.rule_id]["fp"] += 1
        for item in matched:
            counters[item.rule_id]["tp"] += 1
        matched_count = len(matched)

        sample_results.append(
            SampleEvaluationData(
                id=sample.id,
                role=sample.role,
                status="passed"
                if not false_positives and not false_negatives and result.status != "failed"
                else "failed",
                expected=len(sample.expected),
                detected=len(actual),
                true_positives=matched_count,
                false_positives=false_positives,
                false_negatives=false_negatives,
                duration_ms=duration_ms,
                error=None
                if result.status != "failed"
                else result.error_summary or "分析器执行失败",
                **_metrics(
                    matched_count,
                    len(false_positives),
                    len(false_negatives),
                ),
            )
        )

    rules: list[RuleEvaluationData] = []
    total_tp = total_fp = total_fn = total_expected = total_detected = 0
    for rule_id, meta in rule_meta.items():
        counts = counters.get(
            rule_id,
            {"expected": 0, "detected": 0, "tp": 0, "fp": 0, "fn": 0},
        )
        total_expected += counts["expected"]
        total_detected += counts["detected"]
        total_tp += counts["tp"]
        total_fp += counts["fp"]
        total_fn += counts["fn"]
        rules.append(
            RuleEvaluationData(
                rule_id=rule_id,
                title=str(meta.get("title") or rule_id),
                category=str(meta.get("category") or ""),
                expected=counts["expected"],
                detected=counts["detected"],
                true_positives=counts["tp"],
                false_positives=counts["fp"],
                false_negatives=counts["fn"],
                **_metrics(counts["tp"], counts["fp"], counts["fn"]),
            )
        )

    if failed_samples:
        limitations.append(f"{failed_samples} 个样本执行失败，相关指标不完整。")

    category_counters: dict[str, dict[str, int]] = {}
    for rule in rules:
        bucket = category_counters.setdefault(
            rule.category or "other",
            {"expected": 0, "detected": 0, "tp": 0, "fp": 0, "fn": 0},
        )
        bucket["expected"] += rule.expected
        bucket["detected"] += rule.detected
        bucket["tp"] += rule.true_positives
        bucket["fp"] += rule.false_positives
        bucket["fn"] += rule.false_negatives
    categories = [
        CategoryEvaluationData(
            category=category,
            expected=counts["expected"],
            detected=counts["detected"],
            true_positives=counts["tp"],
            false_positives=counts["fp"],
            false_negatives=counts["fn"],
            **_metrics(counts["tp"], counts["fp"], counts["fn"]),
        )
        for category, counts in category_counters.items()
    ]

    return StructureEvaluationData(
        dataset=str(manifest.get("name") or root.name),
        version=int(manifest.get("version") or 1),
        description=str(manifest.get("description") or ""),
        generated_at=datetime.now(UTC),
        duration_ms=int((time.perf_counter() - started) * 1000),
        samples=len(samples),
        total_expected=total_expected,
        total_detected=total_detected,
        true_positives=total_tp,
        false_positives=total_fp,
        false_negatives=total_fn,
        rules=rules,
        categories=categories,
        sample_results=sample_results,
        limitations=limitations,
        **_metrics(total_tp, total_fp, total_fn),
    )
