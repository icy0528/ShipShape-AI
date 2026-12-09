"""Health probing logic.

Readiness performs a real, time-boxed query against PostgreSQL. A failed or
slow database yields HTTP 503 instead of a cached "ok", so orchestrators can
drain traffic correctly.
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime

from sqlalchemy import text

from app.core.config import Settings
from app.core.logging import redact_text
from app.db.session import Database
from app.schemas.health import DependencyCheck, LiveHealth, ReadyHealth

SCHEMA_REVISION_QUERY = "SELECT version_num FROM alembic_version LIMIT 1"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _latency_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


def _describe_error(exc: BaseException) -> str:
    message = str(exc).strip().replace("\n", " ")
    return redact_text(f"{type(exc).__name__}: {message}", max_length=300)


class HealthService:
    def __init__(self, settings: Settings, database: Database) -> None:
        self._settings = settings
        self._db = database

    def live(self, request_id: str) -> LiveHealth:
        return LiveHealth(
            service=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.app_env.value,
            phase=self._settings.app_phase,
            timestamp=_utc_now(),
            request_id=request_id,
        )

    async def ready(self) -> tuple[ReadyHealth, int]:
        started = time.perf_counter()
        checks: list[DependencyCheck] = []
        schema_revision: str | None = None

        db_check = await self._check_database()
        checks.append(db_check)

        if db_check.status == "ok":
            schema_check, schema_revision = await self._check_schema()
            checks.append(schema_check)

        statuses = {check.status for check in checks}
        if "unavailable" in statuses:
            overall = "unavailable"
            http_status = 503
        elif "degraded" in statuses:
            overall = "degraded"
            http_status = 200
        else:
            overall = "ready"
            http_status = 200

        payload = ReadyHealth(
            status=overall,
            service=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.app_env.value,
            phase=self._settings.app_phase,
            timestamp=_utc_now(),
            duration_ms=_latency_ms(started),
            ai_analysis_enabled=self._settings.llm_configured,
            schema_revision=schema_revision,
            checks=checks,
        )
        return payload, http_status

    async def _check_database(self) -> DependencyCheck:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._settings.db_health_timeout_seconds):
                async with self._db.engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
        except TimeoutError:
            return DependencyCheck(
                name="database",
                status="unavailable",
                latency_ms=_latency_ms(started),
                summary="PostgreSQL readiness probe timed out",
                error=(
                    f"probe exceeded {self._settings.db_health_timeout_seconds}s"
                ),
            )
        except Exception as exc:  # noqa: BLE001 - probe must never raise
            return DependencyCheck(
                name="database",
                status="unavailable",
                latency_ms=_latency_ms(started),
                summary="PostgreSQL is not reachable",
                error=_describe_error(exc),
            )
        return DependencyCheck(
            name="database",
            status="ok",
            latency_ms=_latency_ms(started),
            summary="PostgreSQL accepted a read-only probe query",
        )

    async def _check_schema(self) -> tuple[DependencyCheck, str | None]:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._settings.db_health_timeout_seconds):
                async with self._db.engine.connect() as connection:
                    result = await connection.execute(text(SCHEMA_REVISION_QUERY))
                    revision = result.scalar_one_or_none()
        except TimeoutError:
            return (
                DependencyCheck(
                    name="schema",
                    status="degraded",
                    latency_ms=_latency_ms(started),
                    summary="Schema revision probe timed out",
                    error="migration state unknown, check timed out",
                ),
                None,
            )
        except Exception as exc:
            message = str(exc).lower()
            if "does not exist" in message or "undefinedtable" in message:
                return (
                    DependencyCheck(
                        name="schema",
                        status="degraded",
                        latency_ms=_latency_ms(started),
                        summary="Alembic migrations have not been applied",
                        error="alembic_version table is missing; run `alembic upgrade head`",
                    ),
                    None,
                )
            return (
                DependencyCheck(
                    name="schema",
                    status="degraded",
                    latency_ms=_latency_ms(started),
                    summary="Schema revision could not be read",
                    error=_describe_error(exc),
                ),
                None,
            )

        if not revision:
            return (
                DependencyCheck(
                    name="schema",
                    status="degraded",
                    latency_ms=_latency_ms(started),
                    summary="No Alembic revision recorded",
                    error="alembic_version is empty; run `alembic upgrade head`",
                ),
                None,
            )
        return (
            DependencyCheck(
                name="schema",
                status="ok",
                latency_ms=_latency_ms(started),
                summary=f"Alembic revision {revision} is applied",
            ),
            str(revision),
        )
