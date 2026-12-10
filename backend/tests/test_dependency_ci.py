"""Dependency CI gate and CLI behavior."""

from __future__ import annotations

import json
from pathlib import Path

from app.ci.dependency_ci import DependencyCiOptions, run_dependency_ci
from app.cli import main


def write_project(root: Path) -> None:
    (root / "requirements.txt").write_text(
        "requests==2.19.0\n", encoding="utf-8"
    )
    (root / "app.py").write_text("print('ok')\n", encoding="utf-8")


def test_gate_fails_on_high_severity(tmp_path: Path) -> None:
    write_project(tmp_path)

    code, report = run_dependency_ci(
        DependencyCiOptions(project_path=tmp_path, fail_on="high")
    )

    assert code == 1
    assert report["gate"]["passed"] is False
    assert report["findings"][0]["advisory_id"] == "CVE-2018-18074"
    assert report["findings"][0]["fixed_version"] == "2.20.0"


def test_gate_can_be_disabled(tmp_path: Path) -> None:
    write_project(tmp_path)

    code, report = run_dependency_ci(
        DependencyCiOptions(project_path=tmp_path, fail_on="none")
    )

    assert code == 0
    assert report["gate"]["passed"] is True


def test_gate_threshold_above_finding_passes(tmp_path: Path) -> None:
    write_project(tmp_path)

    code, report = run_dependency_ci(
        DependencyCiOptions(project_path=tmp_path, fail_on="critical")
    )

    assert code == 0
    assert report["analysis"]["profile"]["vulnerabilities"] == 1


def test_cli_writes_json_report(tmp_path: Path) -> None:
    write_project(tmp_path)
    output = tmp_path / "dependency-report.json"

    code = main(
        [
            "dependency-ci",
            "--path",
            str(tmp_path),
            "--fail-on",
            "high",
            "--format",
            "json",
            "--output",
            str(output),
        ]
    )

    assert code == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["gate"]["fail_on"] == "high"
    assert report["analysis"]["profile"]["packages"] == 1
