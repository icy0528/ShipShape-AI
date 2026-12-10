"""Scan, analyzer and finding API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, computed_field

from app.schemas.structure import StructureTriageData

ScanStatus = Literal[
    "queued",
    "running",
    "waiting_for_approval",
    "blocked",
    "completed",
    "failed",
]
AnalyzerStatus = Literal["completed", "partial", "skipped", "failed"]
AIStatus = Literal["disabled", "completed", "partial", "failed"]
AgentMode = Literal["ai", "deterministic", "skipped"]
EvidenceKind = Literal["deterministic", "inferred"]
Severity = Literal["critical", "high", "medium", "low", "info"]
FindingCategory = Literal[
    "security",
    "architecture",
    "reliability",
    "deployment",
    "dependency",
    "maintainability",
]
FindingStatus = Literal["open", "fixed", "accepted", "false_positive", "wont_fix"]
Confidence = Literal["high", "medium", "low"]


class AnalyzerRunSummary(BaseModel):
    tool_name: str
    status: AnalyzerStatus
    duration_ms: int | None = None
    finding_count: int = 0
    error_summary: str | None = None
    limitations: list[str] = Field(default_factory=list)


class AgentRunSummary(BaseModel):
    agent_name: str
    status: AnalyzerStatus
    mode: AgentMode
    provider: str | None = None
    model: str | None = None
    duration_ms: int | None = None
    summary: str | None = None
    error_summary: str | None = None
    finding_count: int = 0
    limitations: list[str] = Field(default_factory=list)


class ScanSummary(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    status: ScanStatus
    current_stage: str
    progress: int
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    total_findings: int = 0
    severity_counts: dict[str, int] = Field(default_factory=dict)
    ai_status: AIStatus = "disabled"


class PatchProposal(BaseModel):
    file_path: str = Field(min_length=1, max_length=500)
    original_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    replacement: str = Field(default="", max_length=2000)
    summary: str = Field(default="", max_length=500)


class ApprovalData(BaseModel):
    id: UUID
    scan_id: UUID
    plan_id: UUID
    plan_version: int
    action_index: int
    action_hash: str
    action_title: str
    action_snapshot: dict[str, object] = Field(default_factory=dict)
    requested_by: str
    status: Literal["pending", "approved", "rejected", "expired"]
    decision: str | None = None
    decided_by: str | None = None
    decision_at: datetime | None = None
    expires_at: datetime
    created_at: datetime


class PatchRecordData(BaseModel):
    id: UUID
    scan_id: UUID
    finding_id: UUID | None = None
    action_hash: str
    patch_summary: str
    patch_hash: str
    changed_files: list[str] = Field(default_factory=list)
    execution_status: Literal["applied", "failed"]
    verification_status: Literal["pending", "verified", "failed", "skipped"]
    created_at: datetime


class VerificationData(BaseModel):
    id: UUID
    scan_id: UUID
    patch_id: UUID
    check_type: str
    command_name: str
    exit_code: int | None = None
    status: Literal["passed", "failed", "skipped"]
    sanitized_output: str = ""
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=1000)


class ScanDetail(ScanSummary):
    error_summary: str | None = None
    ai_error: str | None = None
    structure_profile: dict[str, Any] | None = None
    structure_triage: StructureTriageData | None = None
    dependency_profile: dict[str, Any] | None = None
    analyzer_runs: list[AnalyzerRunSummary] = Field(default_factory=list)
    agent_runs: list[AgentRunSummary] = Field(default_factory=list)
    remediation_plan: RemediationPlanData | None = None
    approvals: list[ApprovalData] = Field(default_factory=list)
    patches: list[PatchRecordData] = Field(default_factory=list)
    verification: list[VerificationData] = Field(default_factory=list)


class ScanListData(BaseModel):
    items: list[ScanSummary] = Field(default_factory=list)
    total: int = 0
    limit: int = 20
    offset: int = 0


class FindingItem(BaseModel):
    id: UUID
    scan_id: UUID
    # The master prompt names this field ``finding_id``; keep both spellings.
    @computed_field  # type: ignore[prop-decorator]
    @property
    def finding_id(self) -> UUID:
        return self.id

    category: FindingCategory
    severity: Severity
    title: str
    description: str
    file_path: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    evidence: str | None = None
    confidence: Confidence
    impact: str
    recommended_action: str
    auto_fix_allowed: bool = False
    source_tool: str
    source_agent: str | None = None
    evidence_kind: EvidenceKind = "deterministic"
    rule_id: str
    status: FindingStatus
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class FindingsData(BaseModel):
    items: list[FindingItem] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0
    severity_counts: dict[str, int] = Field(default_factory=dict)
    category_counts: dict[str, int] = Field(default_factory=dict)


class ScannerTool(BaseModel):
    name: str
    status: Literal["available", "unavailable"]
    version: str | None = None
    detail: str
    supported_languages: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ScannerToolsData(BaseModel):
    tools: list[ScannerTool] = Field(default_factory=list)


class RemediationAction(BaseModel):
    finding_id: str | None = None
    title: str
    severity: Severity
    category: str | None = None
    source_tool: str | None = None
    rule_id: str | None = None
    target_files: list[str] = Field(default_factory=list)
    strategy: str
    side_effects: list[str] = Field(default_factory=list)
    required_permission: str
    test_plan: list[str] = Field(default_factory=list)
    rollback_plan: str
    auto_fix_allowed: bool = False
    approval_required: bool = False
    patch: PatchProposal | None = None


class RemediationPlanData(BaseModel):
    id: UUID
    scan_id: UUID
    version: int
    title: str
    summary: str
    actions: list[RemediationAction] = Field(default_factory=list)
    risk_level: str
    status: str
    generator: str
    created_at: datetime


class ScanEventData(BaseModel):
    id: int
    scan_id: UUID
    event_type: str
    timestamp: datetime
    stage: str
    status: str
    safe_summary: str
    payload: dict[str, object] = Field(default_factory=dict)
