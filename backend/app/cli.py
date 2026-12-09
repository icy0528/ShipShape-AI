"""Operational CLI commands that are available inside the backend image.

Examples:
  python -m app.cli create-user --email owner@example.com
  SHIPSHAPE_PASSWORD='...' python -m app.cli create-user \
      --email owner@example.com --claim-unowned
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from app.auth.service import (
    claim_unowned_projects,
    create_user,
    get_user_by_email,
)
from app.core.config import get_settings
from app.db.session import Database


async def _create_user(email: str, password: str, claim: bool) -> int:
    settings = get_settings()
    db = Database(settings)
    try:
        async with db.session_factory() as session:
            user = await get_user_by_email(session, email)
            if user is None:
                user = await create_user(session, email=email, password=password)
                print(f"created user {user.email} ({user.id})")
            else:
                print(f"user already exists: {user.email} ({user.id})")
            if claim:
                count = await claim_unowned_projects(session, user=user)
                print(f"claimed {count} unowned project(s)")
        return 0
    finally:
        await db.dispose()


def _password_from_env_or_prompt() -> str | None:
    password = os.environ.get("SHIPSHAPE_PASSWORD")
    if password:
        return password
    if not sys.stdin.isatty():
        print("set SHIPSHAPE_PASSWORD or run interactively", file=sys.stderr)
        return None
    password = getpass.getpass("Password: ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("passwords do not match", file=sys.stderr)
        return None
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description="ShipShape AI operations CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser(
        "create-user", help="Create an account (no public registration exists)"
    )
    create.add_argument("--email", required=True)
    create.add_argument(
        "--claim-unowned",
        action="store_true",
        help="Assign legacy projects with owner_id NULL to this user.",
    )

    args = parser.parse_args()
    if args.command == "create-user":
        password = _password_from_env_or_prompt()
        if password is None:
            return 2
        try:
            return asyncio.run(
                _create_user(args.email, password, args.claim_unowned)
            )
        except Exception as exc:  # noqa: BLE001 - CLI should show actionable error
            print(f"failed: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
