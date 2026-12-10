"""In-memory data structures for structural checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Location:
    path: str
    line_start: int | None = None
    line_end: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_path": self.path,
            "line_start": self.line_start,
            "line_end": self.line_end,
        }


@dataclass(frozen=True)
class FunctionNode:
    name: str
    path: str
    line: int
    class_name: str | None = None
    is_entry: bool = False
    is_exported: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "line": self.line,
            "class_name": self.class_name,
            "entry": self.is_entry,
            "exported": self.is_exported,
        }


@dataclass
class Node:
    key: str
    name: str
    path: str
    line: int
    layer: str | None
    language: str
    kind: str  # module | class | package

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "path": self.path,
            "line": self.line,
            "layer": self.layer,
            "language": self.language,
            "kind": self.kind,
        }


@dataclass(frozen=True)
class Edge:
    source_key: str
    target_key: str
    kind: str
    path: str
    line: int | None
    label: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source_key,
            "target": self.target_key,
            "kind": self.kind,
            "path": self.path,
            "line": self.line,
        }


@dataclass(frozen=True)
class DuplicateCluster:
    locations: tuple[Location, ...]
    line_count: int
    digest: str
    snippet: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "locations": [item.to_dict() for item in self.locations],
            "line_count": self.line_count,
            "digest": self.digest,
            "snippet": self.snippet,
        }


@dataclass
class StructureGraph:
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)
    dead_functions: list[FunctionNode] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    def merge(self, other: StructureGraph) -> None:
        self.nodes.update(other.nodes)
        self.edges.extend(other.edges)
        self.dead_functions.extend(other.dead_functions)
        self.limitations.extend(other.limitations)

    def layer_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for node in self.nodes.values():
            if node.layer:
                counts[node.layer] = counts.get(node.layer, 0) + 1
        return dict(sorted(counts.items()))
