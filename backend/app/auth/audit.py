"""Append-only security audit events.

Never pass passwords, raw tokens or source code into ``details``.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.models.user import SecurityAuditEvent


async def record_security_event(
    session: AsyncSession,
    *,
    action: str,
    target_type: str,
    target_id: str,
    result: str,
    actor_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
    commit: bool = True,
) -> None:
    safe_details = dict(details or {})
    # Defense in depth: callers must never place credentials here.
    for forbidden in ("password", "token", "authorization", "api_key"):
        safe_details.pop(forbidden, None)
    event = SecurityAuditEvent(
        actor_id=actor_id,
        action=action[:80],
        target_type=target_type[:50],
        target_id=target_id[:120],
        result=result[:20],
        request_id=request_id_ctx.get() or None,
        details=safe_details,
    )
    session.add(event)
    if commit:
        await session.commit()
