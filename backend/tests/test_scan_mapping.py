"""Normalization, path safety, redaction and fingerprint tests."""

from __future__ import annotations

from pathlib import Path

from app.analyzers.bandit_analyzer import BanditAnalyzer
from app.analyzers.base import (
    AnalyzerContext,
    build_fingerprint,
    relative_project_path,
    sanitize_text,
)
from app.analyzers.ruff_analyzer import RuffAnalyzer
from app.schemas.project import DetectedTechnology, ProjectProfile


def make_context(root: Path) -> AnalyzerContext:
    profile = ProjectProfile(
        primary_language="Python",
        languages=[
            DetectedTechnology(
                key="python",
                name="Python",
                category="language",
                confidence="high",
                confidence_reason="test fixture",
            )
        ],
    )
    return AnalyzerContext(
        project_path=root, profile=profile, timeout_seconds=30, max_findings=50
    )


def test_sanitize_text_removes_ansi_controls_and_secrets() -> None:
    raw = "\x1b[31mpassword = 'super-secret-value'\x1b[0m\x00\nnext line"

    cleaned = sanitize_text(raw, limit=500)

    assert "\x1b" not in cleaned
    assert "\x00" not in cleaned
    assert "super-secret-value" not in cleaned
    assert "[REDACTED]" in cleaned
    assert "next line" in cleaned


def test_sanitize_text_truncates() -> None:
    cleaned = sanitize_text("a" * 700, limit=50)
    assert len(cleaned) <= 70
    assert cleaned.endswith("…[truncated]")


def test_relative_project_path_rejects_outside_paths(tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("print(1)\n")

    assert relative_project_path(str(root / "app.py"), root) == "app.py"
    assert relative_project_path("/etc/passwd", root) is None
    assert relative_project_path("../../etc/passwd", root) is None


def test_fingerprint_is_stable_and_sensitive() -> None:
    first = build_fingerprint("bandit", "B105", "app.py", 3, "password")
    second = build_fingerprint("bandit", "B105", "app.py", 3, "password")
    other = build_fingerprint("bandit", "B105", "app.py", 4, "password")

    assert first == second
    assert first != other
    assert len(first) == 32


def test_bandit_normalization_maps_severity_and_hides_external_path(
    tmp_path: Path,
) -> None:
    context = make_context(tmp_path)
    raw = [
        {
            "test_id": "B105",
            "test_name": "hardcoded_password_string",
            "issue_severity": "HIGH",
            "issue_confidence": "HIGH",
            "issue_text": "Possible hardcoded password",
            "filename": "/etc/passwd",
            "line_number": 3,
            "line_range": [3, 4],
            "code": "password = 'super-secret-value'",
            "issue_cwe": {"id": 259},
        }
    ]

    findings = BanditAnalyzer().normalize_results(raw, context)

    assert len(findings) == 1
    finding = findings[0]
    assert finding.category == "security"
    assert finding.severity == "high"
    assert finding.confidence == "high"
    assert finding.file_path is None
    assert finding.line_start == 3
    assert finding.line_end == 4
    assert "super-secret-value" not in (finding.evidence or "")
    assert "CWE-259" in finding.impact
    assert finding.source_tool == "bandit"
    assert finding.rule_id == "B105"
    assert finding.auto_fix_allowed is False


def test_bandit_normalization_deduplicates_same_finding(tmp_path: Path) -> None:
    context = make_context(tmp_path)
    item = {
        "test_id": "B602",
        "test_name": "subprocess_popen_with_shell_equals_true",
        "issue_severity": "HIGH",
        "issue_confidence": "HIGH",
        "issue_text": "shell=True",
        "filename": "app.py",
        "line_number": 6,
        "line_range": [6],
        "code": "subprocess.Popen('ls', shell=True)",
    }

    findings = BanditAnalyzer().normalize_results([item, item], context)

    assert len(findings) == 1
    assert findings[0].file_path == "app.py"


def test_ruff_normalization_maps_rule_families(tmp_path: Path) -> None:
    context = make_context(tmp_path)
    (tmp_path / "app.py").write_text("return missing_name\n", encoding="utf-8")
    raw = [
        {
            "code": "F821",
            "message": "Undefined name `missing_name`",
            "filename": str(tmp_path / "app.py"),
            "location": {"row": 1, "column": 8},
            "end_location": {"row": 1, "column": 20},
        },
        {
            "code": "B006",
            "message": "Mutable default argument",
            "filename": str(tmp_path / "app.py"),
            "location": {"row": 1, "column": 1},
            "end_location": {"row": 1, "column": 2},
        },
        {
            "code": "F401",
            "message": "Unused import",
            "filename": str(tmp_path / "app.py"),
            "location": {"row": 1, "column": 1},
            "end_location": {"row": 1, "column": 2},
        },
    ]

    findings = RuffAnalyzer().normalize_results(raw, context)
    by_rule = {finding.rule_id: finding for finding in findings}

    assert by_rule["F821"].category == "reliability"
    assert by_rule["F821"].severity == "high"
    assert by_rule["B006"].severity == "medium"
    assert by_rule["F401"].category == "maintainability"
    assert by_rule["F401"].severity == "low"
    assert by_rule["F821"].file_path == "app.py"
    assert by_rule["F821"].line_start == 1
    assert by_rule["F821"].line_end == 1
    assert by_rule["F821"].evidence == "return missing_name"
    assert all(finding.auto_fix_allowed is False for finding in findings)
