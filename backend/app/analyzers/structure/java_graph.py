"""Lightweight Java source graph (package/import/annotation/field level).

This parser never compiles or executes Java code and performs no type
resolution. It is intentionally conservative: when a dependency cannot be
resolved to a project class, no edge is produced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.analyzers.structure.catalog import (
    ANNOTATION_LAYERS,
    CLASS_SUFFIX_LAYERS,
    segment_layer,
)
from app.analyzers.structure.models import Edge, Node, StructureGraph

MAX_FILE_BYTES = 512 * 1024

PACKAGE_RE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.MULTILINE)
IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.MULTILINE)
TYPE_RE = re.compile(r"\b(class|interface|enum|record)\s+([A-Za-z_]\w*)")
ANNOTATION_RE = re.compile(r"@([A-Za-z_]\w*)")
EXTENDS_RE = re.compile(r"\bextends\s+([\w.<>,\s]+?)(?:\s+implements|\s*\{)", re.DOTALL)
IMPLEMENTS_RE = re.compile(r"\bimplements\s+([\w.<>,\s]+?)\s*\{", re.DOTALL)
FIELD_RE = re.compile(
    r"(?:private|protected|public)\s+(?:static\s+)?(?:final\s+)?"
    r"([A-Za-z_][\w.<>\[\], ?]*?)\s+([A-Za-z_]\w*)\s*(?:=|;)"
)


@dataclass
class _JavaType:
    fqcn: str
    simple: str
    package: str
    path: str
    line: int
    layer: str | None
    imports: dict[str, str] = field(default_factory=dict)
    import_lines: dict[str, int] = field(default_factory=dict)
    extends: list[str] = field(default_factory=list)
    implements: list[str] = field(default_factory=list)
    body: str = ""


def _line_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _layer(annotations: set[str], package: str, name: str) -> str | None:
    for annotation in annotations:
        if annotation in ANNOTATION_LAYERS:
            return ANNOTATION_LAYERS[annotation]
    package_layer = segment_layer(package.split("."))
    if package_layer:
        return package_layer
    for suffix, layer in CLASS_SUFFIX_LAYERS:
        if name.endswith(suffix):
            return layer
    return None


def _strip_comments(text: str) -> str:
    text = re.sub(
        r"/\*.*?\*/",
        lambda match: "\n" * match.group(0).count("\n"),
        text,
        flags=re.DOTALL,
    )
    return re.sub(r"//[^\n]*", "", text)


def _identifiers(value: str) -> list[str]:
    return re.findall(r"[A-Za-z_]\w*", value)


class _JavaIndex:
    def __init__(self) -> None:
        self.by_fqcn: dict[str, _JavaType] = {}
        self.by_simple: dict[str, list[_JavaType]] = {}

    def add(self, item: _JavaType) -> None:
        self.by_fqcn.setdefault(item.fqcn, item)
        self.by_simple.setdefault(item.simple, []).append(item)

    def resolve(self, simple: str, context: _JavaType) -> _JavaType | None:
        if simple in context.imports:
            return self.by_fqcn.get(context.imports[simple])
        for candidate in self.by_simple.get(simple, []):
            if candidate.package == context.package:
                return candidate
        if len(self.by_simple.get(simple, [])) == 1:
            return self.by_simple[simple][0]
        return None


def _parse_file(
    project_path: Path, relative_path: str, text: str
) -> list[_JavaType]:
    package_match = PACKAGE_RE.search(text)
    package = package_match.group(1) if package_match else "(default)"
    imports: dict[str, str] = {}
    import_lines: dict[str, int] = {}
    for match in IMPORT_RE.finditer(text):
        fqcn = match.group(1)
        simple = fqcn.rsplit(".", 1)[-1]
        if not simple:
            continue
        imports[simple] = fqcn
        import_lines[simple] = _line_at(text, match.start())
    body = _strip_comments(text)

    types: list[_JavaType] = []
    for match in TYPE_RE.finditer(text):
        kind, name = match.group(1), match.group(2)
        if kind == "record" and name.lower() == "record":
            continue
        prefix = text[max(0, match.start() - 800) : match.start()]
        prefix = prefix.rsplit("}", 1)[-1]
        annotations = set(ANNOTATION_RE.findall(prefix))
        item = _JavaType(
            fqcn=f"{package}.{name}",
            simple=name,
            package=package,
            path=relative_path,
            line=_line_at(text, match.start()),
            layer=_layer(annotations, package, name),
            imports=dict(imports),
            import_lines=dict(import_lines),
            body=body,
        )
        extends_match = EXTENDS_RE.search(text, match.end())
        if extends_match:
            item.extends = _identifiers(extends_match.group(1))
        implements_match = IMPLEMENTS_RE.search(text, match.end())
        if implements_match:
            item.implements = _identifiers(implements_match.group(1))
        types.append(item)
    if not types:
        simple = Path(relative_path).stem
        types.append(
            _JavaType(
                fqcn=f"{package}.{simple}",
                simple=simple,
                package=package,
                path=relative_path,
                line=1,
                layer=_layer(set(), package, simple),
                imports=dict(imports),
                import_lines=dict(import_lines),
                body=body,
            )
        )
    return types


def _field_references(item: _JavaType) -> list[tuple[str, int]]:
    references: list[tuple[str, int]] = []
    for match in FIELD_RE.finditer(item.body):
        type_name = match.group(1)
        line = _line_at(item.body, match.start())
        for identifier in _identifiers(type_name):
            references.append((identifier, line))
    constructor = re.compile(
        rf"(?:public|protected|private)?\s*{re.escape(item.simple)}\s*\(([^)]*)\)"
    )
    for match in constructor.finditer(item.body):
        line = _line_at(item.body, match.start())
        for parameter in match.group(1).split(","):
            parts = parameter.strip().split()
            if len(parts) >= 2:
                for identifier in _identifiers(parts[0]):
                    references.append((identifier, line))
    return references


def build_java_graph(
    project_path: Path, files: list[str]
) -> tuple[StructureGraph, StructureGraph, list[str]]:
    graph = StructureGraph()
    package_graph = StructureGraph()
    limitations: list[str] = []
    selected = [
        path
        for path in files
        if path.endswith(".java")
        and not path.endswith(("package-info.java", "module-info.java"))
    ]
    main_sources = [path for path in selected if "src/main/java/" in path]
    if main_sources:
        selected = main_sources
        limitations.append("仅分析 src/main/java 下的主代码，测试代码未参与结构检查。")

    index = _JavaIndex()
    failed = 0
    skipped = 0
    for relative_path in selected:
        absolute = project_path / relative_path
        try:
            if absolute.stat().st_size > MAX_FILE_BYTES:
                skipped += 1
                continue
            text = absolute.read_text(encoding="utf-8", errors="replace")
        except OSError:
            failed += 1
            continue
        for item in _parse_file(project_path, relative_path, text):
            index.add(item)

    edge_map: dict[tuple[str, str], Edge] = {}
    package_edges: dict[tuple[str, str], Edge] = {}
    for item in index.by_fqcn.values():
        graph.nodes[item.fqcn] = Node(
            key=item.fqcn,
            name=item.simple,
            path=item.path,
            line=item.line,
            layer=item.layer,
            language="java",
            kind="class",
        )
        package_key = item.package
        package_graph.nodes.setdefault(
            package_key,
            Node(
                key=package_key,
                name=package_key,
                path=item.path,
                line=1,
                layer=None,
                language="java",
                kind="package",
            ),
        )
        for simple, line in item.import_lines.items():
            target = index.by_fqcn.get(item.imports.get(simple, ""))
            if target is None or target is item:
                continue
            _add_edge(
                edge_map,
                item.fqcn,
                target.fqcn,
                "import",
                item.path,
                line,
            )
            if target.package != item.package:
                _add_package_edge(
                    package_edges,
                    item.package,
                    target.package,
                    item.path,
                    line,
                )
        for identifier in [*item.extends, *item.implements]:
            target = index.resolve(identifier, item)
            if target is None or target is item:
                continue
            _add_edge(edge_map, item.fqcn, target.fqcn, "inherit", item.path, item.line)
            if target.package != item.package:
                _add_package_edge(
                    package_edges, item.package, target.package, item.path, item.line
                )
        for identifier, line in _field_references(item):
            target = index.resolve(identifier, item)
            if target is None or target is item:
                continue
            _add_edge(edge_map, item.fqcn, target.fqcn, "field", item.path, line)

    graph.edges = list(edge_map.values())
    graph.limitations.extend(limitations)
    package_graph.edges = list(package_edges.values())
    package_graph.limitations.extend(limitations)
    if skipped:
        graph.limitations.append(
            f"{skipped} 个 Java 文件超过 {MAX_FILE_BYTES // 1024}KB，未参与结构检查。"
        )
    if failed:
        graph.limitations.append(f"{failed} 个 Java 文件无法读取，未参与结构检查。")
    return graph, package_graph, limitations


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
    existing = edge_map.get((source, target))
    if existing is not None and (existing.line or 0) <= (line or 0):
        return
    edge_map[(source, target)] = Edge(
        source_key=source,
        target_key=target,
        kind=kind,
        path=path,
        line=line,
        label=kind,
    )


def _add_package_edge(
    edge_map: dict[tuple[str, str], Edge],
    source: str,
    target: str,
    path: str,
    line: int | None,
) -> None:
    if source == target:
        return
    edge_map.setdefault(
        (source, target),
        Edge(
            source_key=source,
            target_key=target,
            kind="import",
            path=path,
            line=line,
            label="import",
        ),
    )
