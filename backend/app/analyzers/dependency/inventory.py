"""Parse Python, npm and Maven dependency manifests without executing code."""

from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from app.analyzers.dependency.models import DependencyInventory, DependencyPackage

PRUNE_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "dist",
    "build",
    "target",
    "__pycache__",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "vendor",
}
REQUIREMENT_RE = re.compile(
    r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)\s*(?:\[[^\]]*\])?\s*"
    r"==\s*([A-Za-z0-9][A-Za-z0-9_.+-]*)",
)
EXACT_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.+-]+)?$")
MAX_MANIFEST_BYTES = 4 * 1024 * 1024


def build_inventory(
    project_path: Path, *, max_packages: int = 1_000
) -> DependencyInventory:
    inventory = DependencyInventory()
    seen: set[tuple[str, str, str]] = set()

    manifests = _find_manifests(project_path)
    if not manifests:
        inventory.limitations.append("未发现可解析的依赖清单。")
        return inventory

    for path in manifests:
        relative = path.relative_to(project_path).as_posix()
        if relative not in inventory.manifests:
            inventory.manifests.append(relative)
        try:
            packages = _parse_manifest(project_path, path, inventory)
        except (
            OSError,
            ValueError,
            AttributeError,
            TypeError,
            json.JSONDecodeError,
            tomllib.TOMLDecodeError,
            ElementTree.ParseError,
        ):
            inventory.limitations.append(f"清单 {relative} 无法解析，已跳过。")
            continue
        for package in packages:
            if package.key in seen:
                continue
            if len(inventory.packages) >= max_packages:
                inventory.truncated = True
                continue
            seen.add(package.key)
            inventory.packages.append(package)

    if inventory.truncated:
        inventory.limitations.append(
            f"依赖数量超过 {max_packages} 条上限，仅分析前 {max_packages} 条。"
        )
    if inventory.unpinned:
        inventory.limitations.append(
            f"有 {inventory.unpinned} 条依赖未使用精确版本，未参与漏洞匹配。"
        )
    if any(path.suffix == ".gradle" for path in _find_other_build_files(project_path)):
        inventory.limitations.append("尚未解析 Gradle 依赖清单。")
    if (project_path / "go.mod").is_file():
        inventory.limitations.append("尚未解析 Go 模块依赖。")
    if (project_path / "Cargo.toml").is_file():
        inventory.limitations.append("尚未解析 Rust/Cargo 依赖。")
    return inventory


def _find_manifests(project_path: Path) -> list[Path]:
    results: list[Path] = []
    for root, dirs, files in os.walk(project_path):
        dirs[:] = sorted(name for name in dirs if name not in PRUNE_DIRS)
        current = Path(root)
        for filename in sorted(files):
            if (
                filename.startswith("requirements")
                and filename.endswith(".txt")
            ) or filename in {
                "pyproject.toml",
                "Pipfile.lock",
                "package-lock.json",
                "package.json",
                "pom.xml",
            }:
                results.append(current / filename)
    results.sort(key=lambda path: (_manifest_priority(path.name), str(path)))
    return results


def _manifest_priority(filename: str) -> int:
    if filename.startswith("requirements"):
        return 0
    if filename == "Pipfile.lock":
        return 1
    if filename == "pyproject.toml":
        return 2
    if filename == "package-lock.json":
        return 3
    if filename == "package.json":
        return 4
    if filename == "pom.xml":
        return 5
    return 9


def _find_other_build_files(project_path: Path) -> list[Path]:
    results: list[Path] = []
    for root, dirs, files in os.walk(project_path):
        dirs[:] = [name for name in dirs if name not in PRUNE_DIRS]
        current = Path(root)
        for filename in files:
            if filename in {"build.gradle", "build.gradle.kts"}:
                results.append(current / filename)
    return results


