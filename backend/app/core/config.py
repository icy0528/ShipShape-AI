"""Application configuration.

All runtime configuration is loaded from environment variables (optionally
through a `.env` file). Values are validated at startup so that a
misconfigured process fails fast instead of failing on the first request.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

SUPPORTED_DATABASE_SCHEMES = ("postgresql+asyncpg://",)


class AppEnv(StrEnum):
    """Deployment environment."""

    development = "development"
    test = "test"
    production = "production"


class SandboxNetworkMode(StrEnum):
    """Allowed network modes for the (future) restricted executor."""

    none = "none"
    restricted = "restricted"


class Settings(BaseSettings):
    """Validated application settings.

    Secrets are stored as ``SecretStr`` so they never leak through ``repr()``
    or accidental serialization.
    """

    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Service identity ---
    app_name: str = "ShipShape AI"
    app_version: str = "0.7.0"
    app_env: AppEnv = AppEnv.development
    app_phase: str = "Phase 7"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    # ``None`` means: enabled outside production, disabled in production.
    docs_enabled: bool | None = None

    # --- Database ---
    database_url: str = (
        "postgresql+asyncpg://shipshape:shipshape@127.0.0.1:5432/shipshape"
    )
    db_echo: bool = False
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    db_pool_timeout_seconds: float = Field(default=10.0, gt=0, le=120)
    db_health_timeout_seconds: float = Field(default=2.0, gt=0, le=30)

    # --- HTTP ---
    # NoDecode keeps comma-separated env values working (JSON arrays also work).
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # --- Authentication (P0) ---
    auth_secret_key: SecretStr = SecretStr(
        "dev-only-insecure-secret-change-me-before-production"
    )
    auth_issuer: str = "shipshape-ai"
    auth_audience: str = "shipshape-ai-web"
    auth_access_token_minutes: int = Field(default=60, ge=5, le=1440)
    auth_cookie_name: str = "shipshape_access_token"

    # --- LLM provider (Phase 4) ---
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_timeout_seconds: int = Field(default=90, gt=0, le=300)
    llm_max_tokens: int = Field(default=2_000, ge=256, le=16_000)

    # --- Project import (Phase 2) ---
    # Absolute path, or relative to the repository root.
    project_storage_root: Path = REPO_ROOT / "var" / "projects"
    workspace_root: Path = REPO_ROOT / "var" / "workspaces"
    workspace_cleanup_enabled: bool = True
    workspace_retention_hours: int = Field(default=168, ge=1, le=24 * 365)
    upload_max_size: int = Field(default=50 * 1024 * 1024, gt=0)
    upload_max_extracted_size: int = Field(default=200 * 1024 * 1024, gt=0)
    upload_max_entries: int = Field(default=5_000, ge=1, le=100_000)
    upload_max_single_file_size: int = Field(default=50 * 1024 * 1024, gt=0)
    upload_max_compression_ratio: int = Field(default=200, ge=1, le=10_000)
    upload_max_path_depth: int = Field(default=32, ge=1, le=128)

    # --- Deterministic scanning (Phase 3) ---
    scan_timeout_seconds: int = Field(default=300, gt=0, le=3600)
    scan_analyzer_timeout_seconds: int = Field(default=120, gt=0, le=1800)
    scan_max_findings_per_analyzer: int = Field(default=500, ge=1, le=5_000)
    structure_max_files: int = Field(default=800, ge=50, le=5_000)
    structure_min_duplicate_lines: int = Field(default=8, ge=4, le=50)
    structure_max_duplicate_clusters: int = Field(default=20, ge=0, le=200)
    structure_max_dead_functions: int = Field(default=20, ge=0, le=200)

    # --- Dependency and supply-chain analysis (M8) ---
    dependency_osv_online: bool = False
    dependency_osv_url: str = "https://api.osv.dev/v1/querybatch"
    dependency_osv_timeout_seconds: int = Field(default=10, gt=0, le=60)
    dependency_cache_dir: Path = REPO_ROOT / "var" / "cache" / "osv"
    dependency_cache_ttl_hours: int = Field(default=24, ge=1, le=24 * 30)
    dependency_max_packages: int = Field(default=1_000, ge=1, le=10_000)
    dependency_deny_licenses: Annotated[list[str], NoDecode] = Field(
        default_factory=list
    )
    scan_worker_enabled: bool = True
    scan_worker_poll_seconds: float = Field(default=1.0, gt=0, le=30)

    # --- AI workflow (Phase 4) ---
    agent_max_findings: int = Field(default=10, ge=1, le=50)
    agent_max_context_chars: int = Field(default=20_000, ge=2_000, le=100_000)

    # --- Reporting (Phase 6) ---
    report_max_findings: int = Field(default=300, ge=20, le=2_000)

    # --- Approval and restricted execution (Phase 5) ---
    approval_expiry_minutes: int = Field(default=60, ge=1, le=1440)
    executor_timeout_seconds: int = Field(default=120, gt=0, le=900)
    executor_max_output_chars: int = Field(default=20_000, ge=1_000, le=200_000)
    executor_memory_limit_mb: int = Field(default=512, ge=64, le=4096)
    executor_cpu_seconds: int = Field(default=120, ge=1, le=900)

    # --- Future phases: limits reserved by the master prompt ---
    sandbox_memory_limit: str = "512m"
    sandbox_cpu_limit: float = Field(default=1.0, gt=0, le=16)
    sandbox_network_mode: SandboxNetworkMode = SandboxNetworkMode.none

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        if not value.startswith(SUPPORTED_DATABASE_SCHEMES):
            raise ValueError(
                "DATABASE_URL must use the async driver, e.g. "
                "postgresql+asyncpg://user:password@host:5432/database"
            )
        return value

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if level not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return level

    @field_validator("project_storage_root", "workspace_root", "dependency_cache_dir")
    @classmethod
    def _resolve_storage_root(cls, value: Path) -> Path:
        expanded = value.expanduser()
        if not expanded.is_absolute():
            expanded = REPO_ROOT / expanded
        return expanded

    @field_validator("cors_origins", "dependency_deny_licenses", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return value
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @field_validator(
        "llm_provider", "llm_model", "llm_api_key", "llm_base_url", mode="before"
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _check_llm_settings(self) -> Settings:
        if self.llm_provider and self.llm_provider.strip().lower() not in {
            "openai",
            "anthropic",
            "deepseek",
        }:
            raise ValueError(
                "LLM_PROVIDER must be one of: openai, anthropic, deepseek"
            )
        if self.is_production:
            if "*" in self.cors_origins:
                raise ValueError(
                    "CORS_ORIGINS must not contain '*' in production"
                )
            if "shipshape:shipshape@" in self.database_url:
                raise ValueError(
                    "Change the default database credentials before production"
                )
            secret = self.auth_secret_key.get_secret_value()
            if secret.startswith("dev-only") or len(secret) < 32:
                raise ValueError(
                    "AUTH_SECRET_KEY must be a strong non-default secret in production"
                )
        return self

    @property
    def llm_configured(self) -> bool:
        """True only for an implemented provider with model and API key."""

        implemented = {"openai", "deepseek", "anthropic"}
        if (
            not self.llm_provider
            or self.llm_provider.strip().lower() not in implemented
            or not self.llm_model
            or not self.llm_api_key
        ):
            return False
        return bool(self.llm_api_key.get_secret_value().strip())

    @property
    def database_driver(self) -> str:
        return self.database_url.split("://", 1)[0]

    @property
    def is_production(self) -> bool:
        return self.app_env is AppEnv.production

    @property
    def docs_visible(self) -> bool:
        if self.docs_enabled is None:
            return not self.is_production
        return self.docs_enabled


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings; call ``get_settings.cache_clear()`` in tests."""

    return Settings()
