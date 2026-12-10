"""Deterministic structural analyzer: layers, cycles, duplicates, dead code."""

from __future__ import annotations

import time
from typing import Any

from app.analyzers.base import (
    Analyzer,
    AnalyzerContext,
    AnalyzerResult,
    ArchitectureConfig,
    FindingDraft,
    build_fingerprint,
)
from app.analyzers.stack_index import build_project_index
from app.analyzers.structure.catalog import (
    FORBIDDEN_LAYER_EDGES,
    RULES,
    rule_summaries,
)
from app.analyzers.structure.duplicates import detect_duplicates
from app.analyzers.structure.java_graph import build_java_graph
from app.analyzers.structure.models import (
    DuplicateCluster,
    FunctionNode,
    Location,
    Node,
    StructureGraph,
)
from app.analyzers.structure.python_graph import build_python_graph
from app.analyzers.structure.rules import (
    LayerViolation,
    find_cycles,
    layer_violations,
)
from app.schemas.project import ProjectProfile

MAX_FINDINGS_CEILING = 200
RAW_MODULE_LIMIT = 200
RAW_EDGE_LIMIT = 300
RAW_DUPLICATE_LIMIT = 50
RAW_DEAD_LIMIT = 50


class StructureAnalyzer(Analyzer):
    name = "structure"
    supported_languages = ("python", "java")
    supported_frameworks = ()
    base_limitations = (
        "结构检查只读取源码文本，不执行、不导入、不安装依赖。",
        "分层推断来自包名、注解和类名后缀；未确认的规则只作为建议。",
    )

    def can_run(self, profile: ProjectProfile) -> bool:
        return any(
            language.key in self.supported_languages for language in profile.languages
        )

    def normalize_results(
        self, raw_results: Any, context: AnalyzerContext
    ) -> list[FindingDraft]:
        _ = context
        if isinstance(raw_results, AnalyzerResult):
            return list(raw_results.findings)
        if isinstance(raw_results, list):
            return [
                item for item in raw_results if isinstance(item, FindingDraft)
            ]
        return []

    def analyze(self, context: AnalyzerContext) -> AnalyzerResult:
        started = time.perf_counter()
        try:
            return self._analyze(context, started)
        except Exception as exc:  # noqa: BLE001 - analyzer contract must not raise
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=int((time.perf_counter() - started) * 1000),
                error_summary=f"{type(exc).__name__}: {str(exc)[:300]}",
                limitations=list(self.base_limitations),
            )

    def _analyze(
        self, context: AnalyzerContext, started: float
    ) -> AnalyzerResult:
        if not context.project_path.is_dir():
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                error_summary="项目目录不存在或不可访问。",
                limitations=list(self.base_limitations),
            )
        index = build_project_index(
            context.project_path, max_files=context.structure_max_files
        )
        files = list(index.files)
        python_files = [path for path in files if path.endswith(".py")]
        java_files = [path for path in files if path.endswith(".java")]
        if not python_files and not java_files:
            return AnalyzerResult(
                tool_name=self.name,
                status="skipped",
                duration_ms=int((time.perf_counter() - started) * 1000),
                error_summary="没有发现 Python 或 Java 源文件，结构检查未执行。",
                limitations=list(self.base_limitations),
            )

        graph = StructureGraph()
        limitations: list[str] = []
        python_graph = None
        java_package_graph = None
        if python_files:
            python_graph = build_python_graph(context.project_path, python_files)
            graph.merge(python_graph)
            limitations.extend(python_graph.limitations)
        if java_files:
            java_graph, java_package_graph, java_limits = build_java_graph(
                context.project_path, java_files
            )
            graph.merge(java_graph)
            limitations.extend(java_limits)
            limitations.extend(java_graph.limitations)
        limitations.append(
            "Java 结构检查基于轻量解析，未做类型解析、继承推导和 Lombok 展开。"
        )

        clusters, duplicate_limits = detect_duplicates(
            context.project_path,
            python_files + java_files,
            min_lines=context.structure_min_duplicate_lines,
            max_clusters=context.structure_max_duplicate_clusters,
        )
        limitations.extend(duplicate_limits)

        effective_layers = _effective_layers(
            graph.nodes, context.architecture
        )
        violations = layer_violations(
            graph.nodes,
            graph.edges,
            layers=effective_layers,
            forbidden=_forbidden_map(context.architecture),
        )
        if (
            context.architecture.source != "builtin-default"
            and context.architecture.layers
        ):
            unmatched = sum(
                1 for layer in effective_layers.values() if layer is None
            )
            if unmatched:
                limitations.append(
                    f"架构约定未匹配 {unmatched} 个模块，这些模块不参与越层判定。"
                )
        module_cycles = (
            find_cycles(python_graph.nodes, python_graph.edges)
            if python_graph is not None
            else []
        )
        package_cycles = (
            find_cycles(java_package_graph.nodes, java_package_graph.edges)
            if java_package_graph is not None
            else []
        )
        dead = graph.dead_functions[: context.structure_max_dead_functions]

        drafts: list[FindingDraft] = []
        drafts.extend(
            self._layer_draft(item, context.architecture) for item in violations
        )
        drafts.extend(
            self._cycle_draft(
                "arch.cycle.module", path, python_graph.nodes if python_graph else {}
            )
            for path, _members in module_cycles
        )
        drafts.extend(
            self._cycle_draft(
                "arch.cycle.package",
                path,
                java_package_graph.nodes if java_package_graph else {},
            )
            for path, _members in package_cycles
        )
        drafts.extend(self._duplicate_draft(item) for item in clusters)
        drafts.extend(self._dead_draft(item) for item in dead)

        truncated_findings = len(drafts) > min(
            context.max_findings, MAX_FINDINGS_CEILING
        )
        if truncated_findings:
            limit = min(context.max_findings, MAX_FINDINGS_CEILING)
            limitations.append(
                f"结构发现超过 {limit} 条上限，仅保留优先级较高的结果。"
            )
            drafts = drafts[:limit]

        degraded = (
            index.truncated
            or truncated_findings
            or any(
                "无法读取" in item
                or "无法读取或解析" in item
                or "行数预算" in item
                for item in limitations
            )
        )
        if not graph.nodes and not clusters:
            degraded = True
            limitations.append("未能解析出任何结构信息，结构检查结果不完整。")

        limitations = _unique([*self.base_limitations, *limitations])
        status = "partial" if degraded else "completed"
        duration_ms = int((time.perf_counter() - started) * 1000)
        profile = {
            "status": status,
            "languages": _languages(python_files, java_files),
            "files_scanned": len(python_files) + len(java_files),
            "modules": len(graph.nodes),
            "dependencies": len(graph.edges),
            "layers": graph.layer_counts(),
            "duplicate_clusters": len(clusters),
            "dead_code_candidates": len(dead),
            "truncated": bool(index.truncated or truncated_findings),
            "inferred": True,
            "config_source": context.architecture.source,
            "config_version": context.architecture.version,
            "config_confirmed": context.architecture.confirmed,
            "rules": rule_summaries(),
            "limitations": limitations,
            "generated_by": self.name,
        }
        return AnalyzerResult(
            tool_name=self.name,
            status=status,
            findings=drafts,
            duration_ms=duration_ms,
            limitations=limitations,
            artifacts={
                "profile": profile,
                "raw_output": _raw_output(context, graph, clusters, dead, limitations),
            },
        )

    def _layer_draft(
        self, violation: LayerViolation, config: ArchitectureConfig
    ) -> FindingDraft:
        rule = RULES[violation.rule_id]
        source = violation.source
        target = violation.target
        source_layer = violation.source_layer
        target_layer = violation.target_layer
        line = violation.edge.line
        location = f"{violation.edge.path}:{line or '?'}"
        return FindingDraft(
            category=rule.category,
            severity=rule.severity,
            title=rule.title,
            description=(
                f"{rule.description} 证据：{location} 中 {source.name}"
                f"（{source_layer}）依赖 {target.name}（{target_layer}）。"
            ),
            file_path=violation.edge.path,
            line_start=line,
            line_end=line,
            evidence=f"{source.name} -> {target.name} ({violation.edge.kind})",
            confidence=rule.confidence,
            impact=rule.impact,
            recommended_action=rule.recommended_action,
            source_tool=self.name,
            rule_id=rule.rule_id,
            fingerprint=build_fingerprint(
                self.name,
                rule.rule_id,
                violation.edge.path,
                line,
                target.key,
            ),
            details={
                "rule_id": rule.rule_id,
                "source": source.to_dict(),
                "target": target.to_dict(),
                "source_layer": source_layer,
                "target_layer": target_layer,
                "forbidden_pair": [source_layer, target_layer],
                "dependency_chain": [source.name, target.name],
                "anchor": violation.edge.kind,
                "config": config.source,
                "config_version": config.version,
                "confirmed": config.confirmed,
                "confidence_reason": rule.limitation,
            },
        )

    def _cycle_draft(
        self, rule_id: str, cycle_path: list[str], nodes: dict[str, Node]
    ) -> FindingDraft:
        rule = RULES[rule_id]
        members = [nodes[key] for key in cycle_path if key in nodes]
        if not members:
            members = list(nodes.values())[:1]
        primary = members[0]
        locations = [
            Location(path=node.path, line_start=node.line).to_dict()
            for node in members
        ]
        return FindingDraft(
            category=rule.category,
            severity=rule.severity,
            title=rule.title,
            description=(
                f"{rule.description} 依赖路径：{' → '.join(cycle_path)}。"
            ),
            file_path=primary.path,
            line_start=primary.line,
            line_end=primary.line,
            evidence=" → ".join(cycle_path),
            confidence=rule.confidence,
            impact=rule.impact,
            recommended_action=rule.recommended_action,
            source_tool=self.name,
            rule_id=rule.rule_id,
            fingerprint=build_fingerprint(
                self.name, rule.rule_id, "|".join(sorted(cycle_path))
            ),
            details={
                "rule_id": rule.rule_id,
                "cycle_path": cycle_path,
                "locations": locations,
                "config": "builtin-default",
                "confirmed": False,
                "confidence_reason": rule.limitation,
            },
        )

    def _duplicate_draft(self, cluster: DuplicateCluster) -> FindingDraft:
        rule = RULES["dup.block"]
        first = cluster.locations[0]
        locations = [item.to_dict() for item in cluster.locations]
        joined = "、".join(
            f"{item.path}:{item.line_start}" for item in cluster.locations
        )
        return FindingDraft(
            category=rule.category,
            severity=rule.severity,
            title=rule.title,
            description=(
                f"检测到 {len(cluster.locations)} 处连续 {cluster.line_count} 行"
                f"代码在归一化后完全一致：{joined}。"
            ),
            file_path=first.path,
            line_start=first.line_start,
            line_end=first.line_end,
            evidence=cluster.snippet or None,
            confidence=rule.confidence,
            impact=rule.impact,
            recommended_action=rule.recommended_action,
            source_tool=self.name,
            rule_id=rule.rule_id,
            fingerprint=build_fingerprint(
                self.name,
                rule.rule_id,
                first.path,
                first.line_start,
                cluster.digest,
            ),
            details={
                "rule_id": rule.rule_id,
                "locations": locations,
                "line_count": cluster.line_count,
                "digest": cluster.digest,
                "normalized": True,
                "config": "builtin-default",
                "confirmed": False,
                "confidence_reason": rule.limitation,
            },
        )

    def _dead_draft(self, function: FunctionNode) -> FindingDraft:
        rule = RULES["dead.function.suspected"]
        qualified = (
            f"{function.class_name}.{function.name}"
            if function.class_name
            else function.name
        )
        return FindingDraft(
            category=rule.category,
            severity=rule.severity,
            title=rule.title,
            description=(
                f"函数 {qualified} 在静态引用中未发现调用方，"
                f"位置 {function.path}:{function.line}。"
            ),
            file_path=function.path,
            line_start=function.line,
            line_end=function.line,
            evidence=qualified,
            confidence=rule.confidence,
            impact=rule.impact,
            recommended_action=rule.recommended_action,
            source_tool=self.name,
            rule_id=rule.rule_id,
            fingerprint=build_fingerprint(
                self.name,
                rule.rule_id,
                function.path,
                function.line,
                qualified,
            ),
            details={
                "rule_id": rule.rule_id,
                "function": function.name,
                "class_name": function.class_name,
                "locations": [
                    Location(function.path, function.line).to_dict()
                ],
                "reason": "no static references found",
                "config": "builtin-default",
                "confirmed": False,
                "confidence_reason": rule.limitation,
            },
        )


