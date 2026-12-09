"""System information and capability schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

CapabilityStatus = Literal["available", "planned", "restricted"]
PhaseStatus = Literal["completed", "in_progress", "planned"]


class Capability(BaseModel):
    key: str
    label: str
    status: CapabilityStatus
    phase: str
    description: str


class RoadmapPhase(BaseModel):
    phase: str
    title: str
    status: PhaseStatus


class SystemInfo(BaseModel):
    service: str
    version: str
    environment: str
    phase: str
    api_prefix: str
    database_driver: str
    ai_analysis_enabled: bool
    llm_provider: str | None = None
    llm_model: str | None = None
    capabilities: list[Capability]
    limitations: list[str]
    roadmap: list[RoadmapPhase]
