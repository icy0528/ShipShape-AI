"""Provider-neutral LLM interface.

Nodes depend on this interface, never on a vendor SDK. When no provider is
configured the workflow records agents as skipped instead of fabricating text.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol


class LLMProviderError(RuntimeError):
    """Safe provider error (never includes prompts or API keys)."""


@dataclass(frozen=True)
class LLMResult:
    text: str
    provider: str
    model: str
    duration_ms: int


class LLMProvider(Protocol):
    name: str
    model: str
    available: bool
    unavailable_reason: str | None

    async def generate_json(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult: ...

    async def generate_text(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult: ...


def elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
