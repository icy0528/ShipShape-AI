"""Deterministic dependency inventory, vulnerability and license analysis."""

from __future__ import annotations

import time
from collections import Counter
from pathlib import Path
from typing import Any

from app.analyzers.base import (
    Analyzer,
    AnalyzerContext,
    AnalyzerResult,
    FindingDraft,
    build_fingerprint,
)
from app.analyzers.dependency.advisories import (
    AdvisoryProvider,
    OnlineAdvisoryProvider,
    SnapshotAdvisoryProvider,
)
from app.analyzers.dependency.inventory import build_inventory
from app.analyzers.dependency.models import (
    DependencyInventory,
    DependencyPackage,
    VulnerabilityMatch,
)
from app.analyzers.dependency.sbom import build_sbom
from app.schemas.project import ProjectProfile

SEVERITY_RANK = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
    "info": 0,
}
MAX_FINDINGS = 500


class DependencyAnalyzer(Analyzer):
    name = "dependency"
    supported_languages = ("python", "javascript", "typescript", "java")
    supported_frameworks = ()
    base_limitations = (
        "依赖检查只解析清单与锁文件，不安装依赖、不执行项目代码。",
        "漏洞匹配只针对精确版本；范围声明、未锁定版本不会参与匹配。",
        "离线快照只覆盖少量示例通告；可配置在线 OSV 获取完整数据。",
        "许可证信息取决于锁文件元数据，部分生态可能缺失。",
    )

    def __init__(
        self,
        *,
        provider: AdvisoryProvider | None = None,
        online: bool = False,
        endpoint: str = "https://api.osv.dev/v1/querybatch",
        timeout_seconds: int = 10,
        cache_dir: Path | None = None,
        cache_ttl_hours: int = 24,
        deny_licenses: tuple[str, ...] = (),
        max_packages: int = 1_000,
    ) -> None:
        if provider is not None:
            self._provider = provider
        elif online:
            self._provider = OnlineAdvisoryProvider(
                endpoint=endpoint,
                timeout_seconds=timeout_seconds,
                cache_dir=cache_dir,
                cache_ttl_hours=cache_ttl_hours,
            )
        else:
            self._provider = SnapshotAdvisoryProvider()
        self._deny_licenses = tuple(
            item.strip().lower() for item in deny_licenses if item.strip()
        )
        self._max_packages = max_packages

    def can_run(self, profile: ProjectProfile) -> bool:
        return True

    def normalize_results(
        self, raw_results: Any, context: AnalyzerContext
    ) -> list[FindingDraft]:
        _ = context
        if isinstance(raw_results, AnalyzerResult):
            return list(raw_results.findings)
        return []

    def analyze(self, context: AnalyzerContext) -> AnalyzerResult:
        started = time.perf_counter()
        try:
            return self._analyze(context, started)
        except Exception as exc:  # noqa: BLE001 - analyzer contract must not raise
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                duration_ms=int((time.perf_counter() - started) * 1000),
                error_summary=f"{type(exc).__name__}: {str(exc)[:300]}",
                limitations=list(self.base_limitations),
            )

    def _analyze(
        self, context: AnalyzerContext, started: float
    ) -> AnalyzerResult:
        if not context.project_path.is_dir():
            return AnalyzerResult(
                tool_name=self.name,
                status="failed",
                error_summary="项目目录不存在或不可访问。",
                limitations=list(self.base_limitations),
            )
        inventory = build_inventory(
            context.project_path, max_packages=self._max_packages
        )
        if not inventory.packages:
            return AnalyzerResult(
                tool_name=self.name,
                status="skipped",
                duration_ms=int((time.perf_counter() - started) * 1000),
                error_summary="未发现可解析的依赖清单，依赖检查未执行。",
                limitations=_unique(
                    [*self.base_limitations, *inventory.limitations]
                ),
            )

        lookup = self._provider.lookup(inventory.packages)
        findings = self._findings(inventory, lookup.matches)
        findings.extend(self._license_findings(inventory.packages))
        findings.sort(
            key=lambda item: (
                -SEVERITY_RANK.get(item.severity, 0),
                item.file_path or "",
                item.title,
            )
        )
        limit = min(context.max_findings, MAX_FINDINGS)
        if len(findings) > limit:
            inventory.limitations.append(
                f"依赖发现超过 {limit} 条上限，仅保留高风险结果。"
            )
            findings = findings[:limit]

        limitations = _unique(
            [
                *self.base_limitations,
                *inventory.limitations,
                *lookup.limitations,
            ]
        )
        severity_counts = Counter(item.severity for item in findings)
        vulnerability_count = sum(
            1 for item in findings if item.rule_id == "dep.vulnerability"
        )
        ecosystem_counts = Counter(
            package.ecosystem for package in inventory.packages
        )
        license_counts = Counter(
            package.license
            for package in inventory.packages
            if package.license
        )
        degraded = (
            inventory.truncated
            or any("无法解析" in item for item in inventory.limitations)
            or any("在线 OSV 查询失败" in item for item in lookup.limitations)
            or len(findings) >= limit
        )
        status = "partial" if degraded else "completed"
        profile = {
            "status": status,
            "manifests": inventory.manifests,
            "ecosystems": dict(ecosystem_counts),
            "packages": len(inventory.packages),
            "direct_packages": len(inventory.packages),
            "unpinned": inventory.unpinned,
            "vulnerabilities": vulnerability_count,
            "severity_counts": dict(severity_counts),
            "licenses": dict(license_counts),
            "deny_licenses": list(self._deny_licenses),
            "advisory_source": lookup.source,
            "advisory_generated_at": lookup.generated_at,
            "truncated": inventory.truncated,
            "generated_by": self.name,
            "limitations": limitations,
        }
        sbom = build_sbom(inventory.packages)
        return AnalyzerResult(
            tool_name=self.name,
            status=status,
            findings=findings,
            duration_ms=int((time.perf_counter() - started) * 1000),
            limitations=limitations,
            artifacts={
                "profile": profile,
                "raw_output": {
                    "profile": profile,
                    "sbom": sbom,
                    "vulnerabilities": [
                        match.to_dict() for match in lookup.matches
                    ],
                },
            },
        )

    def _findings(
        self,
        inventory: DependencyInventory,
        matches: list[VulnerabilityMatch],
    ) -> list[FindingDraft]:
        _ = inventory
        findings: list[FindingDraft] = []
        seen: set[tuple[tuple[str, str, str], str]] = set()
        for match in matches:
            package = match.package
            advisory = match.advisory
            key = (package.key, advisory.id)
            if key in seen:
                continue
            seen.add(key)
            location = package.manifest
            if package.line:
                location = f"{location}:{package.line}"
            fixed = advisory.fixed_versions[0] if advisory.fixed_versions else None
            title = (
                f"依赖 {package.name} {package.version} 存在已知漏洞"
                f"（{advisory.id}）"
            )
            findings.append(
                FindingDraft(
                    category="dependency",
                    severity=advisory.severity,
                    title=title[:300],
                    description=(
                        f"{advisory.summary or '该依赖版本存在已公开漏洞。'}"
                        f" 证据：{location} 中的 {package.name}=="
                        f"{package.version} 命中 {advisory.id}。"
                        + (
                            f" 修复版本：{fixed}。"
                            if fixed
                            else " 上游暂未提供修复版本。"
                        )
                    ),
                    file_path=package.manifest,
                    line_start=package.line,
                    line_end=package.line,
                    evidence=(
                        f"{package.name}=={package.version} "
                        f"({package.ecosystem}) -> {advisory.id}"
                    ),
                    confidence="high",
                    impact=(
                        "使用存在已知漏洞的依赖可能被直接利用，"
                        "影响范围取决于该依赖在运行时的用法。"
                    ),
                    recommended_action=(
                        f"升级 {package.name} 到 {fixed} 或更高版本，"
                        "并运行测试验证兼容性。"
                        if fixed
                        else f"关注 {package.name} 的上游修复，并评估临时缓解措施。"
                    ),
                    source_tool=self.name,
                    rule_id="dep.vulnerability",
                    fingerprint=build_fingerprint(
                        self.name,
                        "vulnerability",
                        package.ecosystem,
                        package.name.lower(),
                        package.version,
                        advisory.id,
                    ),
                    details={
                        "ecosystem": package.ecosystem,
                        "package": package.name,
                        "version": package.version,
                        "manifest": package.manifest,
                        "advisory_id": advisory.id,
                        "aliases": list(advisory.aliases),
                        "fixed_versions": list(advisory.fixed_versions),
                        "fixed_version": fixed,
                        "url": advisory.url,
                        "source": "osv",
                    },
                )
            )
        return findings

    def _license_findings(
        self, packages: list[DependencyPackage]
    ) -> list[FindingDraft]:
        if not self._deny_licenses:
            return []
        deny = set(self._deny_licenses)
        findings: list[FindingDraft] = []
        for package in packages:
            if not package.license:
                continue
            license_id = package.license.strip().lower()
            if license_id not in deny:
                continue
            findings.append(
                FindingDraft(
                    category="dependency",
                    severity="medium",
                    title=(
                        f"依赖 {package.name} 使用受限许可证"
                        f"（{package.license}）"
                    )[:300],
                    description=(
                        f"{package.manifest} 中的 {package.name}=="
                        f"{package.version} 使用 {package.license}，"
                        "命中项目禁止许可证策略。"
                    ),
                    file_path=package.manifest,
                    line_start=package.line,
                    line_end=package.line,
                    evidence=(
                        f"{package.name}=={package.version} "
                        f"license={package.license}"
                    ),
                    confidence="high",
                    impact="受限许可证可能与项目的分发或商业使用方式冲突。",
                    recommended_action=(
                        "替换该依赖、获取许可证豁免，或调整项目分发策略。"
                    ),
                    source_tool=self.name,
                    rule_id="dep.license",
                    fingerprint=build_fingerprint(
                        self.name,
                        "license",
                        package.ecosystem,
                        package.name.lower(),
                        package.version,
                        package.license,
                    ),
                    details={
                        "ecosystem": package.ecosystem,
                        "package": package.name,
                        "version": package.version,
                        "license": package.license,
                        "manifest": package.manifest,
                    },
                )
            )
        return findings


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result
