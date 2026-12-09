"""Filesystem maintenance for isolated execution workspaces."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

logger = logging.getLogger(__name__)


def cleanup_stale_workspaces(root: Path, max_age_hours: int) -> int:
    """Remove stale scan work directories, returning the number removed.

    The database keeps patch/verification records; this only reclaims copied
    source trees. Recent and symlinked entries are left untouched.
    """

    root = root.resolve()
    if not root.exists():
        return 0
    cutoff = time.time() - max_age_hours * 3600
    removed = 0
    for entry in root.iterdir():
        try:
            if entry.is_symlink() or not entry.is_dir():
                continue
            if entry.stat().st_mtime >= cutoff:
                continue
            shutil.rmtree(entry, ignore_errors=True)
            removed += 1
            logger.info("removed stale workspace: %s", entry.name)
        except OSError:  # pragma: no cover - best effort
            logger.warning("could not clean workspace: %s", entry.name)
    return removed
