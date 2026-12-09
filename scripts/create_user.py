"""Create a ShipShape user without putting a password in shell history.

Usage:
  SHIPSHAPE_PASSWORD='...' .venv/bin/python ../scripts/create_user.py \
      --email owner@example.com --claim-unowned

Run from ``backend/`` or use the installed package. The password may also be
entered interactively when stdin is a TTY.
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


async def _run(email: str, password: str, claim: bool) -> int:
    settings = get_settings()
    db = Database(settings)
    try:
        async with db.session_factory() as session:
            user = await get_user_by_email(session, email)
            if user is None:
                user = await create_user(
                    session, email=email, password=password
                )
                print(f"created user {user.email} ({user.id})")
            else:
                print(f"user already exists: {user.email} ({user.id})")
            if claim:
                count = await claim_unowned_projects(session, user=user)
                print(f"claimed {count} unowned project(s)")
        return 0
    finally:
        await db.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument(
        "--claim-unowned",
        action="store_true",
        help="Assign projects with owner_id NULL (legacy data) to this user.",
    )
    args = parser.parse_args()
    password = os.environ.get("SHIPSHAPE_PASSWORD")
    if not password:
        if not sys.stdin.isatty():
            print(
                "set SHIPSHAPE_PASSWORD or run interactively",
                file=sys.stderr,
            )
            return 2
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("passwords do not match", file=sys.stderr)
            return 2
    try:
        return asyncio.run(
            _run(args.email, password, args.claim_unowned)
        )
    except Exception as exc:  # noqa: BLE001 - CLI should show actionable error
        print(f"failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
