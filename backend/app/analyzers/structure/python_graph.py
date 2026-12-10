"""Python module dependency graph built from ``ast`` (no imports executed)."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from app.analyzers.structure.catalog import segment_layer
from app.analyzers.structure.models import (
    Edge,
    FunctionNode,
    Node,
    StructureGraph,
)

MAX_FILE_BYTES = 512 * 1024
ENTRY_DECORATORS = {
    "route",
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "websocket",
    "command",
    "task",
    "fixture",
    "main",
}
ENTRY_NAMES = {"main"}
FRAMEWORK_HOOKS = {
    "setUp",
    "tearDown",
    "setUpClass",
    "tearDownClass",
    "setup_method",
    "teardown_method",
}


@dataclass
class _ParsedModule:
    module: str
    path: str
    tree: ast.Module
    is_package: bool


def _module_name(relative_path: str) -> tuple[str, bool]:
    stem = relative_path[:-3] if relative_path.endswith(".py") else relative_path
    parts = stem.split("/")
    is_package = parts[-1] == "__init__"
    if is_package:
        parts = parts[:-1]
    return ".".join(part for part in parts if part), is_package


def _resolve_module(name: str, index: dict[str, str]) -> str | None:
    if not name:
        return None
    if name in index:
        return name
    parts = name.split(".")
    for size in range(len(parts), 0, -1):
        candidate = ".".join(parts[:size])
        if candidate in index:
            return candidate
    return None


def _base_module(
    current_module: str, is_package: bool, node_module: str | None, level: int
) -> str:
    if level == 0:
        return node_module or ""
    parts = [part for part in current_module.split(".") if part]
    package_parts = parts if is_package else parts[:-1]
    up = level - 1
    if up > len(package_parts):
        return ""
    base_parts = package_parts[: len(package_parts) - up]
    if node_module:
        base_parts = [*base_parts, *node_module.split(".")]
    return ".".join(base_parts)


def _exports(tree: ast.Module) -> set[str]:
    exported: set[str] = set()
    for statement in tree.body:
        value = None
        targets: list[ast.expr] = []
        if isinstance(statement, ast.Assign):
            value = statement.value
            targets = list(statement.targets)
        elif isinstance(statement, ast.AnnAssign):
            value = statement.value
            targets = [statement.target]
        else:
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == "__all__"
            for target in targets
        ):
            continue
        if isinstance(value, (ast.List, ast.Tuple)):
            exported.update(
                item.value
                for item in value.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            )
    return exported


def _decorator_names(node: ast.AST) -> list[str]:
    names: list[str] = []
    for decorator in getattr(node, "decorator_list", []):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name):
            names.append(target.id)
        elif isinstance(target, ast.Attribute):
            names.append(target.attr)
    return names


def _is_entry(node: ast.AST, name: str) -> bool:
    if name in ENTRY_NAMES:
        return True
    lowered = [item.lower() for item in _decorator_names(node)]
    return any(item in ENTRY_DECORATORS or "route" in item for item in lowered)


def _collect_functions(
    tree: ast.Module, path: str, exported: set[str]
) -> list[FunctionNode]:
    functions: list[FunctionNode] = []

    def add(node: ast.AST, class_name: str | None) -> None:
        name = getattr(node, "name", "")
        if not name:
            return
        functions.append(
            FunctionNode(
                name=name,
                path=path,
                line=getattr(node, "lineno", 1),
                class_name=class_name,
                is_entry=_is_entry(node, name),
                is_exported=name in exported,
            )
        )

    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add(statement, None)
        elif isinstance(statement, ast.ClassDef):
            for child in statement.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    add(child, statement.name)
    return functions


def _references(tree: ast.Module) -> tuple[set[str], set[str]]:
    names: set[str] = set()
    attributes: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            attributes.add(node.attr)
    return names, attributes


def _layer_for(path: str) -> str | None:
    if Path(path).stem == "__init__":
        return None
    segments = [*path.split("/")[:-1], Path(path).stem]
    return segment_layer(segments)


def build_python_graph(project_path: Path, files: list[str]) -> StructureGraph:
    graph = StructureGraph()
    parsed_modules: list[_ParsedModule] = []
    skipped: list[str] = []
    failed: list[str] = []

    for relative_path in files:
        absolute = project_path / relative_path
        try:
            if absolute.stat().st_size > MAX_FILE_BYTES:
                skipped.append(relative_path)
                continue
            text = absolute.read_text(encoding="utf-8", errors="replace")
        except OSError:
            failed.append(relative_path)
            continue
        module, is_package = _module_name(relative_path)
        try:
            tree = ast.parse(text, filename=relative_path)
        except (SyntaxError, ValueError):
            failed.append(relative_path)
            continue
        parsed_modules.append(
            _ParsedModule(
                module=module,
                path=relative_path,
                tree=tree,
                is_package=is_package,
            )
        )

    index: dict[str, str] = {}
    for parsed in parsed_modules:
        if parsed.module:
            index.setdefault(parsed.module, parsed.path)

    edge_map: dict[tuple[str, str], Edge] = {}
    functions: list[FunctionNode] = []
    names: set[str] = set()
    attributes: set[str] = set()

    for parsed in parsed_modules:
        key = parsed.module or parsed.path
        graph.nodes[key] = Node(
            key=key,
            name=parsed.module or parsed.path,
            path=parsed.path,
            line=1,
            layer=_layer_for(parsed.path),
            language="python",
            kind="module",
        )
        exported = _exports(parsed.tree)
        functions.extend(_collect_functions(parsed.tree, parsed.path, exported))
        file_names, file_attributes = _references(parsed.tree)
        names.update(file_names)
        attributes.update(file_attributes)

        for node in ast.walk(parsed.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = _resolve_module(alias.name, index)
                    if target:
                        _add_edge(
                            edge_map, key, target, "import", parsed.path, node.lineno
                        )
            elif isinstance(node, ast.ImportFrom):
                base = _base_module(
                    parsed.module, parsed.is_package, node.module, node.level
                )
                if not base:
                    continue
                for alias in node.names:
                    candidate = f"{base}.{alias.name}" if base else alias.name
                    target = _resolve_module(candidate, index) or _resolve_module(
                        base, index
                    )
                    if target:
                        _add_edge(
                            edge_map, key, target, "import", parsed.path, node.lineno
                        )

    referenced = names | attributes
    dead: list[FunctionNode] = []
    for function in functions:
        name = function.name
        if function.is_entry or function.is_exported:
            continue
        if name.startswith("__") and name.endswith("__"):
            continue
        if name.startswith("test_") or name in FRAMEWORK_HOOKS:
            continue
        if name in referenced:
            continue
        dead.append(function)

    graph.edges = list(edge_map.values())
    graph.dead_functions = dead
    if skipped:
        graph.limitations.append(
            f"{len(skipped)} 个 Python 文件超过 {MAX_FILE_BYTES // 1024}KB，未参与结构检查。"
        )
    if failed:
        graph.limitations.append(
            f"{len(failed)} 个 Python 文件无法读取或解析，未参与结构检查。"
        )
    return graph


def _add_edge(
    edge_map: dict[tuple[str, str], Edge],
    source: str,
    target: str,
    kind: str,
    path: str,
    line: int | None,
) -> None:
    if source == target:
        return
    key = (source, target)
    existing = edge_map.get(key)
    if existing is not None and (existing.line or 0) <= (line or 0):
        return
    edge_map[key] = Edge(
        source_key=source,
        target_key=target,
        kind=kind,
        path=path,
        line=line,
        label=kind,
    )
