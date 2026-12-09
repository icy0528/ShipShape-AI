"""Security tests for ZIP validation and extraction."""

from __future__ import annotations

import stat
import warnings
import zipfile
from pathlib import Path

import pytest

from app.services.zip_importer import (
    ArchiveLimits,
    SafeZipImporter,
    ZipSecurityError,
)
from tests.helpers import (
    build_duplicate_zip,
    build_symlink_zip,
    build_zip,
)


def extract(tmp_path: Path, payload: bytes, limits: ArchiveLimits | None = None):
    archive_path = tmp_path / "archive.zip"
    archive_path.write_bytes(payload)
    destination = tmp_path / "out"
    destination.mkdir()
    importer = SafeZipImporter(limits or ArchiveLimits())
    return importer.extract(archive_path, destination)


def rejected_code(tmp_path: Path, payload: bytes, limits: ArchiveLimits | None = None) -> str:
    with pytest.raises(ZipSecurityError) as excinfo:
        extract(tmp_path, payload, limits)
    assert not (tmp_path / "out").exists(), "failed extraction must clean up"
    return excinfo.value.code


def test_path_traversal_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({"../evil.txt": b"x"})) == "path_traversal"


def test_absolute_path_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({"/etc/passwd": b"x"})) == "absolute_path"


def test_backslash_path_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({"a\\b.txt": b"x"})) == "backslash_path"


def test_drive_letter_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({"C:/evil.txt": b"x"})) == "invalid_entry_name"


def test_control_characters_are_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({"bad\x01.txt": b"x"})) == "invalid_entry_name"


def test_trailing_dot_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({"file./name.txt": b"x"})) == "invalid_entry_name"


def test_symlink_entry_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_symlink_zip()) == "symlink_entry"


def test_duplicate_entries_are_rejected(tmp_path: Path) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        payload = build_duplicate_zip()
    assert rejected_code(tmp_path, payload) == "duplicate_entry"


def test_conflicting_file_and_directory_paths_are_rejected(tmp_path: Path) -> None:
    payload = build_zip({"a": b"file", "a/b.txt": b"x"})
    assert rejected_code(tmp_path, payload) == "path_conflict"


def test_empty_archive_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, build_zip({})) == "empty_archive"


def test_corrupt_archive_is_rejected(tmp_path: Path) -> None:
    assert rejected_code(tmp_path, b"this is not a zip archive") == "corrupt_archive"


def test_too_many_entries_are_rejected(tmp_path: Path) -> None:
    payload = build_zip({f"file-{index}.txt": b"x" for index in range(3)})
    assert rejected_code(tmp_path, payload, ArchiveLimits(max_entries=2)) == "too_many_entries"


def test_single_file_limit_is_enforced(tmp_path: Path) -> None:
    payload = build_zip({"large.bin": b"x" * 64})
    assert (
        rejected_code(tmp_path, payload, ArchiveLimits(max_file_bytes=32))
        == "file_too_large"
    )


def test_total_size_limit_is_enforced(tmp_path: Path) -> None:
    payload = build_zip({"a.bin": b"x" * 20, "b.bin": b"y" * 20})
    limits = ArchiveLimits(max_file_bytes=100, max_total_bytes=30)
    assert rejected_code(tmp_path, payload, limits) == "archive_too_large"


def test_compression_ratio_limit_is_enforced(tmp_path: Path) -> None:
    payload = build_zip({"bomb.bin": b"\0" * (3 * 1024 * 1024)})
    limits = ArchiveLimits(
        max_file_bytes=10 * 1024 * 1024,
        max_total_bytes=20 * 1024 * 1024,
        max_compression_ratio=2,
    )
    assert rejected_code(tmp_path, payload, limits) == "suspicious_compression_ratio"


def test_path_depth_limit_is_enforced(tmp_path: Path) -> None:
    payload = build_zip({"a/b/c.txt": b"x"})
    assert rejected_code(tmp_path, payload, ArchiveLimits(max_path_depth=2)) == "path_too_deep"


def test_encrypted_entries_are_rejected(tmp_path: Path) -> None:
    archive_path = tmp_path / "encrypted.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("secret.txt", b"data")

    with zipfile.ZipFile(archive_path) as archive:
        archive.infolist()[0].flag_bits |= 0x1
        with pytest.raises(ZipSecurityError) as excinfo:
            SafeZipImporter(ArchiveLimits())._validate(archive)

    assert excinfo.value.code == "encrypted_entry"


def test_valid_archive_is_extracted_without_exec_bits(tmp_path: Path) -> None:
    payload = build_zip(
        {
            "app/main.py": "print('hello')\n",
            "README.md": b"# demo",
            "empty/": b"",
        }
    )

    stats = extract(tmp_path, payload)

    destination = tmp_path / "out"
    assert (destination / "app" / "main.py").read_text() == "print('hello')\n"
    assert (destination / "README.md").read_bytes() == b"# demo"
    assert (destination / "empty").is_dir()
    assert stats.file_count == 2
    assert stats.directory_count == 2
    assert stats.total_bytes == len("print('hello')\n") + len("# demo")
    assert stats.by_extension["py"] == 1
    assert stats.by_extension["md"] == 1
    mode = (destination / "app" / "main.py").stat().st_mode
    assert not mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
