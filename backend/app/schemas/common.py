"""Shared response schemas."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict[str, Any]] | None = None


class ResponseMeta(BaseModel):
    request_id: str | None = None
    reused: bool | None = None


class ApiResponse(BaseModel, Generic[T]):
    """Envelope used by all business endpoints."""

    success: bool = True
    data: T | None = None
    error: ErrorDetail | None = None
    meta: ResponseMeta = Field(default_factory=ResponseMeta)
