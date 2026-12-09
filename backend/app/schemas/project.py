"""Project import and technology profile schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.scan import ScanSummary

Confidence = Literal["high", "medium", "low"]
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
