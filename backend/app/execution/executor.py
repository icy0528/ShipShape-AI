"""Restricted executor for approved structured patches.

This is a filesystem-isolated workspace plus a fixed command allowlist, not a
full security sandbox. Project tests run inside a disposable copy with
minimal environment, resource limits and a hard timeout. The original project
is never modified.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import shutil
import sys
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analyzers.base import AnalyzerContext
from app.analyzers.ruff_analyzer import RuffAnalyzer
from app.core.config import Settings
from app.execution.tooling import CommandResult, run_command
from app.models.scan import (
    ApprovalRequest,
    AuditEvent,
    Finding,
    PatchRecord,
    RemediationPlan,
    VerificationResult,
)
from app.policies.engine import PolicyItem, evaluate_plan
from app.schemas.project import ProjectProfile

logger = logging.getLogger(__name__)


@dataclass
class ExecutionOutcome:
    applied: int = 0
    verified: int = 0
    failed: int = 0
    skipped: int = 0
    changed_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    verification_summary: str = ""


class RestrictedExecutor:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        registry,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._registry = registry

    async def execute(
        self,
        *,
        scan_id: uuid.UUID,
        project_path: Path,
        profile: ProjectProfile,
        action_indices: list[int] | None = None,
    ) -> ExecutionOutcome:
        async with self._session_factory() as session:
            plan = await session.scalar(
                select(RemediationPlan)
                .where(RemediationPlan.scan_id == scan_id)
                .order_by(RemediationPlan.version.desc())
                .limit(1)
            )
            if plan is None:
                return ExecutionOutcome(skipped=1, verification_summary="没有修复计划")

        evaluation = evaluate_plan(
            scan_id=scan_id, plan=plan, project_path=project_path
        )
        approved = []
        for item in evaluation.executable:
            if action_indices is not None and item.index not in action_indices:
                continue
            approval = await self._approved(session, scan_id, item)
            if approval is not None:
                approved.append((item, approval))
        if not approved:
            return ExecutionOutcome(
                skipped=1, verification_summary="没有已批准的补丁"
            )

        workspace = await asyncio.to_thread(
            self._prepare_workspace, scan_id, project_path
        )
        outcome = ExecutionOutcome()
        for item, _approval in approved:
            result = await self._apply_and_verify(
                scan_id=scan_id,
                plan=plan,
                item=item,
                workspace=workspace,
                profile=profile,
            )
            if result.applied:
                outcome.applied += 1
                outcome.changed_files.extend(result.changed_files)
            if result.verified:
                outcome.verified += 1
            elif result.failed:
                outcome.failed += 1
            else:
                outcome.skipped += 1
            outcome.errors.extend(result.errors)

        outcome.changed_files = sorted(set(outcome.changed_files))
        outcome.verification_summary = (
            f"应用 {outcome.applied}，验证通过 {outcome.verified}，失败 {outcome.failed}。"
        )
        async with self._session_factory() as session:
            plan = await session.get(RemediationPlan, plan.id)
            if plan is not None:
                plan.status = (
                    "applied"
                    if outcome.failed == 0 and outcome.verified > 0
                    else "verification_failed"
                )
                await session.commit()
        return outcome

    async def _approved(
        self, session: AsyncSession, scan_id: uuid.UUID, item: PolicyItem
    ) -> ApprovalRequest | None:
        approval = await session.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.scan_id == scan_id,
                ApprovalRequest.action_hash == item.action_hash,
            )
        )
        now = datetime.now(UTC)
        if (
            approval is None
            or approval.status != "approved"
            or approval.expires_at <= now
        ):
            return None
        if approval.action_hash != item.action_hash:
            return None
        return approval

    def _prepare_workspace(self, scan_id: uuid.UUID, project_path: Path) -> Path:
        root = self._settings.workspace_root.resolve()
        root.mkdir(parents=True, exist_ok=True)
        scan_dir = (root / str(scan_id)).resolve()
        if not scan_dir.is_relative_to(root):
            raise RuntimeError("workspace path escaped root")
        if scan_dir.exists():
            shutil.rmtree(scan_dir)
        repo = scan_dir / "repo"
        repo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(project_path, repo, symlinks=False)
        for path in repo.rglob("*"):
            if path.is_symlink():
                shutil.rmtree(scan_dir, ignore_errors=True)
                raise RuntimeError("workspace copy contains a symlink")
        return repo

    async def _apply_and_verify(
        self,
        *,
        scan_id: uuid.UUID,
        plan: RemediationPlan,
        item: PolicyItem,
        workspace: Path,
        profile: ProjectProfile,
    ) -> ExecutionOutcome:
        patch = item.action.patch
        if patch is None:
            return ExecutionOutcome(skipped=1)
        outcome = ExecutionOutcome()
        relative = patch.file_path
        target = (workspace / relative).resolve()
        if not target.is_relative_to(workspace) or not target.is_file():
            outcome.failed = 1
            outcome.errors.append("补丁目标路径越界或不存在。")
            return outcome

        try:
            raw = target.read_bytes()
            if hashlib.sha256(raw).hexdigest() != patch.original_sha256:
                raise ValueError("original file hash does not match approval")
            lines = raw.decode("utf-8").splitlines(keepends=True)
            start = patch.line_start - 1
            end = patch.line_end
            if start < 0 or end > len(lines) or end < start + 1:
                raise ValueError("patch line range is invalid")
            replacement = patch.replacement
            if replacement and not replacement.endswith("\n"):
                replacement += "\n"
            lines[start:end] = [replacement] if replacement else []
            content = "".join(lines).encode("utf-8")
            temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
            temp.write_bytes(content)
            os.replace(temp, target)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            outcome.failed = 1
            outcome.errors.append(f"补丁应用失败：{type(exc).__name__}")
            await self._record_failure(scan_id, plan, item, str(exc))
            return outcome

        outcome.applied = 1
        outcome.changed_files.append(relative)
        patch_record = await self._create_patch_record(scan_id, plan, item, relative)
        commands = await self._run_checks(workspace)
        rescan = await self._rescan(workspace, profile, patch)
        passed = all(result.status in {"passed", "skipped"} for result in commands) and rescan[
            0
        ]
        verification_status = "verified" if passed else "failed"
        await self._record_verification(
            scan_id, patch_record.id, commands, rescan, verification_status
        )

        async with self._session_factory() as session:
            record = await session.get(PatchRecord, patch_record.id)
            if record is not None:
                record.verification_status = verification_status
            finding_id = _uuid(item.action.finding_id)
            finding = await session.get(Finding, finding_id) if finding_id else None
            if finding is not None and passed:
                finding.status = "fixed"
            session.add(
                AuditEvent(
                    scan_id=scan_id,
                    actor_type="system",
                    actor_id="executor",
                    action="patch.verify" if passed else "patch.verification_failed",
                    target_type="finding",
                    target_id=str(finding_id or ""),
                    details={
                        "action_hash": item.action_hash,
                        "changed_files": [relative],
                        "verified": passed,
                    },
                )
            )
            await session.commit()

        if passed:
            outcome.verified = 1
        else:
            outcome.failed = 1
            outcome.errors.append(
                "验证未通过：" + (rescan[2] or "测试或复扫失败")
            )
        return outcome

    async def _create_patch_record(
        self,
        scan_id: uuid.UUID,
        plan: RemediationPlan,
        item: PolicyItem,
        relative: str,
    ) -> PatchRecord:
        async with self._session_factory() as session:
            record = PatchRecord(
                scan_id=scan_id,
                finding_id=_uuid(item.action.finding_id),
                action_hash=item.action_hash,
                patch_summary=item.action.patch.summary
                if item.action.patch
                else item.action.title,
                patch_hash=hashlib.sha256(
                    (item.action.patch.model_dump_json() if item.action.patch else "").encode()
                ).hexdigest(),
                changed_files=[relative],
                execution_status="applied",
                verification_status="pending",
            )
            session.add(record)
            session.add(
                AuditEvent(
                    scan_id=scan_id,
                    actor_type="system",
                    actor_id="executor",
                    action="patch.applied",
                    target_type="plan",
                    target_id=str(plan.id),
                    details={
                        "action_hash": item.action_hash,
                        "changed_files": [relative],
                    },
                )
            )
            await session.commit()
            await session.refresh(record)
            return record

    async def _record_failure(
        self,
        scan_id: uuid.UUID,
        plan: RemediationPlan,
        item: PolicyItem,
        reason: str,
    ) -> None:
        async with self._session_factory() as session:
            session.add(
                PatchRecord(
                    scan_id=scan_id,
                    finding_id=_uuid(item.action.finding_id),
                    action_hash=item.action_hash,
                    patch_summary="补丁应用失败",
                    patch_hash=hashlib.sha256(reason.encode()).hexdigest(),
                    changed_files=[],
                    execution_status="failed",
                    verification_status="failed",
                )
            )
            session.add(
                AuditEvent(
                    scan_id=scan_id,
                    actor_type="system",
                    actor_id="executor",
                    action="patch.failed",
                    target_type="plan",
                    target_id=str(plan.id),
                    details={"action_hash": item.action_hash, "reason": reason[:300]},
                )
            )
            await session.commit()

    async def _run_checks(self, workspace: Path) -> list[CommandResult]:
        results: list[CommandResult] = []
        results.append(await self._run_fixed("compileall", [
            sys.executable, "-m", "compileall", "-q", "."
        ], workspace))
        if self._has_tests(workspace):
            results.append(await self._run_fixed("pytest", [
                sys.executable, "-m", "pytest", "-q", "--disable-warnings", "--maxfail=1"
            ], workspace))
        else:
            results.append(
                CommandResult(
                    command_name="pytest",
                    exit_code=None,
                    status="skipped",
                    output="项目未包含可识别的测试，跳过测试命令。",
                    duration_ms=0,
                )
            )
        return results

    async def _run_fixed(
        self, name: str, argv: list[str], workspace: Path
    ) -> CommandResult:
        env = {
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": str(workspace),
            "TMPDIR": str(workspace / ".tmp"),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "NO_COLOR": "1",
            "TERM": "dumb",
        }
        if os.name == "nt":
            for key in (
                "SYSTEMROOT",
                "SYSTEMDRIVE",
                "COMSPEC",
                "WINDIR",
                "TEMP",
                "TMP",
                "USERPROFILE",
                "APPDATA",
                "LOCALAPPDATA",
                "NUMBER_OF_PROCESSORS",
                "PROCESSOR_ARCHITECTURE",
            ):
                value = os.environ.get(key)
                if value:
                    env[key] = value
        (workspace / ".tmp").mkdir(exist_ok=True)
        return await asyncio.to_thread(
            run_command,
            name,
            argv,
            cwd=workspace,
            timeout=self._settings.executor_timeout_seconds,
            env=env,
            memory_mb=self._settings.executor_memory_limit_mb,
            cpu_seconds=self._settings.executor_cpu_seconds,
            max_output=self._settings.executor_max_output_chars,
        )

    def _has_tests(self, workspace: Path) -> bool:
        tests = workspace / "tests"
        if tests.is_dir() and any(tests.rglob("test_*.py")):
            return True
        if any(workspace.glob("test_*.py")):
            return True
        return (workspace / "pytest.ini").is_file()

    async def _rescan(
        self, workspace: Path, profile: ProjectProfile, patch
    ) -> tuple[bool, str, str]:
        context = AnalyzerContext(
            project_path=workspace,
            profile=profile,
            timeout_seconds=self._settings.scan_analyzer_timeout_seconds,
            max_findings=self._settings.scan_max_findings_per_analyzer,
        )
        result = await asyncio.to_thread(RuffAnalyzer().analyze, context)
        target_rule = "F401"
        remaining = [
            finding
            for finding in result.findings
            if finding.rule_id == target_rule and finding.file_path == patch.file_path
        ]
        ok = result.status in {"completed", "partial"} and not remaining
        reason = (
            "复扫未再报告目标规则。"
            if ok
            else "复扫仍报告目标规则或工具失败。"
        )
        return ok, reason, f"rescan status={result.status}, target_remaining={len(remaining)}"

    async def _record_verification(
        self,
        scan_id: uuid.UUID,
        patch_id: uuid.UUID,
        commands: list[CommandResult],
        rescan: tuple[bool, str, str],
        final_status: str,
    ) -> None:
        async with self._session_factory() as session:
            for command in commands:
                session.add(
                    VerificationResult(
                        scan_id=scan_id,
                        patch_id=patch_id,
                        check_type="command",
                        command_name=command.command_name,
                        exit_code=command.exit_code,
                        status=command.status,
                        sanitized_output=command.output,
                        started_at=command.started_at,
                        finished_at=command.finished_at,
                    )
                )
            session.add(
                VerificationResult(
                    scan_id=scan_id,
                    patch_id=patch_id,
                    check_type="rescan",
                    command_name="ruff",
                    exit_code=0 if rescan[0] else 1,
                    status="passed" if rescan[0] else "failed",
                    sanitized_output=rescan[2],
                    started_at=datetime.now(UTC),
                    finished_at=datetime.now(UTC),
                )
            )
            record = await session.get(PatchRecord, patch_id)
            if record is not None:
                record.verification_status = final_status
            await session.commit()


def _uuid(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except (ValueError, TypeError):
        return None
