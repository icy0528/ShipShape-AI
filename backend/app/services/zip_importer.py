"""Safe ZIP inspection and extraction.

Design rules:

* The archive is fully validated (metadata only) before anything is written.
* ``ZipFile.extractall`` is never used; every member is streamed to an
  explicitly constructed path inside the destination directory.
* Path traversal, absolute paths, backslashes, symlinks, encrypted entries,
  duplicate paths, file/directory conflicts and resource abuse are rejected.
* Nothing from the archive is executed or imported.
"""

from __future__ import annotations

import os
import shutil
import stat
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import Settings

CHUNK_SIZE = 1024 * 1024
RATIO_CHECK_THRESHOLD = 1024 * 1024
MAX_SEGMENT_LENGTH = 255
MAX_PATH_LENGTH = 1024
DIR_MODE = 0o750
FILE_MODE = 0o640

RESERVED_WINDOWS_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class ZipSecurityError(Exception):
    """A rejected archive with a stable, client-safe error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ArchiveLimits:
    max_entries: int = 5_000
    max_total_bytes: int = 200 * 1024 * 1024
    max_file_bytes: int = 50 * 1024 * 1024
    max_compression_ratio: int = 200
    max_path_depth: int = 32

    @classmethod
    def from_settings(cls, settings: Settings) -> ArchiveLimits:
        return cls(
            max_entries=settings.upload_max_entries,
            max_total_bytes=settings.upload_max_extracted_size,
            max_file_bytes=settings.upload_max_single_file_size,
            max_compression_ratio=settings.upload_max_compression_ratio,
            max_path_depth=settings.upload_max_path_depth,
        )


@dataclass
class ArchiveStats:
    file_count: int = 0
    directory_count: int = 0
    total_bytes: int = 0
    by_extension: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class _Entry:
    info: zipfile.ZipInfo
    parts: tuple[str, ...]
    is_dir: bool


def _safe_label(raw: str) -> str:
    """Short, control-character-free label safe for error messages."""

    cleaned = "".join(ch if 32 <= ord(ch) < 127 and ch not in {'"', "'"} else "?" for ch in raw)
    return (cleaned.rsplit("/", 1)[-1] or "entry")[:80]


def _normalize_parts(raw_name: str, limits: ArchiveLimits) -> tuple[tuple[str, ...], bool]:
    if not raw_name:
        raise ZipSecurityError("invalid_entry_name", "Archive contains an empty entry name.")
    if "\\" in raw_name:
        raise ZipSecurityError(
            "backslash_path",
            f"Archive entry {_safe_label(raw_name)!r} contains a backslash path.",
        )
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_name):
        raise ZipSecurityError(
            "invalid_entry_name",
            f"Archive entry {_safe_label(raw_name)!r} contains control characters.",
        )
    if raw_name.startswith("/"):
        raise ZipSecurityError("absolute_path", "Archive contains an absolute path entry.")
    if ":" in raw_name:
        raise ZipSecurityError(
            "invalid_entry_name",
            f"Archive entry {_safe_label(raw_name)!r} contains a drive or stream separator.",
        )

    is_dir = raw_name.endswith("/")
    trimmed = raw_name.rstrip("/")
    if not trimmed:
        raise ZipSecurityError("invalid_entry_name", "Archive contains an empty entry name.")

    raw_parts = trimmed.split("/")
    if any(part in {"", ".", ".."} for part in raw_parts):
        raise ZipSecurityError(
            "path_traversal",
            f"Archive entry {_safe_label(raw_name)!r} escapes the project directory.",
        )
    if len(raw_parts) > limits.max_path_depth:
        raise ZipSecurityError(
            "path_too_deep",
            f"Archive entry {_safe_label(raw_name)!r} exceeds the path depth limit.",
        )

    normalized: list[str] = []
    for part in raw_parts:
        if len(part) > MAX_SEGMENT_LENGTH:
            raise ZipSecurityError(
                "invalid_entry_name",
                f"Archive entry {_safe_label(raw_name)!r} has an over-long path segment.",
            )
        if part != part.strip():
            raise ZipSecurityError(
                "invalid_entry_name",
                f"Archive entry {_safe_label(raw_name)!r} has leading or trailing spaces.",
            )
        if part.endswith("."):
            raise ZipSecurityError(
                "invalid_entry_name",
                f"Archive entry {_safe_label(raw_name)!r} has a trailing dot.",
            )
        stem = part.split(".", 1)[0].upper()
        if stem in RESERVED_WINDOWS_NAMES:
            raise ZipSecurityError(
                "invalid_entry_name",
                f"Archive entry {_safe_label(raw_name)!r} uses a reserved name.",
            )
        normalized.append(unicodedata.normalize("NFC", part))

    canonical = "/".join(normalized)
    if len(canonical) > MAX_PATH_LENGTH:
        raise ZipSecurityError("invalid_entry_name", "Archive contains an over-long path.")
    return tuple(normalized), is_dir


class SafeZipImporter:
    def __init__(self, limits: ArchiveLimits) -> None:
        self.limits = limits

    def extract(self, archive_path: Path, destination: Path) -> ArchiveStats:
        """Validate and extract; on any error the destination is removed."""

        try:
            with zipfile.ZipFile(archive_path) as archive:
                entries, directories = self._validate(archive)
                return self._extract_entries(archive, entries, directories, destination)
        except ZipSecurityError:
            shutil.rmtree(destination, ignore_errors=True)
            raise
        except (
            zipfile.BadZipFile,
            EOFError,
            RuntimeError,
            NotImplementedError,
            ValueError,
        ) as exc:
            shutil.rmtree(destination, ignore_errors=True)
            raise ZipSecurityError(
                "corrupt_archive", "The ZIP archive is corrupt or unreadable."
            ) from exc
        except OSError as exc:
            shutil.rmtree(destination, ignore_errors=True)
            raise ZipSecurityError(
                "storage_error", "The project could not be written to storage."
            ) from exc

    def _validate(self, archive: zipfile.ZipFile) -> tuple[list[_Entry], set[str]]:
        infos = archive.infolist()
        if len(infos) > self.limits.max_entries:
            raise ZipSecurityError(
                "too_many_entries",
                f"Archive contains more than {self.limits.max_entries} entries.",
            )

        entries: list[_Entry] = []
        seen: set[str] = set()
        file_paths: set[str] = set()
        directories: set[str] = set()
        total_bytes = 0
        file_count = 0

        for info in infos:
            if info.flag_bits & 0x1:
                raise ZipSecurityError("encrypted_entry", "Encrypted archives are not supported.")

            mode = info.external_attr >> 16
            file_type = stat.S_IFMT(mode)
            if file_type == stat.S_IFLNK:
                raise ZipSecurityError("symlink_entry", "Archive contains a symbolic link entry.")
            if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ZipSecurityError(
                    "unsupported_entry_type",
                    "Archive contains a special file entry.",
                )

            parts, is_dir = _normalize_parts(info.filename, self.limits)
            canonical = "/".join(parts)
            key = canonical.casefold()
            if key in seen:
                raise ZipSecurityError(
                    "duplicate_entry",
                    f"Archive contains a duplicate path {canonical!r}.",
                )
            seen.add(key)

            for depth in range(1, len(parts)):
                directories.add("/".join(parts[:depth]).casefold())

            if is_dir:
                if info.file_size:
                    raise ZipSecurityError(
                        "invalid_entry_name",
                        f"Directory entry {canonical!r} declares file content.",
                    )
                directories.add(key)
                entries.append(_Entry(info=info, parts=parts, is_dir=True))
                continue

            file_count += 1
            if info.file_size > self.limits.max_file_bytes:
                raise ZipSecurityError(
                    "file_too_large",
                    f"Archive member {_safe_label(info.filename)!r} exceeds the size limit.",
                )
            total_bytes += info.file_size
            if total_bytes > self.limits.max_total_bytes:
                raise ZipSecurityError(
                    "archive_too_large",
                    "Extracted content exceeds the configured total size limit.",
                )
            compressed = info.compress_size
            if info.file_size > RATIO_CHECK_THRESHOLD and (
                compressed <= 0
                or info.file_size / compressed > self.limits.max_compression_ratio
            ):
                raise ZipSecurityError(
                    "suspicious_compression_ratio",
                    "Archive contains a suspicious compression ratio.",
                )
            file_paths.add(key)
            entries.append(_Entry(info=info, parts=parts, is_dir=False))

        if file_count == 0:
            raise ZipSecurityError("empty_archive", "Archive contains no project files.")
        if file_paths & directories:
            raise ZipSecurityError(
                "path_conflict", "Archive contains conflicting file and directory paths."
            )
        return entries, directories

    def _extract_entries(
        self,
        archive: zipfile.ZipFile,
        entries: list[_Entry],
        directories: set[str],
        destination: Path,
    ) -> ArchiveStats:
        stats = ArchiveStats(directory_count=len(directories))
        destination_real = destination.resolve()

        for entry in entries:
            target = destination.joinpath(*entry.parts)
            target_real = target.resolve()
            if not target_real.is_relative_to(destination_real):
                raise ZipSecurityError(
                    "path_traversal", "Archive entry resolves outside the destination."
                )

            if entry.is_dir:
                target.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
                continue

            target.parent.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
            written = self._write_member(archive, entry.info, target, stats)
            stats.file_count += 1
            stats.total_bytes += written
            extension = target.suffix.lower().lstrip(".") or "(none)"
            stats.by_extension[extension] = stats.by_extension.get(extension, 0) + 1

        if any(path.is_symlink() for path in destination.rglob("*")):
            raise ZipSecurityError(
                "symlink_entry", "Archive extraction produced an unexpected symlink."
            )
        return stats

    def _write_member(
        self,
        archive: zipfile.ZipFile,
        info: zipfile.ZipInfo,
        target: Path,
        stats: ArchiveStats,
    ) -> int:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        flags |= getattr(os, "O_NOFOLLOW", 0)
        written = 0
        try:
            fd = os.open(target, flags, FILE_MODE)
            with os.fdopen(fd, "wb") as output, archive.open(info) as source:
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > self.limits.max_file_bytes:
                        label = _safe_label(info.filename)
                        raise ZipSecurityError(
                            "file_too_large",
                            f"Archive member {label!r} exceeds the size limit.",
                        )
                    if stats.total_bytes + written > self.limits.max_total_bytes:
                        raise ZipSecurityError(
                            "archive_too_large",
                            "Extracted content exceeds the configured total size limit.",
                        )
                    output.write(chunk)
        except (
            zipfile.BadZipFile,
            EOFError,
            RuntimeError,
            NotImplementedError,
            ValueError,
        ) as exc:
            raise ZipSecurityError(
                "corrupt_archive", "The ZIP archive is corrupt or unreadable."
            ) from exc
        return written
