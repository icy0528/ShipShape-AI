"""Bounded, redacted project context for audit agents."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.analyzers.base import sanitize_text
from app.schemas.project import ProjectProfile

IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
}
MANIFEST_NAMES = (
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "Dockerfile",
    "docker-compose.yml",
    "compose.yaml",
    "nginx.conf",
    "README.md",
)


@dataclass(frozen=True)
class ProjectContext:
    text: str
    file_count: int
    sampled_files: int


def build_project_context(
    project_path: Path,
    profile: ProjectProfile,
    findings: list[dict[str, object]],
    *,
    max_chars: int,
) -> ProjectContext:
    """Build a deterministic, size-limited text snapshot.

    Full source is deliberately not sent. Agents receive the profile,
    deterministic findings, a file inventory and small manifest excerpts.
    """

    files: list[tuple[str, int]] = []
    for path in sorted(project_path.rglob("*")):
        if len(files) >= 300:
            break
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.relative_to(project_path).parts):
            continue
        try:
            files.append((path.relative_to(project_path).as_posix(), path.stat().st_size))
        except OSError:
            continue

    sections: list[str] = []
    sections.append("## Project profile")
    sections.append(_profile_text(profile))
    sections.append("\n## File inventory (sampled, relative paths)")
    sections.extend(f"- {name} ({size} bytes)" for name, size in files)
    if len(files) >= 300:
        sections.append("- ... inventory truncated at 300 files")

    if findings:
        sections.append("\n## Deterministic findings (not exhaustive)")
        for finding in findings[:30]:
            sections.append(
                "- [{severity}] {rule} at {file}:{line} - {title}".format(
                    severity=finding.get("severity", "info"),
                    rule=finding.get("rule_id", "unknown"),
                    file=finding.get("file_path") or "project",
                    line=finding.get("line_start") or "?",
                    title=finding.get("title", ""),
                )
            )
            description = str(finding.get("description") or "")
            if description:
                sections.append(f"  {description[:300]}")

    sections.append("\n## Manifest excerpts")
    for name in MANIFEST_NAMES:
        path = project_path / name
        if not path.is_file():
            continue
        try:
            if path.stat().st_size > 200_000:
                continue
            excerpt = path.read_text(encoding="utf-8", errors="replace")[:3000]
        except OSError:
            continue
        sections.append(f"### {name}\n{excerpt}")

    text = sanitize_text("\n".join(sections), limit=max_chars)
    return ProjectContext(text=text, file_count=len(files), sampled_files=len(files))


def _profile_text(profile: ProjectProfile) -> str:
    def names(items: list) -> str:
        return ", ".join(f"{item.name}({item.confidence})" for item in items) or "none"

    return "\n".join(
        [
            f"- primary_language: {profile.primary_language or 'unknown'}",
            f"- languages: {names(profile.languages)}",
            f"- frameworks: {names(profile.frameworks)}",
            f"- package_managers: {names(profile.package_managers)}",
            f"- databases: {names(profile.databases)}",
            f"- caches: {names(profile.caches)}",
            f"- deployment: {names(profile.deployment)}",
        ]
    )
