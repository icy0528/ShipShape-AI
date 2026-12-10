"""Exact duplicate block detection over normalized source lines.

Only text is read. Comments and import/package boilerplate are ignored so that
formatting differences do not hide an otherwise identical block.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.analyzers.structure.models import DuplicateCluster, Location

MAX_FILE_BYTES = 512 * 1024
MAX_LINES_PER_FILE = 5_000
SUPPORTED_SUFFIXES = (".py", ".java")


def _normalize_python(lines: list[str]) -> list[tuple[int, str]]:
    normalized: list[tuple[int, str]] = []
    for number, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith(("import ", "from ")):
            continue
        normalized.append((number, re.sub(r"\s+", " ", stripped)))
    return normalized


def _normalize_java(text: str) -> list[tuple[int, str]]:
    text = re.sub(
        r"/\*.*?\*/",
        lambda match: "\n" * match.group(0).count("\n"),
        text,
        flags=re.DOTALL,
    )
    text = re.sub(r"//[^\n]*", "", text)
    normalized: list[tuple[int, str]] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(("import ", "package ")):
            continue
        normalized.append((number, re.sub(r"\s+", " ", stripped)))
    return normalized


def _normalized_lines(
    project_path: Path, relative_path: str
) -> tuple[list[tuple[int, str]], str | None]:
    absolute = project_path / relative_path
    try:
        if absolute.stat().st_size > MAX_FILE_BYTES:
            return [], "size"
        text = absolute.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return [], "unreadable"
    if relative_path.endswith(".py"):
        normalized = _normalize_python(text.splitlines())
    else:
        normalized = _normalize_java(text)
    if len(normalized) > MAX_LINES_PER_FILE:
        return normalized[:MAX_LINES_PER_FILE], "truncated"
    return normalized, None


def _near(first: Location, second: Location, window: int) -> bool:
    if first.path != second.path:
        return False
    if first.line_start is None or second.line_start is None:
        return False
    return abs(first.line_start - second.line_start) < window


def detect_duplicates(
    project_path: Path,
    files: list[str],
    *,
    min_lines: int = 8,
    max_clusters: int = 20,
) -> tuple[list[DuplicateCluster], list[str]]:
    limitations: list[str] = []
    groups: dict[str, list[Location]] = {}
    snippets: dict[str, str] = {}
    size_skips = 0
    unreadable = 0
    truncated_files = 0
    budget = 200_000

    for relative_path in sorted(files):
        if not relative_path.endswith(SUPPORTED_SUFFIXES):
            continue
        normalized, reason = _normalized_lines(project_path, relative_path)
        if reason == "size":
            size_skips += 1
            continue
        if reason == "unreadable":
            unreadable += 1
            continue
        if reason == "truncated":
            truncated_files += 1
        if len(normalized) < min_lines:
            continue
        budget -= len(normalized)
        if budget <= 0:
            limitations.append("重复代码检测达到行数预算上限，其余文件未参与。")
            break
        texts = [item[1] for item in normalized]
        numbers = [item[0] for item in normalized]
        for start in range(0, len(texts) - min_lines + 1):
            window = tuple(texts[start : start + min_lines])
            digest = hashlib.sha256("\n".join(window).encode("utf-8")).hexdigest()
            groups.setdefault(digest, []).append(
                Location(
                    path=relative_path,
                    line_start=numbers[start],
                    line_end=numbers[start + min_lines - 1],
                )
            )
            snippets.setdefault(digest, " | ".join(window[:3])[:200])

    clusters: list[DuplicateCluster] = []
    reported: list[Location] = []
    ordered = sorted(
        groups.items(),
        key=lambda item: (
            item[1][0].path,
            item[1][0].line_start or 0,
            item[0],
        ),
    )
    for digest, locations in ordered:
        candidates: list[Location] = []
        for location in locations:
            if all(not _near(location, other, min_lines) for other in candidates):
                candidates.append(location)
            if len(candidates) >= 2:
                break
        if len(candidates) < 2:
            continue
        if any(
            _near(candidate, other, min_lines)
            for candidate in candidates[:2]
            for other in reported
        ):
            continue
        clusters.append(
            DuplicateCluster(
                locations=tuple(candidates[:2]),
                line_count=min_lines,
                digest=digest[:16],
                snippet=snippets.get(digest, ""),
            )
        )
        reported.extend(candidates[:2])
        if len(clusters) >= max_clusters:
            break

    if size_skips:
        limitations.append(
            f"{size_skips} 个文件超过 {MAX_FILE_BYTES // 1024}KB，未参与重复检测。"
        )
    if unreadable:
        limitations.append(f"{unreadable} 个文件无法读取，未参与重复检测。")
    if truncated_files:
        limitations.append(
            f"{truncated_files} 个文件超过 {MAX_LINES_PER_FILE} 行，仅检查前 "
            f"{MAX_LINES_PER_FILE} 行。"
        )
    limitations.append(
        "重复检测只识别归一化后完全一致的连续代码块，不做语义相似度判断。"
    )
    return clusters, limitations