def _effective_layers(
    nodes: dict[str, Node], config: ArchitectureConfig
) -> dict[str, str | None]:
    if config.source == "builtin-default" or not config.layers:
        return {key: node.layer for key, node in nodes.items()}
    return {
        key: _match_configured_layer(node, config.layers)
        for key, node in nodes.items()
    }


def _match_configured_layer(
    node: Node, layers: dict[str, tuple[str, ...]]
) -> str | None:
    key = node.key.lower()
    path = node.path.lower()
    for layer in ("controller", "service", "repository", "domain"):
        for prefix in layers.get(layer, ()):
            normalized = str(prefix).strip().strip("./\\").lower()
            if not normalized:
                continue
            if "/" in normalized or "." in normalized:
                if (
                    key == normalized
                    or key.startswith(f"{normalized}.")
                    or path == normalized
                    or path.startswith(f"{normalized}/")
                ):
                    return layer
            elif normalized in key.split(".") or normalized in path.split("/"):
                return layer
    return None


def _forbidden_map(config: ArchitectureConfig) -> dict[tuple[str, str], str]:
    if config.source == "builtin-default":
        return dict(FORBIDDEN_LAYER_EDGES)
    return {
        (source, target): "arch.layer.forbidden_dependency"
        for source, target in config.forbidden_edges
    }


