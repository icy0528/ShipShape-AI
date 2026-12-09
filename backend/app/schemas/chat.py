"""DTOs for project/scan-scoped assistant conversations."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    scan_id: UUID | None = None
    finding_id: UUID | None = None


class ChatMessageData(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    context: dict = Field(default_factory=dict)
    created_at: datetime


class ChatThreadData(BaseModel):
    id: UUID
    project_id: UUID
    scan_id: UUID | None
    messages: list[ChatMessageData] = Field(default_factory=list)


class ChatResponse(BaseModel):
    thread: ChatThreadData
