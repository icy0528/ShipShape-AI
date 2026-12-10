"""Project import and technology profile schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.scan import ScanSummary

Confidence = Literal["high", "medium", "low"]
ARCHITECTURE_LAYERS = ("controller", "service", "repository", "domain")
ArchitectureLayer = Literal["controller", "service", "repository", "domain"]
ArchitectureRuleStatus = Literal["draft", "confirmed"]

ARCHITECTURE_PRESETS: dict[str, dict[str, list[list[str]]]] = {
    "three_layer": {
        "allowed_edges": [
            ["controller", "service"],
            ["service", "repository"],
            ["controller", "domain"],
            ["service", "domain"],
        ],
        "forbidden_edges": [
            ["controller", "repository"],
            ["repository", "service"],
        ],
    },
}
TechnologyCategory = Literal[
    "language",
    "framework",
    "package_manager",
    "database",
    "cache",
    "deployment",
]


class StackEvidence(BaseModel):
    """A single deterministic observation backing a detection."""

    rule_id: str
    path: str
    detail: str


class DetectedTechnology(BaseModel):
    key: str
    name: str
    category: TechnologyCategory
    confidence: Confidence
    confidence_reason: str
    evidence: list[StackEvidence] = Field(default_factory=list)


class FileStats(BaseModel):
    total_files: int = 0
    total_directories: int = 0
    total_bytes: int = 0
    by_extension: dict[str, int] = Field(default_factory=dict)


class ProjectProfile(BaseModel):
    primary_language: str | None = None
    languages: list[DetectedTechnology] = Field(default_factory=list)
    frameworks: list[DetectedTechnology] = Field(default_factory=list)
    package_managers: list[DetectedTechnology] = Field(default_factory=list)
    databases: list[DetectedTechnology] = Field(default_factory=list)
    caches: list[DetectedTechnology] = Field(default_factory=list)
    deployment: list[DetectedTechnology] = Field(default_factory=list)
    deep_analysis_supported: bool = False
    supported_analyzers: list[str] = Field(default_factory=list)
    capability_limitations: list[str] = Field(default_factory=list)
    file_stats: FileStats = Field(default_factory=FileStats)


class ProjectSummary(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    status: str
    primary_language: str | None = None
    top_technologies: list[str] = Field(default_factory=list)
    file_count: int = 0
    total_bytes: int = 0
    created_at: datetime
    updated_at: datetime
    latest_scan: ScanSummary | None = None


class ProjectDetail(ProjectSummary):
    source_type: str
    profile: ProjectProfile


class ProjectListData(BaseModel):
    items: list[ProjectSummary] = Field(default_factory=list)
    total: int = 0
    limit: int = 20
    offset: int = 0


def _normalize_prefix(value: str) -> str:
    return value.strip().replace("\\", "/").strip("/.").lower()


def _normalize_edges(
    value: list[tuple[str, str]] | list[list[str]],
) -> tuple[list[tuple[str, str]], list[str]]:
    errors: list[str] = []
    result: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    if len(value) > 20:
        errors.append("依赖规则最多 20 条。")
    for item in value:
        if len(item) != 2:
            errors.append("依赖规则必须是 [来源层, 目标层]。")
            continue
        source, target = str(item[0]).strip().lower(), str(item[1]).strip().lower()
        if source not in ARCHITECTURE_LAYERS or target not in ARCHITECTURE_LAYERS:
            errors.append(f"未知的层：{source} -> {target}。")
            continue
        edge = (source, target)
        if edge in seen:
            continue
        seen.add(edge)
        result.append(edge)
    return result, errors


class ArchitectureRuleUpdate(BaseModel):
    architecture_type: Literal["three_layer", "custom"] = "three_layer"
    layers: dict[str, list[str]] = Field(default_factory=dict)
    allowed_edges: list[tuple[str, str]] = Field(default_factory=list)
    forbidden_edges: list[tuple[str, str]] = Field(default_factory=list)

    @field_validator("layers")
    @classmethod
    def validate_layers(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        unknown = set(value) - set(ARCHITECTURE_LAYERS)
        if unknown:
            raise ValueError(f"未知的层：{', '.join(sorted(unknown))}")
        cleaned: dict[str, list[str]] = {}
        for layer, prefixes in value.items():
            items: list[str] = []
            seen: set[str] = set()
            for raw in prefixes:
                if not isinstance(raw, str):
                    raise ValueError("层前缀必须是字符串。")
                prefix = _normalize_prefix(raw)
                if not prefix:
                    continue
                if len(prefix) > 200:
                    raise ValueError("层前缀长度不能超过 200。")
                if prefix in seen:
                    continue
                seen.add(prefix)
                items.append(prefix)
            if len(items) > 10:
                raise ValueError("每层最多 10 个前缀。")
            if items:
                cleaned[layer] = items
        return cleaned

    @field_validator("allowed_edges")
    @classmethod
    def validate_allowed(
        cls, value: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        result, errors = _normalize_edges(value)
        if errors:
            raise ValueError(" ".join(errors))
        return result

    @field_validator("forbidden_edges")
    @classmethod
    def validate_forbidden(
        cls, value: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        result, errors = _normalize_edges(value)
        if errors:
            raise ValueError(" ".join(errors))
        return result

    @model_validator(mode="after")
    def validate_edge_overlap(self) -> ArchitectureRuleUpdate:
        overlap = set(self.allowed_edges) & set(self.forbidden_edges)
        if overlap:
            pairs = ", ".join(f"{source}->{target}" for source, target in overlap)
            raise ValueError(f"允许与禁止依赖不能重叠：{pairs}")
        return self


class ArchitectureRuleData(BaseModel):
    project_id: UUID
    exists: bool = False
    architecture_type: Literal["three_layer", "custom"] = "three_layer"
    layers: dict[str, list[str]] = Field(default_factory=dict)
    allowed_edges: list[tuple[str, str]] = Field(default_factory=list)
    forbidden_edges: list[tuple[str, str]] = Field(default_factory=list)
    status: ArchitectureRuleStatus = "draft"
    version: int = 0
    confirmed_at: datetime | None = None
    updated_at: datetime | None = None
    inferred_layers: list[str] = Field(default_factory=list)
