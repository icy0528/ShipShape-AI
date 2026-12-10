"""SQLAlchemy models.

Import every model module here so ``Base.metadata`` (and therefore Alembic
autogenerate) sees the complete schema.
"""

from app.db.base import Base
from app.models.architecture import ProjectArchitectureRule
from app.models.chat import ChatMessage, ChatThread
from app.models.project import Project, ProjectStatus
from app.models.report import ArchitectureBlueprint
from app.models.scan import (
    AgentMode,
    AIStatus,
    ApprovalRequest,
    AuditEvent,
    EvidenceKind,
    Finding,
    FindingCategory,
    FindingSeverity,
    FindingStatus,
    PatchRecord,
    RemediationPlan,
    Scan,
    ScanAgentRun,
    ScanAnalyzerRun,
    ScanEvent,
    ScanStatus,
    VerificationResult,
)
from app.models.system import AppMetadata
from app.models.user import AuthSession, SecurityAuditEvent, User

__all__ = [
    "AIStatus",
    "ArchitectureBlueprint",
    "AgentMode",
    "AppMetadata",
    "ApprovalRequest",
    "AuthSession",
    "AuditEvent",
    "Base",
    "ChatMessage",
    "ChatThread",
    "EvidenceKind",
    "Finding",
    "FindingCategory",
    "FindingSeverity",
    "FindingStatus",
    "PatchRecord",
    "Project",
    "ProjectArchitectureRule",
    "ProjectStatus",
    "RemediationPlan",
    "Scan",
    "ScanAgentRun",
    "ScanAnalyzerRun",
    "ScanEvent",
    "ScanStatus",
    "SecurityAuditEvent",
    "User",
    "VerificationResult",
]
