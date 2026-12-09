"""Phase 7 production configuration, headers and cleanup tests."""

from __future__ import annotations

import os
import time
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.execution.maintenance import cleanup_stale_workspaces
from app.services.reports import _md_cell

SAFE_DB = "postgresql+asyncpg://user:strong-password@db:5432/shipshape"


def production_settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "app_env": "production",
        "database_url": SAFE_DB,
        "cors_origins": ["https://app.example.test"],
        "auth_secret_key": "test-only-production-secret-value-123456",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_hides_docs_by_default() -> None:
    settings = production_settings()
    assert settings.docs_visible is False
    assert Settings(_env_file=None, docs_enabled=True).docs_visible is True


def test_production_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        production_settings(cors_origins=["*"])


def test_production_rejects_default_database_credentials() -> None:
    with pytest.raises(ValidationError, match="default database credentials"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url="postgresql+asyncpg://shipshape:shipshape@db:5432/shipshape",
            cors_origins=["https://app.example.test"],
        )


def test_production_can_explicitly_enable_docs() -> None:
    settings = production_settings(docs_enabled=True)
    assert settings.docs_visible is True


def test_production_app_disables_openapi_routes() -> None:
    from app.main import create_app

    app = create_app(production_settings())
    assert app.docs_url is None
    assert app.openapi_url is None
    assert app.redoc_url is None


async def test_responses_include_security_headers(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "geolocation=()" in response.headers["Permissions-Policy"]
    assert response.headers["Cross-Origin-Resource-Policy"] == "same-origin"


def test_workspace_cleanup_removes_only_stale_directories(
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspaces"
    root.mkdir()
    old = root / "old-scan"
    recent = root / "recent-scan"
    old.mkdir()
    recent.mkdir()
    (old / "repo").mkdir()
    old_time = time.time() - 10 * 3600
    os.utime(old, (old_time, old_time))

    target = tmp_path / "outside"
    target.mkdir()
    link = root / "linked"
    link.symlink_to(target, target_is_directory=True)

    removed = cleanup_stale_workspaces(root, max_age_hours=1)

    assert removed == 1
    assert not old.exists()
    assert recent.is_dir()
    assert link.is_symlink()
    assert target.is_dir()


def test_markdown_cells_escape_table_and_html_breaks() -> None:
    assert _md_cell("a|b\nc") == "a\\|b<br>c"
    assert _md_cell(None) == ""
