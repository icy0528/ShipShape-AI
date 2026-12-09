"""Project storage layout and atomic publication.

Layout::

    <root>/
      .tmp/                       # uploads and extraction in progress
      <project-uuid>/
        original/                 # extracted, immutable project tree

Nothing here executes or imports uploaded code.
"""

from __future__ import annotations

import logging
import os
import shutil
import time
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

DIR_MODE = 0o750
FILE_MODE = 0o640
STALE_TEMP_SECONDS = 3600


class ProjectStorage:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.temp_root = root / ".tmp"

    def ensure_ready(self) -> None:
        self.root.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
        self.temp_root.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)

    def cleanup_stale_temp(self) -> None:
        """Best-effort removal of temp entries left behind by a crash."""

        if not self.temp_root.exists():
            return
        cutoff = time.time() - STALE_TEMP_SECONDS
        for entry in self.temp_root.iterdir():
            try:
                if entry.stat().st_mtime >= cutoff:
                    continue
                if entry.is_dir():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    entry.unlink(missing_ok=True)
                logger.warning("removed stale import temp entry: %s", entry.name)
            except OSError:  # pragma: no cover - best effort cleanup
                logger.warning("could not inspect temp entry: %s", entry.name)

    def new_upload_path(self) -> Path:
        self.ensure_ready()
        return self.temp_root / f"upload-{uuid.uuid4().hex}.zip"

    def new_extract_dir(self) -> Path:
        self.ensure_ready()
        path = self.temp_root / f"extract-{uuid.uuid4().hex}"
        path.mkdir(mode=DIR_MODE, parents=False, exist_ok=False)
        return path

    def publish(self, temp_dir: Path, project_id: uuid.UUID) -> Path:
        """Move an extracted tree into its permanent location atomically."""

        project_dir = self.root / str(project_id)
        if project_dir.exists():
            raise FileExistsError("project storage directory already exists")
        project_dir.mkdir(mode=DIR_MODE, parents=False, exist_ok=False)
        original = project_dir / "original"
        try:
            os.replace(temp_dir, original)
        except OSError:
            shutil.rmtree(project_dir, ignore_errors=True)
            raise
        return original

    def relative_path(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def remove(self, path: Path) -> None:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)

    def remove_upload(self, path: Path) -> None:
        path.unlink(missing_ok=True)