def _parse_manifest(
    project_path: Path, path: Path, inventory: DependencyInventory
) -> list[DependencyPackage]:
    if path.stat().st_size > MAX_MANIFEST_BYTES:
        inventory.limitations.append(
            f"清单 {path.name} 超过 4MB，已跳过。"
        )
        return []
    relative = path.relative_to(project_path).as_posix()
    if path.name.startswith("requirements"):
        return _parse_requirements(path, relative, inventory)
    if path.name == "pyproject.toml":
        return _parse_pyproject(path, relative, inventory)
    if path.name == "Pipfile.lock":
        return _parse_pipfile_lock(path, relative, inventory)
    if path.name == "package-lock.json":
        return _parse_package_lock(path, relative, inventory)
    if path.name == "package.json":
        sibling_lock = path.with_name("package-lock.json")
        if sibling_lock.is_file():
            return []
        return _parse_package_json(path, relative, inventory)
    if path.name == "pom.xml":
        return _parse_pom(path, relative, inventory)
    return []


def _parse_requirements(
    path: Path, relative: str, inventory: DependencyInventory
) -> list[DependencyPackage]:
    packages: list[DependencyPackage] = []
    for number, raw in enumerate(
        path.read_text(encoding="utf-8", errors="replace").splitlines(),
        start=1,
    ):
        line = raw.split(" #", 1)[0].split(";", 1)[0].strip()
        if not line or line.startswith(("#", "-")):
            continue
        match = REQUIREMENT_RE.match(line)
        if not match:
            if "==" not in line and line and not line.startswith(("http", "git+")):
                inventory.unpinned += 1
            continue
        packages.append(
            DependencyPackage(
                ecosystem="PyPI",
                name=match.group(1),
                version=match.group(2),
                manifest=relative,
                line=number,
            )
        )
    return packages


def _parse_pyproject(
    path: Path, relative: str, inventory: DependencyInventory
) -> list[DependencyPackage]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    packages: list[DependencyPackage] = []
    project = data.get("project")
    if isinstance(project, dict):
        packages.extend(
            _exact_requirements(project.get("dependencies"), relative, inventory)
        )
        optional = project.get("optional-dependencies")
        if isinstance(optional, dict):
            for group, values in optional.items():
                packages.extend(
                    _exact_requirements(
                        values, relative, inventory, scope=f"optional:{group}"
                    )
                )
    poetry = (data.get("tool") or {}).get("poetry")
    if isinstance(poetry, dict):
        for section, scope in (
            ("dependencies", "runtime"),
            ("dev-dependencies", "development"),
        ):
            values = poetry.get(section)
            if not isinstance(values, dict):
                continue
            for name, spec in values.items():
                if name.lower() == "python":
                    continue
                version = _poetry_exact_version(spec)
                if version:
                    packages.append(
                        DependencyPackage(
                            ecosystem="PyPI",
                            name=name,
                            version=version,
                            manifest=relative,
                            scope=scope,
                        )
                    )
                else:
                    inventory.unpinned += 1
    return packages


def _exact_requirements(
    values: Any,
    relative: str,
    inventory: DependencyInventory,
    *,
    scope: str = "runtime",
) -> list[DependencyPackage]:
    if not isinstance(values, list):
        return []
    packages: list[DependencyPackage] = []
    for raw in values:
        if not isinstance(raw, str):
            continue
        match = REQUIREMENT_RE.match(raw)
        if match:
            packages.append(
                DependencyPackage(
                    ecosystem="PyPI",
                    name=match.group(1),
                    version=match.group(2),
                    manifest=relative,
                    scope=scope,
                )
            )
        else:
            inventory.unpinned += 1
    return packages


def _poetry_exact_version(spec: Any) -> str | None:
    if isinstance(spec, str):
        value = spec.strip()
        if value.startswith("=="):
            value = value[2:]
        return value if EXACT_VERSION_RE.match(value) else None
    if isinstance(spec, dict):
        return _poetry_exact_version(spec.get("version"))
    return None


def _parse_pipfile_lock(
    path: Path, relative: str, inventory: DependencyInventory
) -> list[DependencyPackage]:
    data = json.loads(path.read_text(encoding="utf-8"))
    packages: list[DependencyPackage] = []
    for section, scope in (("default", "runtime"), ("develop", "development")):
        entries = data.get(section)
        if not isinstance(entries, dict):
            continue
        for name, value in entries.items():
            version = ""
            if isinstance(value, dict):
                version = str(value.get("version") or "")
            version = version.removeprefix("==")
            if EXACT_VERSION_RE.match(version):
                packages.append(
                    DependencyPackage(
                        ecosystem="PyPI",
                        name=name,
                        version=version,
                        manifest=relative,
                        scope=scope,
                    )
                )
            else:
                inventory.unpinned += 1
    return packages


