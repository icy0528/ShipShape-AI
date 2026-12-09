"""Persisted scan events and SSE framing."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import redact_text
from app.models.scan import ScanEvent

TERMINAL_EVENTS = {"scan.completed", "scan.blocked", "scan.failed"}
EVENT_TYPES = {
    "scan.created",
    "scan.stage_started",
    "scan.stage_completed",
    "scan.finding_created",
    "scan.approval_required",
    "scan.patch_applied",
    "scan.verification_completed",
    "scan.completed",
    "scan.blocked",
    "scan.failed",
}


def _safe_summary(value: str | None) -> str:
    cleaned = redact_text(value or "", max_length=500).strip()
    return cleaned[:500]


class ScanEventService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def emit(
        self,
        scan_id: uuid.UUID,
        event_type: str,
        *,
        stage: str = "",
        status: str = "",
        summary: str = "",
        payload: dict[str, Any] | None = None,
    ) -> int:
        async with self._session_factory() as session:
            event = ScanEvent(
                scan_id=scan_id,
                event_type=event_type if event_type in EVENT_TYPES else "scan.stage_completed",
                stage=stage[:64],
                status=status[:20],
                safe_summary=_safe_summary(summary),
                payload=payload or {},
            )
            session.add(event)
            await session.commit()
            await session.refresh(event)
            return event.id

    async def list_after(
        self,
        scan_id: uuid.UUID,
        *,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[ScanEvent]:
        async with self._session_factory() as session:
            return list(
                (
                    await session.scalars(
                        select(ScanEvent)
                        .where(
                            ScanEvent.scan_id == scan_id,
                            ScanEvent.id > after_id,
                        )
                        .order_by(ScanEvent.id)
                        .limit(limit)
                    )
                ).all()
            )


def event_payload(event: ScanEvent) -> dict[str, Any]:
    timestamp = event.created_at
    timestamp_value = (
        timestamp.isoformat() if isinstance(timestamp, datetime) else str(timestamp)
    )
    return {
        "id": event.id,
        "scan_id": str(event.scan_id),
        "event_type": event.event_type,
        "timestamp": timestamp_value,
        "stage": event.stage,
        "status": event.status,
        "safe_summary": event.safe_summary,
        "payload": event.payload or {},
    }


def sse_frame(event: ScanEvent) -> str:
    data = json.dumps(event_payload(event), ensure_ascii=False)
    return f"id: {event.id}\nevent: {event.event_type}\ndata: {data}\n\n"
