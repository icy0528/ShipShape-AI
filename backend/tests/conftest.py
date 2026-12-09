"""Shared test fixtures.

Environment variables are set before any ``app`` import so configuration is
resolved once, against the dedicated test database.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://shipshape:shipshape@127.0.0.1:5432/shipshape_test",
)

# Must run before importing app modules (Settings is cached).
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"
os.environ.setdefault("LOG_LEVEL", "WARNING")

from app.core.config import AppEnv, Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def database_reachable(url: str = TEST_DATABASE_URL, timeout: float = 2.0) -> bool:
    parsed = make_url(url)
    host = parsed.host or "127.0.0.1"
    port = parsed.port or 5432
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


requires_database = pytest.mark.skipif(
    not database_reachable(),
    reason=(
        "PostgreSQL is not reachable at "
        f"{make_url(TEST_DATABASE_URL).render_as_string(hide_password=True)}; "
        "start it with `docker compose up -d db` or set TEST_DATABASE_URL"
    ),
)


@pytest.fixture(scope="session")
def migrated_database() -> None:
    """Apply migrations to the test database once per session."""

    if not database_reachable():
        pytest.skip("PostgreSQL test database is not reachable")

    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL, "APP_ENV": "test"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(
            "alembic upgrade head failed:\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env=AppEnv.test,
        log_level="WARNING",
        database_url=TEST_DATABASE_URL,
        project_storage_root=tmp_path / "projects",
        workspace_root=tmp_path / "workspaces",
        # Tests must never consume a developer's real .env/LLM key.
        llm_provider=None,
        llm_model=None,
        llm_api_key=None,
    )


@pytest.fixture
async def app(test_settings: Settings, migrated_database) -> AsyncIterator:
    application = create_app(test_settings)
    try:
        yield application
    finally:
        await application.state.db.dispose()


@pytest.fixture
async def auth_identity(app):
    from tests.auth_helpers import create_user_token

    return await create_user_token(app)


@pytest.fixture
async def client(app, auth_identity) -> AsyncIterator[httpx.AsyncClient]:
    from tests.auth_helpers import auth_client

    _, token = auth_identity
    async with auth_client(app, token) as async_client:
        yield async_client


@pytest.fixture
async def anon_client(app) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as async_client:
        yield async_client
