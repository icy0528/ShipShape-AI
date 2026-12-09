"""Operational metadata table.

Phase 1 intentionally ships only this minimal table: it proves the migration
chain end to end and gives later phases a place to record applied schema
markers without inventing business entities ahead of schedule.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import BigInteger, Identity, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class AppMetadata(Base, TimestampMixin):
    __tablename__ = "app_metadata"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    meta_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    value: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"AppMetadata(meta_key={self.meta_key!r})"