def _languages(python_files: list[str], java_files: list[str]) -> list[str]:
    languages: list[str] = []
    if python_files:
        languages.append("python")
    if java_files:
        languages.append("java")
    return languages


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _raw_output(
    context: AnalyzerContext,
    graph: StructureGraph,
    clusters: list[DuplicateCluster],
    dead: list[FunctionNode],
    limitations: list[str],
) -> dict[str, Any]:
    modules = sorted(graph.nodes.values(), key=lambda item: (item.path, item.key))
    edges = sorted(
        graph.edges,
        key=lambda item: (item.path, item.line or 0, item.source_key, item.target_key),
    )
    return {
        "limits": {
            "max_files": context.structure_max_files,
            "min_duplicate_lines": context.structure_min_duplicate_lines,
            "max_duplicate_clusters": context.structure_max_duplicate_clusters,
            "max_dead_functions": context.structure_max_dead_functions,
        },
        "modules": [item.to_dict() for item in modules[:RAW_MODULE_LIMIT]],
        "dependencies": [item.to_dict() for item in edges[:RAW_EDGE_LIMIT]],
        "duplicates": [item.to_dict() for item in clusters[:RAW_DUPLICATE_LIMIT]],
        "dead_functions": [item.to_dict() for item in dead[:RAW_DEAD_LIMIT]],
        "limitations": limitations,
    }
