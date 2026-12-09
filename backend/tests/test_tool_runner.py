"""Controlled subprocess helper tests."""

from __future__ import annotations

import sys
from pathlib import Path

from app.analyzers.tool_runner import minimal_environment, run_tool


def test_minimal_environment_excludes_application_secrets() -> None:
    env = minimal_environment(Path("/tmp"))

    assert "LLM_API_KEY" not in env
    assert "DATABASE_URL" not in env
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env["HOME"] == "/tmp"


def test_run_tool_times_out_and_kills_process(tmp_path: Path) -> None:
    execution = run_tool(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        cwd=tmp_path,
        timeout_seconds=1,
        env=minimal_environment(tmp_path),
    )

    assert execution.timed_out is True
    assert execution.returncode == -1
    assert execution.duration_ms < 4000


def test_executor_fixed_argv_does_not_interpret_shell_metacharacters(
    tmp_path: Path,
) -> None:
    from app.execution.tooling import run_command

    marker = tmp_path / "shell-injection"
    result = run_command(
        "echo",
        [
            sys.executable,
            "-c",
            "import sys; print(sys.argv[1])",
            f"; touch {marker}",
        ],
        cwd=tmp_path,
        timeout=10,
        env=minimal_environment(tmp_path),
        memory_mb=256,
        cpu_seconds=5,
        max_output=2000,
    )

    assert result.status == "passed"
    assert str(marker) in result.output
    assert not marker.exists()


def test_run_tool_captures_output(tmp_path: Path) -> None:
    execution = run_tool(
        [sys.executable, "-c", "print('hello')"],
        cwd=tmp_path,
        timeout_seconds=10,
        env=minimal_environment(tmp_path),
    )

    assert execution.returncode == 0
    assert execution.stdout.strip() == "hello"
    assert execution.timed_out is False
