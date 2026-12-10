"""AI triage results for deterministic structural findings

Revision ID: 0011_structure_triage
Revises: 0010_architecture_rules
Create Date: 2026-12-10 18:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_structure_triage"
down_revision: str | None = "0010_architecture_rules"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scans",
        sa.Column(
            "structure_triage",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("scans", "structure_triage")