def _parse_package_lock(
    path: Path, relative: str, inventory: DependencyInventory
) -> list[DependencyPackage]:
    data = json.loads(path.read_text(encoding="utf-8"))
    packages: list[DependencyPackage] = []
    entries = data.get("packages")
    if isinstance(entries, dict):
        for key, value in entries.items():
            if not isinstance(value, dict) or not key:
                continue
            name = key.rsplit("node_modules/", 1)[-1]
            if not name:
                continue
            version = str(value.get("version") or "")
            if not version:
                continue
            license_value = value.get("license")
            if isinstance(license_value, dict):
                license_value = license_value.get("type")
            packages.append(
                DependencyPackage(
                    ecosystem="npm",
                    name=name,
                    version=version,
                    manifest=relative,
                    scope="development" if value.get("dev") else "runtime",
                    license=(
                        str(license_value) if license_value else None
                    ),
                )
            )
        return packages
    dependencies = data.get("dependencies")
    if isinstance(dependencies, dict):
        _walk_npm_v1(dependencies, relative, packages)
    return packages


def _walk_npm_v1(
    dependencies: dict[str, Any], relative: str, packages: list[DependencyPackage]
) -> None:
    for name, value in dependencies.items():
        if not isinstance(value, dict):
            continue
        version = str(value.get("version") or "")
        if version:
            packages.append(
                DependencyPackage(
                    ecosystem="npm",
                    name=name,
                    version=version,
                    manifest=relative,
                    scope="development" if value.get("dev") else "runtime",
                )
            )
        nested = value.get("dependencies")
        if isinstance(nested, dict):
            _walk_npm_v1(nested, relative, packages)


def _parse_package_json(
    path: Path, relative: str, inventory: DependencyInventory
) -> list[DependencyPackage]:
    data = json.loads(path.read_text(encoding="utf-8"))
    packages: list[DependencyPackage] = []
    for section, scope in (
        ("dependencies", "runtime"),
        ("devDependencies", "development"),
    ):
        entries = data.get(section)
        if not isinstance(entries, dict):
            continue
        for name, version in entries.items():
            value = str(version).strip()
            if EXACT_VERSION_RE.match(value):
                packages.append(
                    DependencyPackage(
                        ecosystem="npm",
                        name=name,
                        version=value,
                        manifest=relative,
                        scope=scope,
                    )
                )
            else:
                inventory.unpinned += 1
    return packages


def _parse_pom(
    path: Path, relative: str, inventory: DependencyInventory
) -> list[DependencyPackage]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    upper = raw.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("pom.xml DTD/entity declarations are not supported")
    root = ElementTree.fromstring(raw)
    properties = {
        _local_name(child.tag): (child.text or "").strip()
        for child in root.findall("./properties/*")
    }
    packages: list[DependencyPackage] = []
    for dependency in root.findall(".//dependencies/dependency"):
        group = _child_text(dependency, "groupId")
        artifact = _child_text(dependency, "artifactId")
        version = _child_text(dependency, "version")
        scope = _child_text(dependency, "scope") or "runtime"
        if not group or not artifact:
            continue
        resolved = _resolve_properties(version, properties)
        if not resolved or "${" in resolved:
            inventory.unpinned += 1
            continue
        packages.append(
            DependencyPackage(
                ecosystem="Maven",
                name=f"{group}:{artifact}",
                version=resolved,
                manifest=relative,
                scope=scope,
            )
        )
    return packages


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child_text(node: ElementTree.Element, name: str) -> str:
    for child in node:
        if _local_name(child.tag) == name:
            return (child.text or "").strip()
    return ""


def _resolve_properties(version: str, properties: dict[str, str]) -> str:
    if not version:
        return ""
    resolved = version
    for key, value in properties.items():
        resolved = resolved.replace(f"${{{key}}}", value)
    return resolved
