"""Structural review read models."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

StructureStatus = Literal[
    "not_run",
    "queued",
    "running",
    "completed",
    "partial",
    "skipped",
    "failed",
]


class StructureRuleSummary(BaseModel):
    rule_id: str
    title: str
    category: str
    severity: str
    confidence: str


class StructureData(BaseModel):
    scan_id: UUID
    status: StructureStatus = "not_run"
    languages: list[str] = Field(default_factory=list)
    files_scanned: int = 0
    modules: int = 0
    dependencies: int = 0
    layers: dict[str, int] = Field(default_factory=dict)
    duplicate_clusters: int = 0
    dead_code_candidates: int = 0
    truncated: bool = False
    inferred: bool = True
    rules: list[StructureRuleSummary] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    raw_output: dict[str, Any] = Field(default_factory=dict)
