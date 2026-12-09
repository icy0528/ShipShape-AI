"""Architecture blueprint persistence for reports

Revision ID: 0006_reports
Revises: 0005_approvals
Create Date: 2026-10-18 06:00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_reports"
down_revision: str | None = "0005_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "architecture_blueprints",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "blueprint",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "generator",
            sa.String(length=30),
            server_default=sa.text("'deterministic_rules'"),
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
            name=op.f("fk_architecture_blueprints_scan_id_scans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_architecture_blueprints")),
        sa.UniqueConstraint(
            "scan_id", "version", name="uq_architecture_blueprints_scan_version"
        ),
    )
    op.create_index(
        "ix_architecture_blueprints_scan",
        "architecture_blueprints",
        ["scan_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_architecture_blueprints_scan", table_name="architecture_blueprints"
    )
    op.drop_table("architecture_blueprints")
