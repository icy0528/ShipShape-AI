"""CI incremental structure review and gate behavior."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.ci.structure_ci import (
    CiOptions,
    load_architecture_config,
    run_structure_ci,
)
from app.cli import main


def build_project(root: Path) -> None:
    (root / "app" / "api").mkdir(parents=True)
    (root / "app" / "repositories").mkdir(parents=True)
    (root / "app" / "api" / "orders.py").write_text(
        "import app.repositories.order_repo\n", encoding="utf-8"
    )
    (root / "app" / "repositories" / "order_repo.py").write_text(
        "class OrderRepository:\n    pass\n", encoding="utf-8"
    )
    (root / "app" / "helpers.py").write_text(
        "def orphan_helper(value):\n    return value + 1\n", encoding="utf-8"
    )


def write_diff(path: Path, files: list[str]) -> Path:
    path.write_text("\n".join(files) + "\n", encoding="utf-8")
    return path


def test_diff_scope_only_keeps_changed_files(tmp_path: Path) -> None:
    build_project(tmp_path)
    diff = write_diff(tmp_path / "changed.txt", ["app/api/orders.py"])

    code, report = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            fail_on="architecture",
        )
    )

    assert code == 1
    assert report["scope"]["changed_count"] == 1
    assert report["analysis"]["total_findings"] >= 2
    assert report["summary"]["scoped_findings"] == 1
    assert report["summary"]["new"] == 1
    finding = report["new_findings"][0]
    assert finding["rule_id"] == "arch.layer.controller_to_repository"
    assert finding["file_path"] == "app/api/orders.py"
    assert report["gate"]["passed"] is False


def test_empty_diff_scopes_nothing_and_passes(tmp_path: Path) -> None:
    build_project(tmp_path)
    diff = write_diff(tmp_path / "changed.txt", [])

    code, report = run_structure_ci(
        CiOptions(project_path=tmp_path, diff_file=diff, fail_on="any")
    )

    assert code == 0
    assert report["analysis"]["total_findings"] >= 2
    assert report["summary"]["scoped_findings"] == 0
    assert report["summary"]["new"] == 0


def test_baseline_excludes_existing_findings(tmp_path: Path) -> None:
    build_project(tmp_path)
    diff = write_diff(tmp_path / "changed.txt", ["app/api/orders.py"])
    baseline = tmp_path / "baseline.json"

    first_code, first = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            write_baseline_path=baseline,
            fail_on="none",
        )
    )
    assert first_code == 0
    assert first["summary"]["new"] == 1
    assert baseline.is_file()

    second_code, second = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            baseline_path=baseline,
            fail_on="architecture",
        )
    )
    assert second_code == 0
    assert second["summary"]["new"] == 0
    assert second["summary"]["existing"] == 1
    assert second["gate"]["passed"] is True

    (tmp_path / "app" / "api" / "returns.py").write_text(
        "import app.repositories.order_repo\n", encoding="utf-8"
    )
    write_diff(
        tmp_path / "changed.txt",
        ["app/api/orders.py", "app/api/returns.py"],
    )
    third_code, third = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            baseline_path=baseline,
            fail_on="architecture",
        )
    )
    assert third_code == 1
    assert third["summary"]["new"] == 1
    assert third["new_findings"][0]["file_path"] == "app/api/returns.py"


def test_baseline_is_auto_detected_from_shipshape_dir(tmp_path: Path) -> None:
    build_project(tmp_path)
    diff = write_diff(tmp_path / "changed.txt", ["app/api/orders.py"])
    baseline = tmp_path / ".shipshape" / "baseline.json"

    first_code, _ = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            write_baseline_path=baseline,
            fail_on="none",
        )
    )
    assert first_code == 0
    assert baseline.is_file()

    second_code, second = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            fail_on="architecture",
        )
    )
    assert second_code == 0
    assert second["baseline"]["loaded"] is True
    assert second["summary"]["existing"] == 1


def test_cli_writes_json_report(tmp_path: Path) -> None:
    build_project(tmp_path)
    diff = write_diff(tmp_path / "changed.txt", ["app/api/orders.py"])
    output = tmp_path / "report.json"

    code = main(
        [
            "structure-ci",
            "--path",
            str(tmp_path),
            "--diff-file",
            str(diff),
            "--format",
            "json",
            "--output",
            str(output),
            "--fail-on",
            "none",
        ]
    )

    assert code == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["summary"]["scoped_findings"] == 1
    assert report["gate"]["fail_on"] == "none"


def test_exclude_patterns_remove_fixture_findings(tmp_path: Path) -> None:
    build_project(tmp_path)
    diff = write_diff(tmp_path / "changed.txt", ["app/api/orders.py"])

    code, report = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            diff_file=diff,
            exclude=("app/api",),
            fail_on="architecture",
        )
    )

    assert code == 0
    assert report["analysis"]["excluded_findings"] == 1
    assert report["summary"]["scoped_findings"] == 0
    assert report["new_findings"] == []


def test_architecture_config_is_loaded(tmp_path: Path) -> None:
    config = tmp_path / "architecture.json"
    config.write_text(
        json.dumps(
            {
                "confirmed": True,
                "version": 3,
                "layers": {"controller": ["app/api"]},
                "forbidden_edges": [["controller", "repository"]],
            }
        ),
        encoding="utf-8",
    )

    loaded = load_architecture_config(config)

    assert loaded.source == "project-confirmed"
    assert loaded.confirmed is True
    assert loaded.version == 3
    assert loaded.layers["controller"] == ("app/api",)
    assert loaded.forbidden_edges == (("controller", "repository"),)


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_git_diff_scope(tmp_path: Path) -> None:
    build_project(tmp_path)
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    tracked = [
        tmp_path / "app" / "api" / "orders.py",
        tmp_path / "app" / "repositories" / "order_repo.py",
        tmp_path / "app" / "helpers.py",
    ]
    subprocess.run(
        ["git", "-C", str(tmp_path), "add", *[str(item) for item in tracked]],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=CI",
            "-c",
            "user.email=ci@example.com",
            "commit",
            "-m",
            "base",
        ],
        check=True,
        capture_output=True,
    )
    (tmp_path / "app" / "api" / "orders.py").write_text(
        "import app.repositories.order_repo\n\nTIMEOUT = 5\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["git", "-C", str(tmp_path), "add", "app/api/orders.py"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=CI",
            "-c",
            "user.email=ci@example.com",
            "commit",
            "-m",
            "change",
        ],
        check=True,
        capture_output=True,
    )

    code, report = run_structure_ci(
        CiOptions(
            project_path=tmp_path,
            base="HEAD~1",
            head="HEAD",
            fail_on="architecture",
        )
    )

    assert code == 1
    assert "app/api/orders.py" in report["scope"]["changed_files"]
    assert report["summary"]["new"] == 1
