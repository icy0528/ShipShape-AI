"""approvals, patches, verification and audit

Revision ID: 0005_approvals
Revises: 0004_ai_workflow
Create Date: 2026-10-18 04:30:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_approvals"
down_revision: str | None = "0004_ai_workflow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_scans_status", "scans", type_="check")
    op.create_check_constraint(
        "ck_scans_status",
        "scans",
        "status IN ('queued', 'running', 'waiting_for_approval', "
        "'blocked', 'completed', 'failed')",
    )

    op.create_table(
        "approval_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_version", sa.Integer(), nullable=False),
        sa.Column("action_index", sa.Integer(), nullable=False),
        sa.Column("action_hash", sa.String(length=64), nullable=False),
        sa.Column("action_title", sa.String(length=300), nullable=False),
        sa.Column(
            "action_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "requested_by",
            sa.String(length=100),
            server_default=sa.text("'system'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(length=20), nullable=True),
        sa.Column("decided_by", sa.String(length=100), nullable=True),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired')",
            name="ck_approval_requests_status",
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name=op.f("fk_approval_requests_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["remediation_plans.id"],
            name=op.f("fk_approval_requests_plan_id_remediation_plans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approval_requests")),
        sa.UniqueConstraint(
            "scan_id", "action_hash", name="uq_approvals_scan_action"
        ),
    )
    op.create_index(
        "ix_approval_requests_scan_status",
        "approval_requests",
        ["scan_id", "status"],
    )
    op.create_index(
        "ix_approval_requests_status_expires",
        "approval_requests",
        ["status", "expires_at"],
    )

    op.create_table(
        "patch_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_hash", sa.String(length=64), nullable=False),
        sa.Column("patch_summary", sa.Text(), nullable=False),
        sa.Column("patch_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "changed_files",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("execution_status", sa.String(length=20), nullable=False),
        sa.Column(
            "verification_status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "execution_status IN ('applied', 'failed')",
            name="ck_patch_records_execution_status",
        ),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'verified', 'failed', 'skipped')",
            name="ck_patch_records_verification_status",
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name=op.f("fk_patch_records_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["finding_id"],
            ["findings.id"],
            name=op.f("fk_patch_records_finding_id_findings"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patch_records")),
    )
    op.create_index(
        "ix_patch_records_scan", "patch_records", ["scan_id", "created_at"]
    )

    op.create_table(
        "verification_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("patch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("check_type", sa.String(length=30), nullable=False),
        sa.Column("command_name", sa.String(length=200), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "sanitized_output",
            sa.Text(),
            server_default=sa.text("''"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('passed', 'failed', 'skipped')",
            name="ck_verification_results_status",
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name=op.f("fk_verification_results_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["patch_id"],
            ["patch_records.id"],
            name=op.f("fk_verification_results_patch_id_patch_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verification_results")),
    )
    op.create_index(
        "ix_verification_results_scan",
        "verification_results",
        ["scan_id", "created_at"],
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_type", sa.String(length=20), nullable=False),
        sa.Column("actor_id", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("target_type", sa.String(length=50), nullable=False),
        sa.Column("target_id", sa.String(length=100), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name=op.f("fk_audit_events_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(
        "ix_audit_events_scan", "audit_events", ["scan_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_audit_events_scan", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_verification_results_scan", table_name="verification_results")
    op.drop_table("verification_results")
    op.drop_index("ix_patch_records_scan", table_name="patch_records")
    op.drop_table("patch_records")
    op.drop_index(
        "ix_approval_requests_status_expires", table_name="approval_requests"
    )
    op.drop_index(
        "ix_approval_requests_scan_status", table_name="approval_requests"
    )
    op.drop_table("approval_requests")

    op.execute(
        "UPDATE scans SET status='completed' "
        "WHERE status IN ('waiting_for_approval', 'blocked')"
    )
    op.drop_constraint("ck_scans_status", "scans", type_="check")
    op.create_check_constraint(
        "ck_scans_status",
        "scans",
        "status IN ('queued', 'running', 'completed', 'failed')",
    )
