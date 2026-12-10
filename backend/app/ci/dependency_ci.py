"""CI gate for dependency vulnerabilities and license policy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.analyzers.base import AnalyzerContext
from app.analyzers.dependency.analyzer import DependencyAnalyzer
from app.ci.structure_ci import SEVERITY_RANK
from app.schemas.project import ProjectProfile

DEPENDENCY_FAIL_ON = ("none", "low", "medium", "high", "critical")


class DependencyCiError(RuntimeError):
    """User-actionable dependency CI failure."""


@dataclass(frozen=True)
class DependencyCiOptions:
    project_path: Path
    fail_on: str = "high"
    online: bool = False
    deny_licenses: tuple[str, ...] = ()


def run_dependency_ci(
    options: DependencyCiOptions,
) -> tuple[int, dict[str, Any]]:
    project = options.project_path.resolve()
    if not project.is_dir():
        raise DependencyCiError(f"项目目录不存在：{project}")
    if options.fail_on not in DEPENDENCY_FAIL_ON:
        raise DependencyCiError(f"不支持的 fail-on：{options.fail_on}")

    analyzer = DependencyAnalyzer(
        online=options.online,
        deny_licenses=options.deny_licenses,
    )
    result = analyzer.analyze(
        AnalyzerContext(
            project_path=project,
            profile=ProjectProfile(),
            timeout_seconds=120,
            max_findings=500,
        )
    )
    if result.status == "failed":
        raise DependencyCiError(
            f"依赖分析失败：{result.error_summary or '未知错误'}"
        )

    findings = [
        {
            "rule_id": finding.rule_id,
            "title": finding.title,
            "severity": finding.severity,
            "file_path": finding.file_path,
            "line_start": finding.line_start,
            "package": finding.details.get("package"),
            "version": finding.details.get("version"),
            "advisory_id": finding.details.get("advisory_id"),
            "fixed_version": finding.details.get("fixed_version"),
        }
        for finding in result.findings
    ]
    passed, reason = _gate(options.fail_on, findings)
    profile = result.artifacts.get("profile")
    report: dict[str, Any] = {
        "version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "analysis": {
            "status": result.status,
            "duration_ms": result.duration_ms,
            "profile": profile if isinstance(profile, dict) else None,
            "limitations": result.limitations,
            "error_summary": result.error_summary,
        },
        "gate": {
            "fail_on": options.fail_on,
            "passed": passed,
            "reason": reason,
        },
        "findings": findings,
    }
    return (0 if passed else 1), report


def _gate(
    fail_on: str, findings: list[dict[str, Any]]
) -> tuple[bool, str]:
    if fail_on == "none":
        return True, "fail-on=none，不阻断 CI。"
    threshold = SEVERITY_RANK[fail_on]
    severe = [
        item
        for item in findings
        if SEVERITY_RANK.get(str(item.get("severity")), 0) >= threshold
    ]
    if severe:
        return False, f"存在 {len(severe)} 条 {fail_on} 及以上依赖发现。"
    return True, f"没有 {fail_on} 及以上依赖发现。"


def format_report(report: dict[str, Any]) -> str:
    analysis = report["analysis"]
    profile = analysis.get("profile") or {}
    gate = report["gate"]
    findings = report["findings"]
    lines = [
        "ShipShape dependency review",
        (
            f"analysis: {analysis['status']}, "
            f"{profile.get('packages', 0)} packages, "
            f"{profile.get('vulnerabilities', 0)} vulnerabilities"
        ),
        f"gate: {'PASS' if gate['passed'] else 'FAIL'} - {gate['reason']}",
    ]
    if findings:
        lines.append(f"findings ({len(findings)}):")
        for item in findings:
            fixed = item.get("fixed_version")
            suffix = f" -> fixed in {fixed}" if fixed else ""
            lines.append(
                f"  [{item['severity']}] {item.get('package')} "
                f"{item.get('version')} ({item.get('advisory_id')}){suffix}"
            )
    else:
        lines.append("findings: none")
    return "\n".join(lines)
