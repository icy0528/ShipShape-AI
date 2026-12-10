"""CI-oriented incremental structure review.

The command analyzes the full project but reports only findings that touch
files changed in a PR (or a supplied diff file), compares them with an
optional baseline, and returns a gate decision for CI.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from app.analyzers.base import AnalyzerContext, ArchitectureConfig, FindingDraft
from app.analyzers.structure.analyzer import StructureAnalyzer
from app.schemas.project import DetectedTechnology, ProjectProfile

SEVERITY_RANK = {
    "info": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}
FAIL_ON_CHOICES = ("none", "any", "medium", "high", "architecture")
MAX_FILES = 2000
MAX_FINDINGS = 200


class StructureCiError(RuntimeError):
    """A user-actionable CI failure (bad path, git error, config error)."""


@dataclass(frozen=True)
class CiOptions:
    project_path: Path
    base: str | None = None
    head: str = "HEAD"
    diff_file: Path | None = None
    baseline_path: Path | None = None
    write_baseline_path: Path | None = None
    architecture_config_path: Path | None = None
    exclude: tuple[str, ...] = ()
    fail_on: str = "medium"


def _technology(key: str, name: str) -> DetectedTechnology:
    return DetectedTechnology(
        key=key,
        name=name,
        category="language",
        confidence="high",
        confidence_reason="CI 扫描的源文件扩展名",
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


def _edges(raw: Any) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, list):
        return ()
    result: list[tuple[str, str]] = []
    for item in raw:
        if isinstance(item, list) and len(item) == 2:
            result.append((str(item[0]), str(item[1])))
    return tuple(result)


def load_architecture_config(path: Path | None) -> ArchitectureConfig:
    if path is None or not path.is_file():
        return ArchitectureConfig()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StructureCiError(f"无法读取架构配置：{exc}") from exc
    if not isinstance(payload, dict):
        raise StructureCiError("架构配置必须是 JSON 对象。")
    raw_layers = payload.get("layers")
    layers = (
        {
            str(layer): tuple(str(value) for value in values)
            for layer, values in raw_layers.items()
            if isinstance(values, list)
        }
        if isinstance(raw_layers, dict)
        else {}
    )
    try:
        version = int(payload.get("version") or 0)
    except (TypeError, ValueError):
        version = 0
    confirmed = bool(payload.get("confirmed"))
    return ArchitectureConfig(
        source="project-confirmed" if confirmed else "project-draft",
        version=version,
        confirmed=confirmed,
        layers=layers,
        allowed_edges=_edges(payload.get("allowed_edges")),
        forbidden_edges=_edges(payload.get("forbidden_edges")),
    )


def _read_diff_file(path: Path) -> list[str]:
    if not path.is_file():
        raise StructureCiError(f"diff 文件不存在：{path}")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise StructureCiError(f"无法读取 diff 文件：{exc}") from exc
    return [
        line.strip().replace("\\", "/")
        for line in lines
        if line.strip() and not line.strip().startswith("#")
    ]


def _git_changed_files(project: Path, base: str, head: str) -> list[str]:
    command = [
        "git",
        "-C",
        str(project),
        "diff",
        "--name-only",
        "--relative",
        "--diff-filter=ACMR",
        f"{base}...{head}",
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except FileNotFoundError as exc:
        raise StructureCiError("未找到 git，可改用 --diff-file。") from exc
    except subprocess.TimeoutExpired as exc:
        raise StructureCiError("git diff 执行超时。") from exc
    if completed.returncode != 0:
        raise StructureCiError(
            f"git diff 失败：{completed.stderr.strip()[:500] or '未知错误'}"
        )
    return [
        line.strip().replace("\\", "/")
        for line in completed.stdout.splitlines()
        if line.strip()
    ]


def _source_files(changed: list[str]) -> list[str]:
    return [
        item
        for item in changed
        if item.endswith(".py") or item.endswith(".java")
    ]


def _finding_paths(finding: FindingDraft) -> set[str]:
    paths: set[str] = set()
    if finding.file_path:
        paths.add(finding.file_path)
    details = finding.details or {}
    locations = details.get("locations")
    if isinstance(locations, list):
        for location in locations:
            if isinstance(location, dict) and location.get("path"):
                paths.add(str(location["path"]))
    for key in ("source", "target"):
        node = details.get(key)
        if isinstance(node, dict) and node.get("path"):
            paths.add(str(node["path"]))
    return paths


def _path_matches(path: str, pattern: str) -> bool:
    normalized = path.replace("\\", "/").lstrip("./")
    target = pattern.replace("\\", "/").strip().lstrip("./").rstrip("/")
    if not target:
        return False
    return (
        normalized == target
        or normalized.startswith(f"{target}/")
        or fnmatch(normalized, target)
    )


def _excluded(finding: FindingDraft, patterns: tuple[str, ...]) -> bool:
    if not patterns:
        return False
    return any(
        _path_matches(path, pattern)
        for path in _finding_paths(finding)
        for pattern in patterns
    )


def _scope_findings(
    findings: list[FindingDraft], changed: set[str], *, filtered: bool
) -> list[FindingDraft]:
    if not filtered:
        return list(findings)
    return [
        finding
        for finding in findings
        if _finding_paths(finding) & changed
    ]


def _finding_ref(finding: FindingDraft) -> dict[str, Any]:
    return {
        "rule_id": finding.rule_id,
        "title": finding.title,
        "category": finding.category,
        "severity": finding.severity,
        "file_path": finding.file_path,
        "line_start": finding.line_start,
        "line_end": finding.line_end,
        "evidence": finding.evidence,
        "source_tool": finding.source_tool,
        "fingerprint": finding.fingerprint,
    }


def _baseline_refs(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        items = payload.get("findings")
    elif isinstance(payload, list):
        items = payload
    else:
        items = None
    if not isinstance(items, list):
        raise StructureCiError("baseline 文件格式不正确，缺少 findings 数组。")
    return [item for item in items if isinstance(item, dict)]


def _load_baseline(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise StructureCiError(f"baseline 文件不存在：{path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StructureCiError(f"无法读取 baseline：{exc}") from exc
    return _baseline_refs(payload)


def _baseline_fingerprint(item: dict[str, Any]) -> str:
    fingerprint = str(item.get("fingerprint") or "")
    if fingerprint:
        return fingerprint
    return "|".join(
        str(item.get(key) or "")
        for key in ("rule_id", "file_path", "line_start")
    )


def _write_baseline(path: Path, findings: list[FindingDraft]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "tool": "shipshape-structure",
        "generated_at": datetime.now(UTC).isoformat(),
        "findings": [
            {
                "rule_id": finding.rule_id,
                "title": finding.title,
                "category": finding.category,
                "severity": finding.severity,
                "file_path": finding.file_path,
                "line_start": finding.line_start,
                "fingerprint": finding.fingerprint,
            }
            for finding in findings
        ],
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _gate(
    fail_on: str, findings: list[dict[str, Any]]
) -> tuple[bool, str]:
    if fail_on not in FAIL_ON_CHOICES:
        raise StructureCiError(f"不支持的 fail-on：{fail_on}")
    if fail_on == "none":
        return True, "fail-on=none，不阻断 CI。"
    if fail_on == "any":
        failed = bool(findings)
        return (
            not failed,
            f"存在 {len(findings)} 条新增发现。" if failed else "没有新增发现。",
        )
    if fail_on == "architecture":
        architecture = [
            item for item in findings if item.get("category") == "architecture"
        ]
        return (
            not architecture,
            f"存在 {len(architecture)} 条新增架构发现。"
            if architecture
            else "没有新增架构发现。",
        )
    threshold = SEVERITY_RANK[fail_on]
    severe = [
        item
        for item in findings
        if SEVERITY_RANK.get(str(item.get("severity")), 0) >= threshold
    ]
    return (
        not severe,
        f"存在 {len(severe)} 条新增 {fail_on} 及以上发现。"
        if severe
        else f"没有新增 {fail_on} 及以上发现。",
    )


def run_structure_ci(options: CiOptions) -> tuple[int, dict[str, Any]]:
    project = options.project_path.resolve()
    if not project.is_dir():
        raise StructureCiError(f"项目目录不存在：{project}")
    if options.fail_on not in FAIL_ON_CHOICES:
        raise StructureCiError(f"不支持的 fail-on：{options.fail_on}")

    if options.diff_file is not None:
        changed = _source_files(_read_diff_file(options.diff_file))
        mode = "diff"
    elif options.base:
        changed = _source_files(
            _git_changed_files(project, options.base, options.head)
        )
        mode = "diff"
    else:
        changed = []
        mode = "full"

    config_path = options.architecture_config_path
    if config_path is None:
        candidate = project / ".shipshape" / "architecture.json"
        config_path = candidate if candidate.is_file() else None
    architecture = load_architecture_config(config_path)

    context = AnalyzerContext(
        project_path=project,
        profile=_profile(project),
        timeout_seconds=120,
        max_findings=MAX_FINDINGS,
        structure_max_files=MAX_FILES,
        structure_max_duplicate_clusters=50,
        structure_max_dead_functions=50,
        architecture=architecture,
    )
    result = StructureAnalyzer().analyze(context)
    if result.status == "failed":
        raise StructureCiError(
            f"结构分析失败：{result.error_summary or '未知错误'}"
        )
    findings = [
        finding
        for finding in result.findings
        if not _excluded(finding, options.exclude)
    ]
    changed_set = set(changed)
    scoped = _scope_findings(
        findings, changed_set, filtered=mode == "diff"
    )

    baseline_path = options.baseline_path
    if baseline_path is None:
        candidate = project / ".shipshape" / "baseline.json"
        baseline_path = candidate if candidate.is_file() else None
    baseline_items: list[dict[str, Any]] = []
    if baseline_path is not None:
        baseline_items = _load_baseline(baseline_path)
    baseline_fingerprints = {
        _baseline_fingerprint(item) for item in baseline_items
    }
    current_fingerprints = {finding.fingerprint for finding in findings}
    new_findings = [
        finding
        for finding in scoped
        if finding.fingerprint not in baseline_fingerprints
    ]
    existing = len(scoped) - len(new_findings)
    fixed = [
        item
        for item in baseline_items
        if _baseline_fingerprint(item) not in current_fingerprints
    ]

    new_refs = [_finding_ref(finding) for finding in new_findings]
    passed, reason = _gate(options.fail_on, new_refs)

    if options.write_baseline_path is not None:
        _write_baseline(options.write_baseline_path, findings)

    report: dict[str, Any] = {
        "version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "scope": {
            "mode": mode,
            "base": options.base,
            "head": options.head,
            "diff_file": str(options.diff_file)
            if options.diff_file is not None
            else None,
            "changed_files": sorted(changed),
            "changed_count": len(changed),
        },
        "architecture": {
            "source": architecture.source,
            "version": architecture.version,
            "confirmed": architecture.confirmed,
        },
        "analysis": {
            "status": result.status,
            "duration_ms": result.duration_ms,
            "files_scanned": int(
                (result.artifacts.get("profile") or {}).get("files_scanned", 0)
            ),
            "total_findings": len(findings),
            "excluded_findings": len(result.findings) - len(findings),
            "limitations": result.limitations,
            "error_summary": result.error_summary,
        },
        "baseline": {
            "path": str(baseline_path) if baseline_path is not None else None,
            "loaded": baseline_path is not None,
            "matched": existing,
        },
        "summary": {
            "scoped_findings": len(scoped),
            "new": len(new_findings),
            "existing": existing,
            "fixed": len(fixed),
        },
        "gate": {
            "fail_on": options.fail_on,
            "passed": passed,
            "reason": reason,
        },
        "new_findings": new_refs,
        "fixed_findings": [
            {
                "rule_id": item.get("rule_id"),
                "file_path": item.get("file_path"),
                "line_start": item.get("line_start"),
                "fingerprint": _baseline_fingerprint(item),
            }
            for item in fixed
        ],
    }
    return (0 if passed else 1), report


def format_report(report: dict[str, Any]) -> str:
    scope = report["scope"]
    analysis = report["analysis"]
    summary = report["summary"]
    gate = report["gate"]
    lines = [
        "ShipShape structure review",
        (
            f"scope: {scope['mode']} "
            f"({scope['changed_count']} changed source files)"
            + (f" base={scope['base']} head={scope['head']}" if scope["mode"] == "diff" else "")
        ),
        (
            f"architecture: {report['architecture']['source']} "
            f"v{report['architecture']['version']}"
        ),
        (
            f"analysis: {analysis['status']}, {analysis['files_scanned']} files, "
            f"{analysis['total_findings']} total findings, "
            f"{summary['scoped_findings']} in scope"
        ),
        (
            f"baseline: {summary['existing']} existing, "
            f"{summary['fixed']} fixed"
        ),
        f"gate: {'PASS' if gate['passed'] else 'FAIL'} - {gate['reason']}",
    ]
    if report["new_findings"]:
        lines.append(f"new findings ({len(report['new_findings'])}):")
        for item in report["new_findings"]:
            location = item.get("file_path") or "project"
            if item.get("line_start"):
                location = f"{location}:{item['line_start']}"
            lines.append(
                f"  [{item['severity']}] {item['title']} "
                f"({item['rule_id']}) at {location}"
            )
            if item.get("evidence"):
                lines.append(f"    evidence: {item['evidence']}")
    else:
        lines.append("new findings: none")
    if analysis.get("error_summary"):
        lines.append(f"error: {analysis['error_summary']}")
    return "\n".join(lines)
