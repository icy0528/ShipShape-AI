"""Phase 6 report and architecture blueprint schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.scan import (
    AgentRunSummary,
    AIStatus,
    AnalyzerRunSummary,
    ApprovalData,
    FindingItem,
    PatchRecordData,
    RemediationPlanData,
    ScanStatus,
    Severity,
    VerificationData,
)

BlueprintStatus = Literal["recommended", "conditional", "not_needed"]
BlueprintPriority = Literal["high", "medium", "low"]
MiddlewareCategory = Literal[
    "cache",
    "queue",
    "rate_limit",
    "observability",
    "resilience",
    "security",
    "deployment",
    "database",
]


class BlueprintMiddleware(BaseModel):
    key: str
    name: str
    category: MiddlewareCategory
    status: BlueprintStatus
    rationale: str
    conditions: list[str] = Field(default_factory=list)
    alternatives: list[str] = Field(default_factory=list)
    cost: str
    priority: BlueprintPriority
    evidence: list[str] = Field(default_factory=list)


class BlueprintLayer(BaseModel):
    name: str
    responsibility: str
    current_state: str
    target_state: str
    actions: list[str] = Field(default_factory=list)


class BlueprintStep(BaseModel):
    order: int
    title: str
    description: str
    depends_on: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)


class BlueprintContent(BaseModel):
    current_state: list[str] = Field(default_factory=list)
    target_state: list[str] = Field(default_factory=list)
    principles: list[str] = Field(default_factory=list)
    layers: list[BlueprintLayer] = Field(default_factory=list)
    middleware: list[BlueprintMiddleware] = Field(default_factory=list)
    steps: list[BlueprintStep] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ArchitectureBlueprintData(BlueprintContent):
    id: UUID
    scan_id: UUID
    version: int
    title: str
    summary: str
    generator: str
    created_at: datetime


class ReportProject(BaseModel):
    id: UUID
    name: str
    primary_language: str | None = None
    top_technologies: list[str] = Field(default_factory=list)
    file_count: int = 0
    total_bytes: int = 0


class ReportScan(BaseModel):
    id: UUID
    status: ScanStatus
    current_stage: str
    progress: int
    ai_status: AIStatus
    ai_error: str | None = None
    error_summary: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    total_findings: int = 0
    severity_counts: dict[str, int] = Field(default_factory=dict)


class ReportScope(BaseModel):
    tools: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    analysis_modes: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class DiffFinding(BaseModel):
    rule_id: str
    title: str
    severity: Severity
    category: str
    file_path: str | None = None
    line_start: int | None = None
    source_tool: str
    status: str


class RiskDiff(BaseModel):
    previous_scan_id: UUID | None = None
    previous_scan_created_at: datetime | None = None
    new_findings: list[DiffFinding] = Field(default_factory=list)
    fixed_findings: list[DiffFinding] = Field(default_factory=list)
    no_longer_detected: list[DiffFinding] = Field(default_factory=list)
    still_open: list[DiffFinding] = Field(default_factory=list)
    severity_delta: dict[str, int] = Field(default_factory=dict)
    note: str


class RemainingRisk(BaseModel):
    severity: Severity
    title: str
    reason: str
    location: str | None = None


class UnverifiedItem(BaseModel):
    area: str
    detail: str
    impact: str


class ReportData(BaseModel):
    generated_at: datetime
    project: ReportProject
    scan: ReportScan
    scope: ReportScope
    analyzer_runs: list[AnalyzerRunSummary] = Field(default_factory=list)
    agent_runs: list[AgentRunSummary] = Field(default_factory=list)
    findings: list[FindingItem] = Field(default_factory=list)
    severity_counts: dict[str, int] = Field(default_factory=dict)
    category_counts: dict[str, int] = Field(default_factory=dict)
    approvals: list[ApprovalData] = Field(default_factory=list)
    patches: list[PatchRecordData] = Field(default_factory=list)
    verification: list[VerificationData] = Field(default_factory=list)
    remediation_plan: RemediationPlanData | None = None
    blueprint: ArchitectureBlueprintData | None = None
    diff: RiskDiff | None = None
    remaining_risks: list[RemainingRisk] = Field(default_factory=list)
    unverified: list[UnverifiedItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    conclusion: str
