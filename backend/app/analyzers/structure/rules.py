"""Deterministic structural rule evaluation over the dependency graph."""

from __future__ import annotations

from dataclasses import dataclass

from app.analyzers.structure.catalog import FORBIDDEN_LAYER_EDGES
from app.analyzers.structure.models import Edge, Node


@dataclass(frozen=True)
class LayerViolation:
    rule_id: str
    source: Node
    target: Node
    edge: Edge
    source_layer: str
    target_layer: str


def layer_violations(
    graph_nodes: dict[str, Node],
    edges: list[Edge],
    *,
    layers: dict[str, str | None] | None = None,
    forbidden: dict[tuple[str, str], str] | None = None,
) -> list[LayerViolation]:
    violations: list[LayerViolation] = []
    seen: set[tuple[str, str, str]] = set()
    forbidden_map = forbidden if forbidden is not None else FORBIDDEN_LAYER_EDGES
    for edge in edges:
        source = graph_nodes.get(edge.source_key)
        target = graph_nodes.get(edge.target_key)
        if source is None or target is None:
            continue
        source_layer = (
            layers.get(edge.source_key) if layers is not None else source.layer
        )
        target_layer = (
            layers.get(edge.target_key) if layers is not None else target.layer
        )
        if not source_layer or not target_layer:
            continue
        rule_id = forbidden_map.get((source_layer, target_layer))
        if rule_id is None:
            continue
        marker = (rule_id, source.key, target.key)
        if marker in seen:
            continue
        seen.add(marker)
        violations.append(
            LayerViolation(
                rule_id=rule_id,
                source=source,
                target=target,
                edge=edge,
                source_layer=source_layer,
                target_layer=target_layer,
            )
        )
    violations.sort(
        key=lambda item: (
            item.rule_id,
            item.edge.path,
            item.edge.line or 0,
            item.target.key,
        )
    )
    return violations


def find_cycles(
    nodes: dict[str, Node], edges: list[Edge]
) -> list[tuple[list[str], list[str]]]:
    """Return (cycle_path, members) for every strongly connected component."""

    adjacency: dict[str, list[str]] = {key: [] for key in nodes}
    reverse: dict[str, list[str]] = {key: [] for key in nodes}
    for edge in edges:
        if edge.source_key not in adjacency or edge.target_key not in adjacency:
            continue
        if edge.target_key not in adjacency[edge.source_key]:
            adjacency[edge.source_key].append(edge.target_key)
        if edge.source_key not in reverse[edge.target_key]:
            reverse[edge.target_key].append(edge.source_key)
    for values in adjacency.values():
        values.sort()
    for values in reverse.values():
        values.sort()

    visited: set[str] = set()
    order: list[str] = []
    for start in sorted(nodes):
        if start in visited:
            continue
        visited.add(start)
        stack: list[tuple[str, int]] = [(start, 0)]
        while stack:
            node, position = stack[-1]
            neighbours = adjacency[node]
            if position < len(neighbours):
                stack[-1] = (node, position + 1)
                nxt = neighbours[position]
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append((nxt, 0))
            else:
                order.append(node)
                stack.pop()

    assigned: set[str] = set()
    components: list[list[str]] = []
    for start in reversed(order):
        if start in assigned:
            continue
        assigned.add(start)
        component: list[str] = []
        stack = [start]
        while stack:
            node = stack.pop()
            component.append(node)
            for previous in reverse[node]:
                if previous not in assigned:
                    assigned.add(previous)
                    stack.append(previous)
        if len(component) > 1:
            components.append(sorted(component))

    results: list[tuple[list[str], list[str]]] = []
    for component in sorted(components, key=lambda item: item[0]):
        results.append((_cycle_path(component, adjacency), component))
    return results


def _cycle_path(component: list[str], adjacency: dict[str, list[str]]) -> list[str]:
    members = set(component)
    start = component[0]
    stack: list[tuple[str, list[str]]] = [(start, [start])]
    seen: set[str] = set()
    while stack:
        node, path = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for neighbour in adjacency[node]:
            if neighbour not in members:
                continue
            if neighbour == start and len(path) > 1:
                return [*path, start]
            if neighbour not in path:
                stack.append((neighbour, [*path, neighbour]))
    return [*component, start]
