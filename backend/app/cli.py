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
import json
import os
import sys
from pathlib import Path

from app.auth.service import (
    claim_unowned_projects,
    create_user,
    get_user_by_email,
)
from app.ci.dependency_ci import (
    DEPENDENCY_FAIL_ON,
    DependencyCiError,
    DependencyCiOptions,
    run_dependency_ci,
)
from app.ci.dependency_ci import (
    format_report as format_dependency_report,
)
from app.ci.structure_ci import (
    FAIL_ON_CHOICES,
    CiOptions,
    StructureCiError,
    format_report,
    run_structure_ci,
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


def _run_structure_ci(args: argparse.Namespace) -> int:
    options = CiOptions(
        project_path=Path(args.path),
        base=args.base,
        head=args.head,
        diff_file=Path(args.diff_file) if args.diff_file else None,
        baseline_path=Path(args.baseline) if args.baseline else None,
        write_baseline_path=(
            Path(args.write_baseline) if args.write_baseline else None
        ),
        architecture_config_path=(
            Path(args.architecture_config) if args.architecture_config else None
        ),
        exclude=tuple(args.exclude or ()),
        fail_on=args.fail_on,
    )
    try:
        exit_code, report = run_structure_ci(options)
    except StructureCiError as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return 2

    output = (
        json.dumps(report, ensure_ascii=False, indent=2)
        if args.format == "json"
        else format_report(report)
    )
    if args.output:
        try:
            Path(args.output).write_text(f"{output}\n", encoding="utf-8")
        except OSError as exc:
            print(f"failed: cannot write output: {exc}", file=sys.stderr)
            return 2
    if args.format == "text" or not args.output:
        print(output)
    return exit_code


def _run_dependency_ci(args: argparse.Namespace) -> int:
    options = DependencyCiOptions(
        project_path=Path(args.path),
        fail_on=args.fail_on,
        online=args.online,
        deny_licenses=tuple(args.deny_license or ()),
    )
    try:
        exit_code, report = run_dependency_ci(options)
    except DependencyCiError as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return 2

    output = (
        json.dumps(report, ensure_ascii=False, indent=2)
        if args.format == "json"
        else format_dependency_report(report)
    )
    if args.output:
        try:
            Path(args.output).write_text(f"{output}\n", encoding="utf-8")
        except OSError as exc:
            print(f"failed: cannot write output: {exc}", file=sys.stderr)
            return 2
    if args.format == "text" or not args.output:
        print(output)
    return exit_code


def main(argv: list[str] | None = None) -> int:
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

    ci = sub.add_parser(
        "structure-ci",
        help="Review structural findings in changed files for CI/PR gate.",
    )
    ci.add_argument("--path", default=".", help="Project root (default: .)")
    ci.add_argument(
        "--base",
        help="Git base ref; changed files are read from base...head.",
    )
    ci.add_argument("--head", default="HEAD", help="Git head ref (default: HEAD)")
    ci.add_argument(
        "--diff-file",
        help="Optional file with one changed path per line; overrides --base.",
    )
    ci.add_argument(
        "--baseline",
        help=(
            "Optional baseline JSON with known findings to exclude. "
            "Defaults to .shipshape/baseline.json when present."
        ),
    )
    ci.add_argument(
        "--write-baseline",
        help="Write current full findings as a baseline JSON file.",
    )
    ci.add_argument(
        "--architecture-config",
        help=(
            "Project architecture JSON. Defaults to .shipshape/architecture.json "
            "when present."
        ),
    )
    ci.add_argument(
        "--exclude",
        action="append",
        help=(
            "Path prefix or glob to exclude from findings (repeatable). "
            "Use for fixtures or generated code."
        ),
    )
    ci.add_argument(
        "--fail-on",
        choices=FAIL_ON_CHOICES,
        default="medium",
        help="Gate threshold for new findings (default: medium).",
    )
    ci.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Report format (default: text).",
    )
    ci.add_argument("--output", help="Optional report output path.")

    dependency = sub.add_parser(
        "dependency-ci",
        help="Fail CI when dependency vulnerabilities exceed a threshold.",
    )
    dependency.add_argument("--path", default=".", help="Project root (default: .)")
    dependency.add_argument(
        "--fail-on",
        choices=DEPENDENCY_FAIL_ON,
        default="high",
        help="Minimum severity that fails CI (default: high).",
    )
    dependency.add_argument(
        "--online",
        action="store_true",
        help="Query OSV online instead of only using the bundled snapshot.",
    )
    dependency.add_argument(
        "--deny-license",
        action="append",
        help="Deny an SPDX license id (repeatable).",
    )
    dependency.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Report format (default: text).",
    )
    dependency.add_argument("--output", help="Optional report output path.")

    args = parser.parse_args(argv)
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
    if args.command == "structure-ci":
        return _run_structure_ci(args)
    if args.command == "dependency-ci":
        return _run_dependency_ci(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
