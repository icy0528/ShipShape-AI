"""File inventory and manifest parsing for stack detection.

Only metadata and small text files are read. Nothing is executed, imported or
installed. Unreadable manifests degrade confidence instead of failing the scan.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from app.analyzers.stack_rules import (
    IGNORED_DIRECTORIES,
    MANIFEST_READ_LIMIT,
    MAX_FILES,
)
from app.schemas.project import FileStats

_REQUIREMENT_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")
_EXTENSION_LIMIT = 20


def normalize_dependency(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip().lower())


@dataclass
class ProjectIndex:
    root: Path
    files: dict[str, Path]
    stats: FileStats
    truncated: bool = False

    def has(self, relative_path: str) -> bool:
        return relative_path in self.files

    def first(self, *names: str) -> str | None:
        lowered = {name.lower() for name in names}
        for relative_path in sorted(self.files):
            if relative_path.rsplit("/", 1)[-1].lower() in lowered:
                return relative_path
        return None

    def find(self, *names: str) -> list[str]:
        lowered = {name.lower() for name in names}
        return [
            relative_path
            for relative_path in sorted(self.files)
            if relative_path.rsplit("/", 1)[-1].lower() in lowered
        ]

    def read_text(self, relative_path: str, limit: int = MANIFEST_READ_LIMIT) -> str | None:
        path = self.files.get(relative_path)
        if path is None:
            return None
        try:
            with path.open("rb") as handle:
                data = handle.read(limit)
        except OSError:
            return None
        return data.decode("utf-8", errors="ignore")

    def first_with_suffix(self, *suffixes: str) -> str | None:
        lowered = tuple(suffix.lower() for suffix in suffixes)
        for relative_path in sorted(self.files):
            if relative_path.lower().endswith(lowered):
                return relative_path
        return None

    def count_suffix(self, *suffixes: str) -> int:
        lowered = tuple(suffix.lower() for suffix in suffixes)
        return sum(1 for name in self.files if name.lower().endswith(lowered))


@dataclass
class DependencyIndex:
    python: dict[str, set[str]] = field(default_factory=dict)
    node: dict[str, set[str]] = field(default_factory=dict)
    text_docs: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    has_package_json: bool = False

    def _lookup(self, table: dict[str, set[str]], names: tuple[str, ...]) -> str | None:
        for name in names:
            sources = table.get(normalize_dependency(name))
            if sources:
                return sorted(sources)[0]
        return None

    @property
    def package_json_valid(self) -> bool:
        """True when a package.json exists and parsed successfully."""

        return self.has_package_json and not any(
            "package.json" in warning for warning in self.warnings
        )

    def python_source(self, *names: str) -> str | None:
        return self._lookup(self.python, names)

    def node_source(self, *names: str) -> str | None:
        return self._lookup(self.node, names)

    def text_source(self, token: str) -> str | None:
        lowered = token.lower()
        for relative_path, text in sorted(self.text_docs.items()):
            if lowered in text:
                return relative_path
        return None

    def compose_images(self) -> dict[str, str]:
        """Map lowercase image name -> compose file, for well-known services."""

        images: dict[str, str] = {}
        for relative_path, text in self.text_docs.items():
            if (
                not relative_path.rsplit("/", 1)[-1]
                .lower()
                .startswith(("docker-compose", "compose."))
            ):
                continue
            for match in re.finditer(r"image:\s*[\"']?([A-Za-z0-9._/-]+)", text):
                image = match.group(1).rsplit("/", 1)[-1].split(":", 1)[0].lower()
                images.setdefault(image, relative_path)
        return images


def build_project_index(root: Path, max_files: int = MAX_FILES) -> ProjectIndex:
    files: dict[str, Path] = {}
    by_extension: dict[str, int] = {}
    total_bytes = 0
    directories = 0
    truncated = False

    for current, dirnames, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        kept: list[str] = []
        for name in sorted(dirnames):
            candidate = current_path / name
            if name in IGNORED_DIRECTORIES or candidate.is_symlink():
                continue
            kept.append(name)
        dirnames[:] = kept
        directories += len(kept)

        for name in sorted(filenames):
            path = current_path / name
            if path.is_symlink():
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if len(files) >= max_files:
                truncated = True
                break
            relative = path.relative_to(root).as_posix()
            files[relative] = path
            total_bytes += size
            extension = path.suffix.lower().lstrip(".") or "(none)"
            by_extension[extension] = by_extension.get(extension, 0) + 1
        if truncated:
            break

    ordered = dict(sorted(by_extension.items(), key=lambda item: (-item[1], item[0])))
    if len(ordered) > _EXTENSION_LIMIT:
        kept_items = list(ordered.items())[: _EXTENSION_LIMIT - 1]
        remainder = sum(count for _, count in list(ordered.items())[_EXTENSION_LIMIT - 1 :])
        ordered = dict(kept_items)
        ordered["other"] = remainder

    stats = FileStats(
        total_files=len(files),
        total_directories=directories,
        total_bytes=total_bytes,
        by_extension=ordered,
    )
    return ProjectIndex(root=root, files=files, stats=stats, truncated=truncated)


def load_dependencies(index: ProjectIndex) -> DependencyIndex:
    deps = DependencyIndex()
    _load_package_json(index, deps)
    _load_python_manifests(index, deps)
    _load_text_documents(index, deps)
    return deps


def _record(table: dict[str, set[str]], name: str, source: str) -> None:
    normalized = normalize_dependency(name)
    if not normalized or normalized == "python":
        return
    table.setdefault(normalized, set()).add(source)


def _load_package_json(index: ProjectIndex, deps: DependencyIndex) -> None:
    manifests = index.find("package.json")[:3]
    if manifests:
        deps.has_package_json = True
    for manifest in manifests:
        text = index.read_text(manifest)
        if text is None:
            deps.warnings.append(f"{manifest}: unreadable")
            continue
        try:
            payload = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            deps.warnings.append(f"{manifest}: invalid JSON")
            continue
        if not isinstance(payload, dict):
            deps.warnings.append(f"{manifest}: unexpected JSON shape")
            continue
        for section in ("dependencies", "devDependencies", "peerDependencies"):
            values = payload.get(section)
            if isinstance(values, dict):
                for name in values:
                    _record(deps.node, str(name), manifest)


def _parse_requirement_line(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped.startswith(("#", "-")):
        return None
    match = _REQUIREMENT_NAME.match(stripped)
    return match.group(1) if match else None


def _load_python_manifests(index: ProjectIndex, deps: DependencyIndex) -> None:
    for manifest in index.find("requirements.txt", "requirements-dev.txt", "requirements.in")[:5]:
        text = index.read_text(manifest)
        if text is None:
            deps.warnings.append(f"{manifest}: unreadable")
            continue
        for line in text.splitlines():
            name = _parse_requirement_line(line)
            if name:
                _record(deps.python, name, manifest)

    pyproject = index.first("pyproject.toml")
    if pyproject:
        text = index.read_text(pyproject)
        if text is None:
            deps.warnings.append(f"{pyproject}: unreadable")
        else:
            try:
                payload = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                deps.warnings.append(f"{pyproject}: invalid TOML")
            else:
                project = payload.get("project", {})
                for requirement in project.get("dependencies", []) or []:
                    name = _parse_requirement_line(str(requirement))
                    if name:
                        _record(deps.python, name, pyproject)
                optional = project.get("optional-dependencies", {}) or {}
                for group in optional.values():
                    for requirement in group or []:
                        name = _parse_requirement_line(str(requirement))
                        if name:
                            _record(deps.python, name, pyproject)
                poetry = payload.get("tool", {}).get("poetry", {})
                for name in poetry.get("dependencies") or {}:
                    _record(deps.python, str(name), pyproject)

    pipfile = index.first("Pipfile")
    if pipfile:
        text = index.read_text(pipfile)
        if text is None:
            deps.warnings.append(f"{pipfile}: unreadable")
        else:
            try:
                payload = tomllib.loads(text)
            except tomllib.TOMLDecodeError:
                deps.warnings.append(f"{pipfile}: invalid TOML")
            else:
                for section in ("packages", "dev-packages"):
                    for name in payload.get(section, {}) or {}:
                        _record(deps.python, str(name), pipfile)


def _load_text_documents(index: ProjectIndex, deps: DependencyIndex) -> None:
    candidates = []
    candidates.extend(index.find("pom.xml", "build.gradle", "build.gradle.kts"))
    candidates.extend(
        index.find("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")
    )
    for relative_path in candidates[:8]:
        text = index.read_text(relative_path)
        if text is not None:
            deps.text_docs[relative_path] = text.lower()
