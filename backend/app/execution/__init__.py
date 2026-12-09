"""Restricted patch executor (Phase 5).

Filesystem-isolated workspace, fixed commands, minimal environment, resource
limits and no original-project mutation. Not a full container sandbox.
"""

from app.execution.executor import ExecutionOutcome, RestrictedExecutor
from app.execution.tooling import CommandResult, run_command

__all__ = [
    "CommandResult",
    "ExecutionOutcome",
    "RestrictedExecutor",
    "run_command",
]
