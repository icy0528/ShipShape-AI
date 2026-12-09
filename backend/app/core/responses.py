"""Unified response envelope for business endpoints.

Health probes intentionally use a probe-friendly flat schema instead of this
envelope; that exception is documented in `docs/ARCHITECTURE.md`.
"""

from __future__ import annotations

from typing import Any

from fastapi import Request


def get_request_id(request: Request | None) -> str | None:
    if request is None:
        return None
    request_id = getattr(request.state, "request_id", None)
    return request_id if isinstance(request_id, str) else None


def success_envelope(
    data: Any = None,
    *,
    request: Request | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a successful response body."""

    merged_meta: dict[str, Any] = {"request_id": get_request_id(request)}
    if meta:
        merged_meta.update(meta)
    return {"success": True, "data": data, "error": None, "meta": merged_meta}


def error_envelope(
    *,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
    request: Request | None = None,
) -> dict[str, Any]:
    """Build an error response body."""

    return {
        "success": False,
        "data": None,
        "error": {"code": code, "message": message, "details": details},
        "meta": {"request_id": get_request_id(request)},
    }
