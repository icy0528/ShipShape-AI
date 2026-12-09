"""Controlled subprocess execution for deterministic scanners.

Fixed argv arrays only, no shell, neutral working directory, minimal
environment, hard timeout and process-group termination.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ToolExecution:
    returncode: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False


def minimal_environment(home: Path) -> dict[str, str]:
    """Environment without application secrets or user site packages."""

    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONNOUSERSITE": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }


def run_tool(
    argv: list[str],
    *,
    cwd: Path,
    timeout_seconds: int,
    env: dict[str, str],
) -> ToolExecution:
    started = time.perf_counter()
    process = subprocess.Popen(
        argv,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        shell=False,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        _kill_process_group(process)
        stdout, stderr = process.communicate()
        return ToolExecution(
            returncode=-1,
            stdout=stdout or "",
            stderr=stderr or "",
            duration_ms=int((time.perf_counter() - started) * 1000),
            timed_out=True,
        )
    return ToolExecution(
        returncode=process.returncode,
        stdout=stdout or "",
        stderr=stderr or "",
        duration_ms=int((time.perf_counter() - started) * 1000),
    )


def _kill_process_group(process: subprocess.Popen[str]) -> None:
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        process.kill()
