"""AI workflow: agent runs, remediation plans and SSE events

Revision ID: 0004_ai_workflow
Revises: 0003_scans
Create Date: 2026-10-18 03:00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_ai_workflow"
down_revision: str | None = "0003_scans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scans", sa.Column("workflow_thread_id", sa.String(length=64), nullable=True)
    )
    op.create_index(
        "uq_scans_workflow_thread_id",
        "scans",
        ["workflow_thread_id"],
        unique=True,
    )
    op.add_column(
        "scans",
        sa.Column(
            "project_profile",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "scans",
        sa.Column(
            "ai_status",
            sa.String(length=20),
            server_default=sa.text("'disabled'"),
            nullable=False,
        ),
    )
    op.add_column(
        "scans", sa.Column("ai_error", sa.String(length=1000), nullable=True)
    )
    op.create_check_constraint(
        "ck_scans_ai_status",
        "scans",
        "ai_status IN ('disabled', 'completed', 'partial', 'failed')",
    )

    op.add_column(
        "findings",
        sa.Column(
            "evidence_kind",
            sa.String(length=20),
            server_default=sa.text("'deterministic'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_findings_evidence_kind",
        "findings",
        "evidence_kind IN ('deterministic', 'inferred')",
    )

    op.create_table(
        "scan_agent_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("agent_name", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("error_summary", sa.String(length=1000), nullable=True),
        sa.Column("finding_count", sa.Integer(), nullable=False),
        sa.Column(
            "output",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "limitations",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'partial', 'skipped', 'failed')",
            name="ck_scan_agent_runs_status",
        ),
        sa.CheckConstraint(
            "mode IN ('ai', 'deterministic', 'skipped')",
            name="ck_scan_agent_runs_mode",
        ),
        sa.ForeignKeyConstraint(
            ["scan_id"],
            ["scans.id"],
            name=op.f("fk_scan_agent_runs_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_agent_runs")),
        sa.UniqueConstraint(
            "scan_id", "agent_name", name="uq_scan_agent_runs_scan_agent"
        ),
    )
    op.create_index("ix_scan_agent_runs_scan", "scan_agent_runs", ["scan_id"])

    op.create_table(
        "remediation_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "actions",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'proposed'"),
            nullable=False,
        ),
        sa.Column(
            "generator",
            sa.String(length=30),
            server_default=sa.text("'deterministic'"),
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
            name=op.f("fk_remediation_plans_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_remediation_plans")),
        sa.UniqueConstraint(
            "scan_id", "version", name="uq_remediation_plans_scan_version"
        ),
    )
    op.create_index(
        "ix_remediation_plans_scan", "remediation_plans", ["scan_id", "created_at"]
    )

    op.create_table(
        "scan_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("safe_summary", sa.String(length=500), nullable=False),
        sa.Column(
            "payload",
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
            name=op.f("fk_scan_events_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_events")),
    )
    op.create_index("ix_scan_events_scan_id_id", "scan_events", ["scan_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_scan_events_scan_id_id", table_name="scan_events")
    op.drop_table("scan_events")
    op.drop_index("ix_remediation_plans_scan", table_name="remediation_plans")
    op.drop_table("remediation_plans")
    op.drop_index("ix_scan_agent_runs_scan", table_name="scan_agent_runs")
    op.drop_table("scan_agent_runs")
    op.drop_constraint("ck_findings_evidence_kind", "findings", type_="check")
    op.drop_column("findings", "evidence_kind")
    op.drop_constraint("ck_scans_ai_status", "scans", type_="check")
    op.drop_column("scans", "ai_error")
    op.drop_column("scans", "ai_status")
    op.drop_column("scans", "project_profile")
    op.drop_index("uq_scans_workflow_thread_id", table_name="scans")
    op.drop_column("scans", "workflow_thread_id")
