"""Health probe schemas.

Probe responses are flat (no ``data`` envelope) so that orchestrators and
load balancers can read a single top-level ``status`` field.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CheckStatus = Literal["ok", "degraded", "unavailable"]
OverallStatus = Literal["ready", "degraded", "unavailable"]


class DependencyCheck(BaseModel):
    name: str
    status: CheckStatus
    latency_ms: float | None
    summary: str
    error: str | None = None


class LiveHealth(BaseModel):
    status: Literal["alive"] = "alive"
    service: str
    version: str
    environment: str
    phase: str
    timestamp: datetime
    request_id: str


class ReadyHealth(BaseModel):
    status: OverallStatus
    service: str
    version: str
    environment: str
    phase: str
    timestamp: datetime
    duration_ms: float
    ai_analysis_enabled: bool
    schema_revision: str | None = None
    checks: list[DependencyCheck] = Field(default_factory=list)
