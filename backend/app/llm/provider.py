"""OpenAI-compatible and Anthropic providers over httpx."""

from __future__ import annotations

import time

import httpx

from app.core.config import Settings
from app.llm.base import LLMProvider, LLMProviderError, LLMResult, elapsed_ms

DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
}


class _BaseProvider:
    name: str
    model: str
    available = True
    unavailable_reason: str | None = None

    def __init__(self, settings: Settings, provider: str) -> None:
        self.name = provider
        self.model = settings.llm_model or ""
        self._api_key = (
            settings.llm_api_key.get_secret_value()
            if settings.llm_api_key is not None
            else ""
        )
        base = settings.llm_base_url or DEFAULT_BASE_URLS[provider]
        self._base_url = base.rstrip("/")
        self._timeout = settings.llm_timeout_seconds
        self._max_tokens = settings.llm_max_tokens


class OpenAICompatibleProvider(_BaseProvider):
    async def generate_json(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult:
        started = time.perf_counter()
        payload = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": self._max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"{self.name} request failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise LLMProviderError(
                f"{self.name} returned HTTP {response.status_code}"
            )
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                f"{self.name} returned an unexpected response shape"
            ) from exc
        if not isinstance(text, str) or not text.strip():
            raise LLMProviderError(f"{self.name} returned an empty response")
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            duration_ms=elapsed_ms(started),
        )


    async def generate_text(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult:
        started = time.perf_counter()
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "max_tokens": self._max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"{self.name} request failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise LLMProviderError(
                f"{self.name} returned HTTP {response.status_code}"
            )
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(
                f"{self.name} returned an unexpected response shape"
            ) from exc
        if not isinstance(text, str) or not text.strip():
            raise LLMProviderError(f"{self.name} returned an empty response")
        return LLMResult(
            text=text.strip(),
            provider=self.name,
            model=self.model,
            duration_ms=elapsed_ms(started),
        )


class AnthropicProvider(_BaseProvider):
    async def generate_json(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult:
        started = time.perf_counter()
        payload = {
            "model": self.model,
            "max_tokens": self._max_tokens,
            "temperature": 0,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"anthropic request failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise LLMProviderError(
                f"anthropic returned HTTP {response.status_code}"
            )
        try:
            data = response.json()
            blocks = data["content"]
            text = "".join(
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMProviderError(
                "anthropic returned an unexpected response shape"
            ) from exc
        if not text.strip():
            raise LLMProviderError("anthropic returned an empty response")
        return LLMResult(
            text=text,
            provider="anthropic",
            model=self.model,
            duration_ms=elapsed_ms(started),
        )


    async def generate_text(
        self, *, system_prompt: str, user_prompt: str
    ) -> LLMResult:
        started = time.perf_counter()
        payload = {
            "model": self.model,
            "max_tokens": self._max_tokens,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._base_url}/messages",
                    headers={
                        "x-api-key": self._api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise LLMProviderError(
                f"anthropic request failed: {type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise LLMProviderError(
                f"anthropic returned HTTP {response.status_code}"
            )
        try:
            data = response.json()
            blocks = data["content"]
            text = "".join(
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMProviderError(
                "anthropic returned an unexpected response shape"
            ) from exc
        if not text.strip():
            raise LLMProviderError("anthropic returned an empty response")
        return LLMResult(
            text=text.strip(),
            provider="anthropic",
            model=self.model,
            duration_ms=elapsed_ms(started),
        )


def build_llm_provider(settings: Settings) -> LLMProvider | None:
    """Return a real provider, or None when AI analysis must stay disabled."""

    if not settings.llm_configured:
        return None
    provider = (settings.llm_provider or "").lower()
    if provider in {"openai", "deepseek"}:
        return OpenAICompatibleProvider(settings, provider)
    if provider == "anthropic":
        return AnthropicProvider(settings, "anthropic")
    return None
