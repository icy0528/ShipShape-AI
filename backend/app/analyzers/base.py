"""Analyzer interface and shared normalization helpers.

Analyzers run deterministic tools with fixed arguments. They never execute,
import or install the scanned project. Evidence is sanitized before it is
persisted or returned to the browser.
"""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.logging import redact_text
from app.schemas.project import ProjectProfile

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MAX_EVIDENCE_LENGTH = 600


def sanitize_text(value: str | None, *, limit: int = 500) -> str:
    """Strip ANSI/control characters, redact credentials and truncate."""

    if not value:
        return ""
    cleaned = ANSI_ESCAPE.sub("", value)
    cleaned = CONTROL_CHARS.sub("", cleaned)
    cleaned = redact_text(cleaned, max_length=limit * 2).strip()
    if len(cleaned) > limit:
        cleaned = f"{cleaned[:limit]}…[truncated]"
    return cleaned


def relative_project_path(filename: str | None, project_root: Path) -> str | None:
    """Return a POSIX path inside the project, or None for external paths."""

    if not filename:
        return None
    try:
        candidate = Path(filename)
        if not candidate.is_absolute():
            candidate = project_root / candidate
        resolved = candidate.resolve()
        root = project_root.resolve()
        if not resolved.is_relative_to(root):
            return None
        return resolved.relative_to(root).as_posix()
    except (OSError, ValueError):
        return None


def build_fingerprint(*parts: object) -> str:
    raw = "|".join(str(part if part is not None else "") for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def read_source_line(
    project_root: Path, relative_path: str | None, line_number: int | None
) -> str | None:
    """Read a single source line without following paths outside the project."""

    if not relative_path or not line_number or line_number < 1:
        return None
    if line_number > 200_000:
        return None
    try:
        resolved_root = project_root.resolve()
        path = (resolved_root / relative_path).resolve()
        if not path.is_relative_to(resolved_root) or not path.is_file():
            return None
        if path.stat().st_size > 2 * 1024 * 1024:
            return None
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for current, line in enumerate(handle, start=1):
                if current == line_number:
                    return sanitize_text(line, limit=300)
    except OSError:
        return None
    return None


@dataclass(frozen=True)
class ArchitectureConfig:
    """Project-declared layer mapping and dependency rules."""

    source: str = "builtin-default"
    version: int = 0
    confirmed: bool = False
    layers: dict[str, tuple[str, ...]] = field(default_factory=dict)
    allowed_edges: tuple[tuple[str, str], ...] = ()
    forbidden_edges: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class AnalyzerContext:
    project_path: Path
    profile: ProjectProfile
    timeout_seconds: int
    max_findings: int
    structure_max_files: int = 800
    structure_min_duplicate_lines: int = 8
    structure_max_duplicate_clusters: int = 20
    structure_max_dead_functions: int = 20
    architecture: ArchitectureConfig = field(default_factory=ArchitectureConfig)


@dataclass
class FindingDraft:
    category: str
    severity: str
    title: str
    description: str
    file_path: str | None
    line_start: int | None
    line_end: int | None
    evidence: str | None
    confidence: str
    impact: str
    recommended_action: str
    source_tool: str
    rule_id: str
    fingerprint: str
    auto_fix_allowed: bool = False
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class AnalyzerResult:
    tool_name: str
    status: str
    findings: list[FindingDraft] = field(default_factory=list)
    duration_ms: int = 0
    error_summary: str | None = None
    limitations: list[str] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)


class Analyzer(ABC):
    """Deterministic analyzer contract (master prompt section 16)."""

    name: str
    supported_languages: tuple[str, ...] = ()
    supported_frameworks: tuple[str, ...] = ()
    base_limitations: tuple[str, ...] = ()

    @abstractmethod
    def can_run(self, profile: ProjectProfile) -> bool:
        """Whether this analyzer supports the detected project profile."""

    @abstractmethod
    def analyze(self, context: AnalyzerContext) -> AnalyzerResult:
        """Run the tool and return a normalized result. Must not raise."""

    @abstractmethod
    def normalize_results(
        self, raw_results: Any, context: AnalyzerContext
    ) -> list[FindingDraft]:
        """Convert tool-specific output into unified finding drafts."""
