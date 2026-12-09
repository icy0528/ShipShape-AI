"""Reconstruct a Git patch from verified, approval-bound actions only.

Never archives a test workspace: uploaded tests can write arbitrary files there.
Only original source and the exact persisted approved changes enter this export.
"""

from __future__ import annotations

import difflib
import hashlib
from pathlib import Path

from app.core.errors import ConflictError
from app.policies.engine import PolicyItem
from app.services.sarif import source_uri

MAX_EXPORT_FILE_BYTES = 2 * 1024 * 1024


def _git_path(path: str) -> str:
    """Git's C-style path quoting uses octal UTF-8 bytes, not JSON \\u escapes."""
    value = ""
    for byte in path.encode("utf-8"):
        if 32 <= byte < 127 and byte not in (34, 92):
            value += chr(byte)
        else:
            value += f"\\{byte:03o}"
    return f'"{value}"'


def render_verified_patch(project_path: Path, items: list[PolicyItem]) -> str:
    if not items:
        raise ConflictError("没有已验证修复可供下载。", code="patch_not_verified")
    grouped: dict[str, list] = {}
    for item in items:
        patch = item.action.patch
        if not item.executable or patch is None or source_uri(patch.file_path) is None:
            raise ConflictError("补丁内容或路径已变化。", code="patch_export_conflict")
        grouped.setdefault(patch.file_path, []).append(patch)

    chunks: list[str] = []
    root = project_path.resolve()
    for relative, patches in sorted(grouped.items()):
        path = root / relative
        # Reject symlink components even if their destination happens to be inside root.
        if any(part.is_symlink() for part in [path, *path.parents]) or not (
            path.resolve().is_relative_to(root) and path.is_file()
        ):
            raise ConflictError("原始文件不可用。", code="patch_source_unavailable")
        if path.stat().st_size > MAX_EXPORT_FILE_BYTES:
            raise ConflictError("文件超过补丁导出大小限制。", code="patch_export_too_large")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if any(patch.original_sha256 != digest for patch in patches):
            raise ConflictError("原始文件摘要与审批不符。", code="patch_source_changed")
        try:
            original = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ConflictError("仅支持 UTF-8 文本补丁。", code="patch_export_conflict") from exc
        if "\0" in original:
            raise ConflictError("不支持二进制补丁。", code="patch_export_conflict")
        lines = original.splitlines(keepends=True)
        boundary = len(lines) + 1
        for patch in sorted(patches, key=lambda item: item.line_start, reverse=True):
            if not (1 <= patch.line_start <= patch.line_end < boundary):
                raise ConflictError("补丁行范围无效或重叠。", code="patch_export_conflict")
            replacement = patch.replacement
            if replacement and not replacement.endswith("\n"):
                replacement += "\n"
            lines[patch.line_start - 1:patch.line_end] = [replacement] if replacement else []
            boundary = patch.line_start
        updated = "".join(lines)
        if updated == original:
            continue
        before, after = _git_path(f"a/{relative}"), _git_path(f"b/{relative}")
        chunks.append(f"diff --git {before} {after}\n")
        for line in difflib.unified_diff(
            original.splitlines(keepends=True), updated.splitlines(keepends=True),
            fromfile=before, tofile=after,
        ):
            chunks.append(line)
            if not line.endswith("\n"):
                chunks.append("\n\\ No newline at end of file\n")
    if not chunks:
        raise ConflictError("没有可导出的源文件变更。", code="patch_not_verified")
    return "".join(chunks)
