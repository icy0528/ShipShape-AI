"""Ruff adapter: deterministic Python correctness/reliability rules."""

from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from app.analyzers.base import (
    Analyzer,
    AnalyzerContext,
    AnalyzerResult,
    FindingDraft,
    build_fingerprint,
    read_source_line,
    relative_project_path,
    sanitize_text,
)
from app.analyzers.tool_runner import minimal_environment, run_tool
from app.schemas.project import ProjectProfile

RUFF_SELECT = "E9,F63,F7,F82,F401,F841,B"


def resolve_ruff_binary() -> str | None:
    candidate = Path(sys.executable).with_name("ruff")
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return shutil.which("ruff")


def ruff_version() -> str | None:
    try:
        return importlib.metadata.version("ruff")
    except importlib.metadata.PackageNotFoundError:
        return None


def _rule_mapping(code: str) -> tuple[str, str, str]:
    """Return (category, severity, confidence) for a Ruff rule code."""

    if code.startswith(("E9", "F7", "F82")):
        return "reliability", "high", "high"
    if code.startswith("B"):
        return "reliability", "medium", "medium"
    if code.startswith("F"):
        return "maintainability", "low", "high"
    return "maintainability", "low", "medium"


class RuffAnalyzer(Analyzer):
    name = "ruff"
    supported_languages = ("python",)
    supported_frameworks = ()
    base_limitations = (
        "Ruff 仅分析 Python 语法与部分可靠性规则，不是完整安全扫描。",
        "Ruff 不检查依赖漏洞、部署配置或运行时行为。",
        "规则未覆盖 JavaScript/TypeScript 或其他语言。",
    )

    def can_run(self, profile: ProjectProfile) -> bool:
        return any(language.key == "python" for language in profile.languages)

    def analyze(self, context: AnalyzerContext) -> AnalyzerResult:
        if not self.can_run(context.profile):
            return AnalyzerResult(
                tool_name=self.name,
                status="skipped",
                error_summary="项目画像不包含 Python，Ruff 未执行。",
                limitations=list(self.base_limitations),
            )
        binary = resolve_ruff_binary()
        if binary is None:
            return AnalyzerResult(
                tool_name=self.name,
                status="skipped",
                error_summary="Ruff 未安装或不可执行，未运行代码规则检查。",
                limitations=list(self.base_limitations),
            )
        if not context.project_path.is_dir():
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                error_summary="项目目录不存在或不可访问。",
                limitations=list(self.base_limitations),
            )

        with TemporaryDirectory(prefix="shipshape-ruff-") as workdir:
            cwd = Path(workdir)
            argv = [
                binary,
                "check",
                "--isolated",
                "--no-cache",
                "--no-fix",
                "--no-respect-gitignore",
                "--output-format",
                "json",
                "--select",
                RUFF_SELECT,
                str(context.project_path),
            ]
            execution = run_tool(
                argv,
                cwd=cwd,
                timeout_seconds=context.timeout_seconds,
                env=minimal_environment(cwd),
            )

        if execution.timed_out:
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=execution.duration_ms,
                error_summary=f"Ruff 执行超过 {context.timeout_seconds} 秒，已终止。",
                limitations=list(self.base_limitations),
            )
        if execution.returncode not in (0, 1):
            detail = sanitize_text(execution.stderr, limit=300) or "未知工具错误"
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=execution.duration_ms,
                error_summary=f"Ruff 执行失败（exit={execution.returncode}）：{detail}",
                limitations=list(self.base_limitations),
            )

        raw = execution.stdout.strip()
        if not raw:
            payload: Any = []
        else:
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                return AnalyzerResult(
                    tool_name=self.name,
                    status="failed",
                    duration_ms=execution.duration_ms,
                    error_summary="Ruff 返回了无法解析的输出（非 JSON）。",
                    limitations=list(self.base_limitations),
                )
        if not isinstance(payload, list):
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=execution.duration_ms,
                error_summary="Ruff 返回了意外结构的输出。",
                limitations=list(self.base_limitations),
            )

        truncated = len(payload) > context.max_findings
        findings = self.normalize_results(payload[: context.max_findings], context)
        limitations = list(self.base_limitations)
        if truncated:
            limitations.append(
                f"结果超过 {context.max_findings} 条上限，仅保留前 {context.max_findings} 条。"
            )
        return AnalyzerResult(
            tool_name=self.name,
            status="partial" if truncated else "completed",
            findings=findings,
            duration_ms=execution.duration_ms,
            limitations=limitations,
        )

    def normalize_results(
        self, raw_results: Any, context: AnalyzerContext
    ) -> list[FindingDraft]:
        drafts: dict[str, FindingDraft] = {}
        if not isinstance(raw_results, list):
            return []

        for item in raw_results:
            if not isinstance(item, dict):
                continue
            rule_id = str(item.get("code") or "UNKNOWN").strip()[:80]
            message = sanitize_text(str(item.get("message") or ""), limit=400)
            location = (
                item.get("location") if isinstance(item.get("location"), dict) else {}
            )
            line_start = _positive_int(location.get("row"))
            end_location = (
                item.get("end_location")
                if isinstance(item.get("end_location"), dict)
                else {}
            )
            line_end = _positive_int(end_location.get("row")) or line_start
            file_path = relative_project_path(
                item.get("filename"), context.project_path
            )
            source_line = read_source_line(context.project_path, file_path, line_start)
            evidence = sanitize_text(
                source_line or f"{rule_id}: {message}", limit=500
            )
            category, severity, confidence = _rule_mapping(rule_id)
            title = message or f"Ruff 规则 {rule_id}"
            description = (
                f"Ruff 规则 {rule_id} 在 "
                f"{file_path or '项目外文件'}:{line_start or '?'} 报告该问题。"
            )
            fingerprint = build_fingerprint(
                self.name, rule_id, file_path, line_start, title
            )
            drafts[fingerprint] = FindingDraft(
                category=category,
                severity=severity,
                title=title[:300],
                description=description,
                file_path=file_path,
                line_start=line_start,
                line_end=line_end,
                evidence=evidence or None,
                confidence=confidence,
                impact=(
                    "该规则指向可能的缺陷或可维护性问题，"
                    "具体运行时影响需结合代码上下文复核。"
                ),
                recommended_action=(
                    "根据 Ruff 规则说明修复，并重新扫描确认；Phase 3 不支持自动修改。"
                ),
                source_tool=self.name,
                rule_id=rule_id,
                fingerprint=fingerprint,
            )
        return list(drafts.values())


def _positive_int(value: object) -> int | None:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None
