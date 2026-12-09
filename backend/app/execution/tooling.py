"""Fixed-command subprocess helper with limits and sanitized output."""

from __future__ import annotations

import os
import resource
import signal
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.analyzers.base import sanitize_text


@dataclass(frozen=True)
class CommandResult:
    command_name: str
    exit_code: int | None
    status: str
    output: str
    duration_ms: int
    started_at: datetime
    finished_at: datetime


def run_command(
    name: str,
    argv: list[str],
    *,
    cwd: Path,
    timeout: int,
    env: dict[str, str],
    memory_mb: int,
    cpu_seconds: int,
    max_output: int,
) -> CommandResult:
    started_at = datetime.now(UTC)
    started = time.perf_counter()

    def _limits() -> None:
        os.setsid()
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
        limit = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        resource.setrlimit(resource.RLIMIT_FSIZE, (50 * 1024 * 1024, 50 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))

    process = subprocess.Popen(
        argv,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        preexec_fn=_limits,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            process.kill()
        stdout, stderr = process.communicate()
    duration_ms = int((time.perf_counter() - started) * 1000)
    finished_at = datetime.now(UTC)
    output = sanitize_text(
        ((stdout or "") + "\n" + (stderr or "")).strip(), limit=max_output
    )
    if timed_out:
        return CommandResult(
            name,
            None,
            "failed",
            f"执行超时（{timeout}s）。\n{output}",
            duration_ms,
            started_at,
            finished_at,
        )
    status = "passed" if process.returncode == 0 else "failed"
    return CommandResult(
        name,
        process.returncode,
        status,
        output,
        duration_ms,
        started_at,
        finished_at,
    )
