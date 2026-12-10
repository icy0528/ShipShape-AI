"""Scan, analyzer run and finding persistence models (Phase 3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ScanStatus(StrEnum):
    queued = "queued"
    running = "running"
    waiting_for_approval = "waiting_for_approval"
    blocked = "blocked"
    completed = "completed"
    failed = "failed"


class AnalyzerRunStatus(StrEnum):
    completed = "completed"
    partial = "partial"
    skipped = "skipped"
    failed = "failed"


class AIStatus(StrEnum):
    disabled = "disabled"
    completed = "completed"
    partial = "partial"
    failed = "failed"


class AgentMode(StrEnum):
    ai = "ai"
    deterministic = "deterministic"
    skipped = "skipped"


class EvidenceKind(StrEnum):
    deterministic = "deterministic"
    inferred = "inferred"


class FindingSeverity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class FindingCategory(StrEnum):
    security = "security"
    architecture = "architecture"
    reliability = "reliability"
    deployment = "deployment"
    dependency = "dependency"
    maintainability = "maintainability"


class FindingStatus(StrEnum):
    open = "open"
    fixed = "fixed"
    accepted = "accepted"
    false_positive = "false_positive"
    wont_fix = "wont_fix"


SEVERITY_VALUES = tuple(item.value for item in FindingSeverity)
CATEGORY_VALUES = tuple(item.value for item in FindingCategory)
FINDING_STATUS_VALUES = tuple(item.value for item in FindingStatus)
SCAN_STATUS_VALUES = tuple(item.value for item in ScanStatus)
ANALYZER_STATUS_VALUES = tuple(item.value for item in AnalyzerRunStatus)
AI_STATUS_VALUES = tuple(item.value for item in AIStatus)


class Scan(Base, TimestampMixin):
    __tablename__ = "scans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'waiting_for_approval', "
            "'blocked', 'completed', 'failed')",
            name="ck_scans_status",
        ),
        CheckConstraint(
            "progress >= 0 AND progress <= 100", name="ck_scans_progress_range"
        ),
        CheckConstraint(
            "ai_status IN ('disabled', 'completed', 'partial', 'failed')",
            name="ck_scans_ai_status",
        ),
        Index("ix_scans_project_created", "project_id", "created_at"),
        Index("ix_scans_status_created", "status", "created_at"),
        Index("uq_scans_workflow_thread_id", "workflow_thread_id", unique=True),
        Index(
            "uq_scans_active_project",
            "project_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ScanStatus.queued.value
    )
    current_stage: Mapped[str] = mapped_column(
        String(64), nullable=False, default="queued"
    )
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    workflow_thread_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    project_profile: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    ai_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="disabled", server_default="disabled"
    )
    ai_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    structure_profile: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    structure_triage: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"Scan(id={self.id!s}, status={self.status!r})"


class ScanAnalyzerRun(Base):
    __tablename__ = "scan_analyzer_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('completed', 'partial', 'skipped', 'failed')",
            name="ck_scan_analyzer_runs_status",
        ),
        UniqueConstraint(
            "scan_id", "tool_name", name="uq_scan_analyzer_runs_scan_tool"
        ),
        Index("ix_scan_analyzer_runs_scan", "scan_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    tool_name: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    finding_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    limitations: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    raw_output: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('critical', 'high', 'medium', 'low', 'info')",
            name="ck_findings_severity",
        ),
        CheckConstraint(
            "category IN ('security', 'architecture', 'reliability', "
            "'deployment', 'dependency', 'maintainability')",
            name="ck_findings_category",
        ),
        CheckConstraint(
            "status IN ('open', 'fixed', 'accepted', 'false_positive', 'wont_fix')",
            name="ck_findings_status",
        ),
        CheckConstraint(
            "confidence IN ('high', 'medium', 'low')",
            name="ck_findings_confidence",
        ),
        CheckConstraint(
            "evidence_kind IN ('deterministic', 'inferred')",
            name="ck_findings_evidence_kind",
        ),
        UniqueConstraint("scan_id", "fingerprint", name="uq_findings_scan_fingerprint"),
        Index("ix_findings_scan_severity", "scan_id", "severity"),
        Index("ix_findings_scan_category", "scan_id", "category"),
        Index("ix_findings_scan_status", "scan_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    line_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    line_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    impact: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    auto_fix_allowed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    source_tool: Mapped[str] = mapped_column(String(50), nullable=False)
    source_agent: Mapped[str | None] = mapped_column(String(50), nullable=True)
    rule_id: Mapped[str] = mapped_column(String(80), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="deterministic", server_default="deterministic"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FindingStatus.open.value
    )
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"Finding(id={self.id!s}, rule={self.rule_id!r})"


class ScanAgentRun(Base):
    __tablename__ = "scan_agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('completed', 'partial', 'skipped', 'failed')",
            name="ck_scan_agent_runs_status",
        ),
        CheckConstraint(
            "mode IN ('ai', 'deterministic', 'skipped')",
            name="ck_scan_agent_runs_mode",
        ),
        UniqueConstraint("scan_id", "agent_name", name="uq_scan_agent_runs_scan_agent"),
        Index("ix_scan_agent_runs_scan", "scan_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_name: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_summary: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    finding_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    limitations: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RemediationPlan(Base):
    __tablename__ = "remediation_plans"
    __table_args__ = (
        UniqueConstraint("scan_id", "version", name="uq_remediation_plans_scan_version"),
        Index("ix_remediation_plans_scan", "scan_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    actions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="proposed", server_default="proposed"
    )
    generator: Mapped[str] = mapped_column(
        String(30), nullable=False, default="deterministic", server_default="deterministic"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScanEvent(Base):
    __tablename__ = "scan_events"
    __table_args__ = (Index("ix_scan_events_scan_id_id", "scan_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    stage: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    safe_summary: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired')",
            name="ck_approval_requests_status",
        ),
        UniqueConstraint("scan_id", "action_hash", name="uq_approvals_scan_action"),
        Index("ix_approval_requests_scan_status", "scan_id", "status"),
        Index("ix_approval_requests_status_expires", "status", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("remediation_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    action_index: Mapped[int] = mapped_column(Integer, nullable=False)
    action_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    action_title: Mapped[str] = mapped_column(String(300), nullable=False)
    action_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    requested_by: Mapped[str] = mapped_column(
        String(100), nullable=False, default="system"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PatchRecord(Base):
    __tablename__ = "patch_records"
    __table_args__ = (
        CheckConstraint(
            "execution_status IN ('applied', 'failed')",
            name="ck_patch_records_execution_status",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'failed', 'skipped')",
            name="ck_patch_records_verification_status",
        ),
        Index("ix_patch_records_scan", "scan_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("findings.id", ondelete="SET NULL"),
        nullable=True,
    )
    action_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    patch_summary: Mapped[str] = mapped_column(Text, nullable=False)
    patch_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    changed_files: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    execution_status: Mapped[str] = mapped_column(String(20), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class VerificationResult(Base):
    __tablename__ = "verification_results"
    __table_args__ = (
        CheckConstraint(
            "status IN ('passed', 'failed', 'skipped')",
            name="ck_verification_results_status",
        ),
        Index("ix_verification_results_scan", "scan_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    patch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("patch_records.id", ondelete="CASCADE"),
        nullable=False,
    )
    check_type: Mapped[str] = mapped_column(String(30), nullable=False)
    command_name: Mapped[str] = mapped_column(String(200), nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    sanitized_output: Mapped[str] = mapped_column(
        Text, nullable=False, default="", server_default=""
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_scan", "scan_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scans.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_type: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_id: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


def empty_severity_counts() -> dict[str, int]:
    return {severity: 0 for severity in SEVERITY_VALUES}


__all__: list[Any] = [
    "AIStatus",
    "AgentMode",
    "AnalyzerRunStatus",
    "ApprovalRequest",
    "AuditEvent",
    "EvidenceKind",
    "Finding",
    "FindingCategory",
    "FindingSeverity",
    "FindingStatus",
    "PatchRecord",
    "RemediationPlan",
    "Scan",
    "ScanAgentRun",
    "ScanAnalyzerRun",
    "ScanEvent",
    "ScanStatus",
    "VerificationResult",
    "empty_severity_counts",
]
