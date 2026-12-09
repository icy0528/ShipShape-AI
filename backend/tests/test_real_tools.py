"""Real Bandit/Ruff execution tests (tools are runtime dependencies)."""

from __future__ import annotations

from pathlib import Path

from app.analyzers.bandit_analyzer import BanditAnalyzer
from app.analyzers.base import AnalyzerContext
from app.analyzers.ruff_analyzer import RuffAnalyzer
from app.analyzers.stack_detector import detect_project_profile
from tests.helpers import materialize_project, vulnerable_python_project

SIDE_EFFECT_PATH = Path("/tmp/shipshape-scan-must-not-execute")


def test_bandit_finds_known_python_issues_without_executing_code(
    tmp_path: Path,
) -> None:
    SIDE_EFFECT_PATH.unlink(missing_ok=True)
    root = materialize_project(tmp_path / "vulnerable", vulnerable_python_project())
    profile = detect_project_profile(root)

    result = BanditAnalyzer().analyze(
        AnalyzerContext(
            project_path=root,
            profile=profile,
            timeout_seconds=60,
            max_findings=100,
        )
    )

    assert result.status == "completed"
    assert result.error_summary is None
    assert result.duration_ms >= 0
    rules = {finding.rule_id for finding in result.findings}
    assert {"B105", "B602", "B307"} <= rules
    assert all(finding.source_tool == "bandit" for finding in result.findings)
    assert all(
        finding.file_path is None or not finding.file_path.startswith("/")
        for finding in result.findings
    )
    assert not any(
        "super-secret-password-123" in (finding.evidence or "")
        for finding in result.findings
    )
    assert not SIDE_EFFECT_PATH.exists(), "scan must not execute project code"


def test_ruff_finds_undefined_name_without_executing_code(tmp_path: Path) -> None:
    SIDE_EFFECT_PATH.unlink(missing_ok=True)
    root = materialize_project(tmp_path / "vulnerable", vulnerable_python_project())
    profile = detect_project_profile(root)

    result = RuffAnalyzer().analyze(
        AnalyzerContext(
            project_path=root,
            profile=profile,
            timeout_seconds=60,
            max_findings=100,
        )
    )

    assert result.status == "completed"
    rules = {finding.rule_id for finding in result.findings}
    assert "F821" in rules
    f821 = next(finding for finding in result.findings if finding.rule_id == "F821")
    assert f821.file_path == "app.py"
    assert f821.line_start == 9
    assert f821.category == "reliability"
    assert not SIDE_EFFECT_PATH.exists(), "scan must not execute project code"


def test_bandit_missing_reports_skipped(tmp_path: Path, monkeypatch) -> None:
    root = materialize_project(tmp_path / "missing-bandit", vulnerable_python_project())
    profile = detect_project_profile(root)
    monkeypatch.setattr(
        "app.analyzers.bandit_analyzer.importlib.util.find_spec",
        lambda name: None,
    )

    result = BanditAnalyzer().analyze(
        AnalyzerContext(
            project_path=root, profile=profile, timeout_seconds=30, max_findings=50
        )
    )

    assert result.status == "skipped"
    assert result.findings == []
    assert "未安装" in (result.error_summary or "")


def test_ruff_missing_reports_skipped(tmp_path: Path, monkeypatch) -> None:
    root = materialize_project(tmp_path / "missing-ruff", vulnerable_python_project())
    profile = detect_project_profile(root)
    monkeypatch.setattr(
        "app.analyzers.ruff_analyzer.resolve_ruff_binary",
        lambda: None,
    )

    result = RuffAnalyzer().analyze(
        AnalyzerContext(
            project_path=root, profile=profile, timeout_seconds=30, max_findings=50
        )
    )

    assert result.status == "skipped"
    assert result.findings == []
    assert "未安装" in (result.error_summary or "")


def test_analyzers_skip_non_python_projects(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "js",
        {
            "package.json": '{"name":"demo","dependencies":{"react":"^18.0.0"}}',
            "src/App.tsx": "export default function App() { return null }\n",
        },
    )
    profile = detect_project_profile(root)
    context = AnalyzerContext(
        project_path=root, profile=profile, timeout_seconds=30, max_findings=50
    )

    assert BanditAnalyzer().can_run(profile) is False
    assert RuffAnalyzer().can_run(profile) is False
    # Guard rail: calling analyze directly still returns skipped, not fake data.
    assert BanditAnalyzer().analyze(context).status == "skipped"
    assert RuffAnalyzer().analyze(context).status == "skipped"
