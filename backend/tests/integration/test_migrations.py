"""Migration tests against a real PostgreSQL instance."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATABASE_URL = os.environ["DATABASE_URL"]

pytestmark = pytest.mark.integration


def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": DATABASE_URL},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


async def test_initial_migration_is_applied(migrated_database) -> None:
    engine = create_async_engine(DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            revision = (
                await connection.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar_one()
            table = (
                await connection.execute(text("SELECT to_regclass('public.app_metadata')"))
            ).scalar_one()
            columns = (
                await connection.execute(
                    text(
                        "SELECT column_name, data_type FROM information_schema.columns "
                        "WHERE table_name = 'app_metadata' ORDER BY ordinal_position"
                    )
                )
            ).all()
            projects_table = (
                await connection.execute(text("SELECT to_regclass('public.projects')"))
            ).scalar_one()
            project_columns = (
                await connection.execute(
                    text(
                        "SELECT column_name, data_type FROM information_schema.columns "
                        "WHERE table_name = 'projects' ORDER BY ordinal_position"
                    )
                )
            ).all()
            scans_table = (
                await connection.execute(text("SELECT to_regclass('public.scans')"))
            ).scalar_one()
            scan_columns = (
                await connection.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'scans' ORDER BY ordinal_position"
                    )
                )
            ).scalars().all()
            findings_table = (
                await connection.execute(text("SELECT to_regclass('public.findings')"))
            ).scalar_one()
            runs_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.scan_analyzer_runs')")
                )
            ).scalar_one()
            finding_columns = (
                await connection.execute(
                    text(
                        "SELECT column_name, data_type FROM information_schema.columns "
                        "WHERE table_name = 'findings' ORDER BY ordinal_position"
                    )
                )
            ).all()
            scan_indexes = (
                await connection.execute(
                    text("SELECT indexname FROM pg_indexes WHERE tablename = 'scans'")
                )
            ).scalars().all()
            agent_runs_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.scan_agent_runs')")
                )
            ).scalar_one()
            plans_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.remediation_plans')")
                )
            ).scalar_one()
            events_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.scan_events')")
                )
            ).scalar_one()
            approvals_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.approval_requests')")
                )
            ).scalar_one()
            patches_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.patch_records')")
                )
            ).scalar_one()
            verification_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.verification_results')")
                )
            ).scalar_one()
            audit_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.audit_events')")
                )
            ).scalar_one()
            blueprints_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.architecture_blueprints')")
                )
            ).scalar_one()
            users_table = (
                await connection.execute(text("SELECT to_regclass('public.users')"))
            ).scalar_one()
            auth_sessions_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.auth_sessions')")
                )
            ).scalar_one()
            security_audit_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.security_audit_events')")
                )
            ).scalar_one()
            chat_threads_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.chat_threads')")
                )
            ).scalar_one()
            chat_messages_table = (
                await connection.execute(
                    text("SELECT to_regclass('public.chat_messages')")
                )
            ).scalar_one()
            architecture_table = (
                await connection.execute(
                    text(
                        "SELECT to_regclass('public.project_architecture_rules')"
                    )
                )
            ).scalar_one()
    finally:
        await engine.dispose()

    assert revision == "0011_structure_triage"
    assert table == "app_metadata"
    assert [row[0] for row in columns] == [
        "id",
        "meta_key",
        "value",
        "created_at",
        "updated_at",
    ]
    assert dict(columns)["value"] == "jsonb"

    assert projects_table == "projects"
    assert [row[0] for row in project_columns] == [
        "id",
        "name",
        "description",
        "source_type",
        "source_path",
        "status",
        "profile",
        "file_stats",
        "error_summary",
        "created_at",
        "updated_at",
        "owner_id",
    ]
    assert dict(project_columns)["profile"] == "jsonb"

    assert scans_table == "scans"
    assert "structure_profile" in scan_columns
    assert "structure_triage" in scan_columns
    assert findings_table == "findings"
    assert runs_table == "scan_analyzer_runs"
    assert [row[0] for row in finding_columns] == [
        "id",
        "scan_id",
        "category",
        "severity",
        "title",
        "description",
        "file_path",
        "line_start",
        "line_end",
        "evidence",
        "confidence",
        "impact",
        "recommended_action",
        "auto_fix_allowed",
        "source_tool",
        "source_agent",
        "rule_id",
        "fingerprint",
        "status",
        "created_at",
        "evidence_kind",
        "details",
    ]
    assert dict(finding_columns)["details"] == "jsonb"
    assert "uq_scans_active_project" in scan_indexes
    assert "uq_scans_workflow_thread_id" in scan_indexes
    assert agent_runs_table == "scan_agent_runs"
    assert plans_table == "remediation_plans"
    assert events_table == "scan_events"
    assert approvals_table == "approval_requests"
    assert patches_table == "patch_records"
    assert verification_table == "verification_results"
    assert audit_table == "audit_events"
    assert blueprints_table == "architecture_blueprints"
    assert users_table == "users"
    assert auth_sessions_table == "auth_sessions"
    assert security_audit_table == "security_audit_events"
    assert chat_threads_table == "chat_threads"
    assert chat_messages_table == "chat_messages"
    assert architecture_table == "project_architecture_rules"


def test_migrations_are_idempotent(migrated_database) -> None:
    result = run_alembic("upgrade", "head")

    assert result.returncode == 0, result.stderr
    assert "Running upgrade" not in result.stdout


def test_offline_sql_generation_works() -> None:
    result = run_alembic("upgrade", "head", "--sql")

    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE app_metadata" in result.stdout
    assert "JSONB" in result.stdout
