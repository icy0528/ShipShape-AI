"""Configuration validation tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import AppEnv, SandboxNetworkMode, Settings

BASE_ARGS = {
    "_env_file": None,
    "database_url": "postgresql+asyncpg://user:pass@localhost:5432/shipshape",
}


def make_settings(**overrides) -> Settings:
    return Settings(**{**BASE_ARGS, **overrides})


def test_defaults_are_safe_and_explicit() -> None:
    settings = make_settings()

    assert settings.app_name == "ShipShape AI"
    assert settings.app_phase == "Phase 7"
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.upload_max_size == 50 * 1024 * 1024
    assert settings.scan_timeout_seconds == 300
    assert settings.sandbox_network_mode is SandboxNetworkMode.none
    assert settings.db_pool_size == 5
    assert settings.llm_configured is False


def test_log_level_is_normalised() -> None:
    settings = make_settings(log_level="debug")
    assert settings.log_level == "DEBUG"


def test_cors_origins_accept_comma_separated_values() -> None:
    settings = make_settings(cors_origins="http://a.test, http://b.test")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_cors_origins_from_environment_are_comma_separated(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://one.test,http://two.test")

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://one.test", "http://two.test"]


def test_database_url_requires_async_driver() -> None:
    with pytest.raises(ValidationError) as excinfo:
        make_settings(database_url="postgresql://user:pass@localhost:5432/db")
    assert "postgresql+asyncpg" in str(excinfo.value)


def test_non_positive_limits_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(upload_max_size=0)
    with pytest.raises(ValidationError):
        make_settings(scan_timeout_seconds=0)
    with pytest.raises(ValidationError):
        make_settings(sandbox_cpu_limit=0)


def test_invalid_log_level_and_provider_are_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(log_level="LOUD")
    with pytest.raises(ValidationError):
        make_settings(llm_provider="unknown-vendor")


def test_production_environment_is_parsed() -> None:
    settings = make_settings(
        app_env="production",
        auth_secret_key="test-only-production-secret-value-123456",
    )
    assert settings.app_env is AppEnv.production
    assert settings.is_production is True


def test_llm_requires_provider_model_and_key() -> None:
    assert make_settings(llm_provider="openai", llm_model="gpt-4o").llm_configured is False
    configured = make_settings(
        llm_provider="openai", llm_model="gpt-4o", llm_api_key="sk-test-value-123456"
    )
    assert configured.llm_configured is True


def test_blank_llm_values_become_none() -> None:
    settings = make_settings(llm_provider="", llm_model="", llm_api_key="")
    assert settings.llm_provider is None
    assert settings.llm_model is None
    assert settings.llm_api_key is None


def test_api_key_is_not_exposed_by_repr_or_dump() -> None:
    secret = "sk-super-secret-value-98765"
    settings = make_settings(
        llm_provider="openai", llm_model="gpt-4o", llm_api_key=secret
    )

    assert secret not in repr(settings)
    assert secret not in str(settings.model_dump())
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == secret


def test_database_driver_property() -> None:
    settings = make_settings()
    assert settings.database_driver == "postgresql+asyncpg"
