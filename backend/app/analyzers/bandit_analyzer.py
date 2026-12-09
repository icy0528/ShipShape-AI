"""Bandit adapter: deterministic Python security static analysis."""

from __future__ import annotations

import importlib.util
import json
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

BANDIT_EXCLUDES = ".venv,venv,node_modules,dist,build,__pycache__,.git"
SEVERITY_MAP = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"}
CONFIDENCE_MAP = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"}


class BanditAnalyzer(Analyzer):
    name = "bandit"
    supported_languages = ("python",)
    supported_frameworks = ()
    base_limitations = (
        "Bandit 仅分析 Python 源代码，不覆盖依赖漏洞、部署配置或运行时行为。",
        "Bandit 基于 AST 静态规则，不执行被扫描代码。",
        "未运行动态测试或漏洞利用验证；结论需人工复核。",
    )

    def can_run(self, profile: ProjectProfile) -> bool:
        return any(language.key == "python" for language in profile.languages)

    def analyze(self, context: AnalyzerContext) -> AnalyzerResult:
        if not self.can_run(context.profile):
            return AnalyzerResult(
                tool_name=self.name,
                status="skipped",
                error_summary="项目画像不包含 Python，Bandit 未执行。",
                limitations=list(self.base_limitations),
            )
        if importlib.util.find_spec("bandit") is None:
            return AnalyzerResult(
                tool_name=self.name,
                status="skipped",
                error_summary="Bandit 未安装，未执行安全扫描。",
                limitations=list(self.base_limitations),
            )

        if not context.project_path.is_dir():
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                error_summary="项目目录不存在或不可访问。",
                limitations=list(self.base_limitations),
            )

        with TemporaryDirectory(prefix="shipshape-bandit-") as workdir:
            cwd = Path(workdir)
            argv = [
                sys.executable,
                "-m",
                "bandit",
                "-r",
                str(context.project_path),
                "-f",
                "json",
                "-q",
                "-x",
                BANDIT_EXCLUDES,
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
                error_summary=f"Bandit 执行超过 {context.timeout_seconds} 秒，已终止。",
                limitations=list(self.base_limitations),
            )
        if execution.returncode not in (0, 1):
            detail = sanitize_text(execution.stderr, limit=300) or "未知工具错误"
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=execution.duration_ms,
                error_summary=f"Bandit 执行失败（exit={execution.returncode}）：{detail}",
                limitations=list(self.base_limitations),
            )

        raw = execution.stdout.strip()
        if not raw:
            payload: dict[str, Any] = {"results": [], "errors": []}
        else:
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                return AnalyzerResult(
                    tool_name=self.name,
                    status="failed",
                    duration_ms=execution.duration_ms,
                    error_summary="Bandit 返回了无法解析的输出（非 JSON）。",
                    limitations=list(self.base_limitations),
                )
        if not isinstance(payload, dict):
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=execution.duration_ms,
                error_summary="Bandit 返回了意外结构的输出。",
                limitations=list(self.base_limitations),
            )

        results = payload.get("results") or []
        errors = payload.get("errors") or []
        if not isinstance(results, list):
            results = []

        truncated = len(results) > context.max_findings
        findings = self.normalize_results(results[: context.max_findings], context)
        limitations = list(self.base_limitations)
        if errors:
            limitations.append(f"Bandit 报告 {len(errors)} 个解析/执行错误，结果可能不完整。")
        if truncated:
            limitations.append(
                f"结果超过 {context.max_findings} 条上限，仅保留前 {context.max_findings} 条。"
            )

        status = "partial" if errors or truncated else "completed"
        return AnalyzerResult(
            tool_name=self.name,
            status=status,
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
            rule_id = str(item.get("test_id") or "B000").strip()[:80]
            test_name = sanitize_text(str(item.get("test_name") or rule_id), limit=120)
            issue_text = sanitize_text(str(item.get("issue_text") or ""), limit=240)
            title = issue_text or test_name or f"Bandit 规则 {rule_id}"
            description = (
                f"Bandit 规则 {rule_id}（{test_name}）在代码中命中该模式。"
                "请结合下方证据与上下文复核。"
            )
            file_path = relative_project_path(
                item.get("filename"), context.project_path
            )
            line_start = _positive_int(item.get("line_number"))
            line_end = _line_end(item.get("line_range"), line_start)
            code = sanitize_text(str(item.get("code") or ""), limit=500)
            if not code:
                code = read_source_line(
                    context.project_path, file_path, line_start
                ) or ""
            evidence = sanitize_text(
                f"{code}\n(rule: {rule_id})" if code else f"rule: {rule_id}",
                limit=500,
            )

            cwe = item.get("issue_cwe")
            cwe_id = None
            if isinstance(cwe, dict):
                cwe_id = _positive_int(cwe.get("id"))
            impact = (
                f"Bandit 规则 {rule_id} 检测到该模式"
                + (f"（CWE-{cwe_id}）" if cwe_id else "")
                + "；实际可利用性与影响需结合代码上下文复核。"
            )
            fingerprint = build_fingerprint(
                self.name, rule_id, file_path, line_start, title
            )
            drafts[fingerprint] = FindingDraft(
                category="security",
                severity=SEVERITY_MAP.get(
                    str(item.get("issue_severity", "")).upper(), "low"
                ),
                title=title,
                description=description,
                file_path=file_path,
                line_start=line_start,
                line_end=line_end,
                evidence=evidence or None,
                confidence=CONFIDENCE_MAP.get(
                    str(item.get("issue_confidence", "")).upper(), "medium"
                ),
                impact=impact,
                recommended_action=(
                    "根据规则说明修复该代码模式，并重新扫描确认；"
                    "Phase 3 不支持自动修改。"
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


def _line_end(value: object, fallback: int | None) -> int | None:
    if isinstance(value, list) and value:
        candidates = [item for item in value if isinstance(item, int) and item > 0]
        if candidates:
            return max(candidates)
    return fallback
