"""Print a non-secret production configuration summary.

Run with ``APP_ENV=production`` after setting real database credentials,
CORS origins and secrets. This does not connect to the database or any LLM.
"""

from __future__ import annotations

import sys

from app.core.config import get_settings
from pydantic import ValidationError


def main() -> int:
    try:
        settings = get_settings()
    except ValidationError as exc:
        print("production configuration is invalid:", file=sys.stderr)
        for error in exc.errors():
            location = ".".join(str(part) for part in error.get("loc", ()))
            print(f"- {location}: {error.get('msg')}", file=sys.stderr)
        return 1

    print(f"environment: {settings.app_env.value}")
    print(f"phase: {settings.app_phase} / version: {settings.app_version}")
    print(f"docs_visible: {settings.docs_visible}")
    print(f"cors_origins: {', '.join(settings.cors_origins) or '(same-origin only)'}")
    print(f"database_driver: {settings.database_driver}")
    print(f"scan_worker_enabled: {settings.scan_worker_enabled}")
    print(f"workspace_cleanup_enabled: {settings.workspace_cleanup_enabled}")
    print(f"workspace_retention_hours: {settings.workspace_retention_hours}")
    print(f"llm_configured: {settings.llm_configured}")
    if not settings.is_production:
        print("warning: APP_ENV is not production", file=sys.stderr)
    print(
        "warning: this build is single-user; approvals have no authentication. "
        "Do not expose it publicly.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
