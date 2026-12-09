"""Report aggregation, risk diff and Markdown rendering (Phase 6)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.scan import Scan, ScanStatus
from app.schemas.project import ProjectProfile
from app.schemas.report import (
    DiffFinding,
    RemainingRisk,
    ReportData,
    ReportProject,
    ReportScan,
    ReportScope,
    RiskDiff,
    UnverifiedItem,
)
from app.schemas.scan import FindingItem, ScanDetail
from app.services.blueprints import blueprint_to_data, ensure_blueprint
from app.services.scan_service import ScanService

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
SEVERITY_NAMES = ("critical", "high", "medium", "low", "info")


class ReportService:
    def __init__(self, session: AsyncSession, max_findings: int = 300) -> None:
        self._session = session
        self._max_findings = max_findings

    async def build(self, scan_id: uuid.UUID) -> ReportData:
        scan_service = ScanService(self._session)
        detail = await scan_service.get_detail(scan_id)
        scan = await scan_service.get_scan(scan_id)
        project = await self._session.get(Project, scan.project_id)
        if project is None:
            raise RuntimeError("project disappeared")
        profile = ProjectProfile.model_validate(project.profile or {})
        findings = await scan_service.list_findings(
            scan_id,
            severity=None,
            category=None,
            status=None,
            limit=self._max_findings,
            offset=0,
        )
        blueprint = await ensure_blueprint(self._session, scan_id)
        previous = await self._previous_completed(scan)
        previous_findings = (
            await scan_service.list_findings(
                previous.id,
                severity=None,
                category=None,
                status=None,
                limit=self._max_findings,
                offset=0,
            )
            if previous is not None
            else None
        )
        diff = compute_diff(
            findings.items,
            previous_findings.items if previous_findings else [],
            previous,
        )
        remaining = _remaining_risks(findings.items, detail)
        unverified = _unverified(detail, profile)
        limitations = _limitations(profile, detail)

        return ReportData(
            generated_at=datetime.now(UTC),
            project=_project_data(project, profile),
            scan=_scan_data(detail),
            scope=ReportScope(
                tools=[run.tool_name for run in detail.analyzer_runs] or ["none"],
                languages=[item.name for item in profile.languages],
                frameworks=[item.name for item in profile.frameworks],
                analysis_modes=[
                    "确定性静态规则（Bandit/Ruff）",
                    "AI 多 Agent（仅在配置模型时）",
                    "隔离副本补丁与命令验证（仅审批后）",
                ],
                limitations=limitations,
            ),
            analyzer_runs=detail.analyzer_runs,
            agent_runs=detail.agent_runs,
            findings=findings.items,
            severity_counts=findings.severity_counts,
            category_counts=findings.category_counts,
            approvals=detail.approvals,
            patches=detail.patches,
            verification=detail.verification,
            remediation_plan=detail.remediation_plan,
            blueprint=blueprint_to_data(blueprint),
            diff=diff,
            remaining_risks=remaining,
            unverified=unverified,
            limitations=limitations,
            conclusion=(
                "本报告只覆盖实际执行的静态规则、可选的模型审查和已记录的验证命令。"
                "它不是安全认证，也不代表项目可以上线；未验证项和剩余风险必须由人工确认。"
            ),
        )

    async def compare(
        self, *, current_scan_id: uuid.UUID, against_scan_id: uuid.UUID
    ) -> RiskDiff:
        scan_service = ScanService(self._session)
        current = await scan_service.get_scan(current_scan_id)
        previous = await scan_service.get_scan(against_scan_id)
        if current.project_id != previous.project_id:
            raise ValueError("scans belong to different projects")
        current_findings = await scan_service.list_findings(
            current_scan_id,
            severity=None,
            category=None,
            status=None,
            limit=self._max_findings,
            offset=0,
        )
        previous_findings = await scan_service.list_findings(
            against_scan_id,
            severity=None,
            category=None,
            status=None,
            limit=self._max_findings,
            offset=0,
        )
        return compute_diff(
            current_findings.items, previous_findings.items, previous
        )

    async def _previous_completed(self, scan: Scan) -> Scan | None:
        return await self._session.scalar(
            select(Scan)
            .where(
                Scan.project_id == scan.project_id,
                Scan.id != scan.id,
                Scan.status == ScanStatus.completed.value,
                Scan.created_at < scan.created_at,
            )
            .order_by(Scan.created_at.desc())
            .limit(1)
        )


def _project_data(project: Project, profile: ProjectProfile) -> ReportProject:
    technologies: list[str] = []
    for group in (
        profile.languages,
        profile.frameworks,
        profile.databases,
        profile.caches,
        profile.deployment,
    ):
        for item in group:
            if item.name not in technologies:
                technologies.append(item.name)
    return ReportProject(
        id=project.id,
        name=project.name,
        primary_language=profile.primary_language,
        top_technologies=technologies[:6],
        file_count=profile.file_stats.total_files,
        total_bytes=profile.file_stats.total_bytes,
    )


def _scan_data(detail: ScanDetail) -> ReportScan:
    return ReportScan(
        id=detail.id,
        status=detail.status,
        current_stage=detail.current_stage,
        progress=detail.progress,
        ai_status=detail.ai_status,
        ai_error=detail.ai_error,
        error_summary=detail.error_summary,
        created_at=detail.created_at,
        started_at=detail.started_at,
        finished_at=detail.finished_at,
        total_findings=detail.total_findings,
        severity_counts=detail.severity_counts,
    )


def _key(item: FindingItem) -> tuple:
    return (
        item.source_tool,
        item.rule_id,
        item.file_path,
        item.line_start,
        item.title,
    )


def _diff_item(item: FindingItem) -> DiffFinding:
    return DiffFinding(
        rule_id=item.rule_id,
        title=item.title,
        severity=item.severity,
        category=item.category,
        file_path=item.file_path,
        line_start=item.line_start,
        source_tool=item.source_tool,
        status=item.status,
    )


def compute_diff(
    current: list[FindingItem],
    previous: list[FindingItem],
    previous_scan: Scan | None,
) -> RiskDiff:
    current_by_key = {_key(item): item for item in current}
    previous_by_key = {_key(item): item for item in previous}
    new = [item for key, item in current_by_key.items() if key not in previous_by_key]
    fixed = [
        item
        for key, item in current_by_key.items()
        if item.status == "fixed"
        and previous_by_key.get(key) is not None
        and previous_by_key[key].status != "fixed"
    ]
    still_open = [
        item
        for key, item in current_by_key.items()
        if item.status == "open" and key in previous_by_key
    ]
    no_longer = [
        item
        for key, item in previous_by_key.items()
        if item.status == "open" and key not in current_by_key
    ]
    current_counts = _counts(current)
    previous_counts = _counts(previous)
    delta = {
        severity: current_counts.get(severity, 0) - previous_counts.get(severity, 0)
        for severity in SEVERITY_NAMES
    }

    if previous_scan is None:
        note = "这是该项目首份可比较的完成扫描，暂无上一版本差异。"
    else:
        note = (
            "差异仅表示两次静态扫描的呈现变化；工具失败、规则变化或未扫描文件"
            "都可能导致“不再出现”，不能单独视为修复。"
        )
    return RiskDiff(
        previous_scan_id=previous_scan.id if previous_scan else None,
        previous_scan_created_at=previous_scan.created_at if previous_scan else None,
        new_findings=[_diff_item(item) for item in new[:100]],
        fixed_findings=[_diff_item(item) for item in fixed[:100]],
        no_longer_detected=[_diff_item(item) for item in no_longer[:100]],
        still_open=[_diff_item(item) for item in still_open[:100]],
        severity_delta=delta,
        note=note,
    )


def _counts(items: list[FindingItem]) -> dict[str, int]:
    counts = {severity: 0 for severity in SEVERITY_NAMES}
    for item in items:
        counts[item.severity] = counts.get(item.severity, 0) + 1
    return counts


def _location(item: FindingItem) -> str | None:
    if not item.file_path:
        return None
    if item.line_start:
        return f"{item.file_path}:{item.line_start}"
    return item.file_path


def _remaining_risks(
    findings: list[FindingItem], detail: ScanDetail
) -> list[RemainingRisk]:
    risks: list[RemainingRisk] = []
    for item in sorted(
        [finding for finding in findings if finding.status == "open"],
        key=lambda finding: (
            SEVERITY_RANK.get(finding.severity, 99),
            finding.title,
        ),
    )[:50]:
        risks.append(
            RemainingRisk(
                severity=item.severity,
                title=item.title,
                reason=(
                    "模型推断，需人工复核。"
                    if item.evidence_kind == "inferred"
                    else "仍处于开放状态。"
                ),
                location=_location(item),
            )
        )
    for approval in detail.approvals:
        if approval.status == "pending":
            risks.append(
                RemainingRisk(
                    severity="medium",
                    title=f"待审批：{approval.action_title}",
                    reason="修复动作尚未批准，未执行。",
                )
            )
    for patch in detail.patches:
        if patch.verification_status == "failed":
            risks.append(
                RemainingRisk(
                    severity="high",
                    title=patch.patch_summary,
                    reason="补丁验证失败，不能视为已修复。",
                )
            )
    return risks


def _unverified(detail: ScanDetail, profile: ProjectProfile) -> list[UnverifiedItem]:
    items: list[UnverifiedItem] = []

    def add(area: str, detail_text: str, impact: str) -> None:
        if not any(item.area == area and item.detail == detail_text for item in items):
            items.append(
                UnverifiedItem(area=area, detail=detail_text, impact=impact)
            )

    for run in detail.analyzer_runs:
        if run.status in {"skipped", "failed", "partial"}:
            add(
                f"分析器 {run.tool_name}",
                run.error_summary or f"状态为 {run.status}",
                "该工具覆盖范围内的问题可能未发现。",
            )
    if detail.ai_status in {"disabled", "partial", "failed"}:
        add(
            "AI 多 Agent",
            f"状态为 {detail.ai_status}",
            "架构/安全/可靠性/部署的模型视角不完整或未执行。",
        )
    skipped_agents = [
        run.agent_name for run in detail.agent_runs if run.status == "skipped"
    ]
    if skipped_agents:
        add(
            "Agent 覆盖",
            f"未执行的 Agent：{', '.join(skipped_agents)}。",
            "对应维度的模型审查缺失，但不影响确定性工具结果。",
        )
    for run in detail.agent_runs:
        if run.status == "failed":
            add(
                f"Agent {run.agent_name}",
                run.error_summary or "Agent 执行失败。",
                "对应维度的模型审查缺失。",
            )
    if not any(
        run.command_name == "pytest" for run in detail.verification
    ):
        add(
            "项目测试",
            "未记录 pytest 验证；可能没有测试或未执行。",
            "补丁无法通过项目测试证明行为未回归。",
        )
    for patch in detail.patches:
        if patch.verification_status != "verified":
            add(
                "补丁验证",
                f"{patch.patch_summary}：{patch.verification_status}",
                "不能把该补丁当作已验证修复。",
            )
    if detail.remediation_plan is not None:
        manual = [
            action
            for action in detail.remediation_plan.actions
            if action.patch is None
        ]
        if manual:
            add(
                "人工整改",
                f"{len(manual)} 个计划动作没有安全自动补丁。",
                "需要人工修改与重新扫描。",
            )
    add(
        "运行时与部署",
        "未执行负载、故障注入或生产配置验证。",
        "无法据此证明高可用、性能或部署正确性。",
    )
    if profile.capability_limitations:
        add(
            "静态分析范围",
            "；".join(profile.capability_limitations[:3]),
            "覆盖范围有限，0 条发现不代表安全。",
        )
    return items


def _limitations(profile: ProjectProfile, detail: ScanDetail) -> list[str]:
    limitations = [
        "静态扫描不等于运行时验证；未执行负载、故障注入或生产部署检查。",
        "未接入依赖漏洞数据库、许可证与供应链审计。",
        "模型推断不是确定性证据；AI 未配置时相关 Agent 为 skipped。",
        "自动补丁仅覆盖 Ruff F401 单行未使用导入，其他问题为人工建议。",
        "执行器使用文件副本与固定命令，但不是完整容器沙箱。",
    ]
    for item in profile.capability_limitations:
        if item not in limitations:
            limitations.append(item)
    if detail.ai_status != "completed":
        limitations.append(f"本次 AI 审查状态：{detail.ai_status}。")
    return limitations


def _md_cell(value: object) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", "<br>").strip()


def _join(items: list[str]) -> str:
    return "；".join(items) if items else "—"


def render_markdown(report: ReportData) -> str:
    """Render a deterministic, human-readable report without absolute claims."""

    lines = [
        "# ShipShape AI 审查报告",
        "",
        f"- 项目：{report.project.name}",
        f"- 扫描：`{report.scan.id}`",
        f"- 生成时间：{report.generated_at.isoformat()}",
        f"- 扫描状态：{report.scan.status} / AI：{report.scan.ai_status}",
        "",
        f"> {report.conclusion}",
        "",
        "## 1. 范围",
        "",
        f"- 主语言：{report.project.primary_language or '未识别'}",
        f"- 技术栈：{', '.join(report.project.top_technologies) or '未识别'}",
        f"- 工具：{', '.join(report.scope.tools)}",
        f"- 分析模式：{_join(report.scope.analysis_modes)}",
        "",
        "## 2. 风险摘要",
        "",
        "| 严重度 | 数量 |",
        "| --- | ---: |",
    ]
    for severity in SEVERITY_NAMES:
        lines.append(
            f"| {severity} | {report.severity_counts.get(severity, 0)} |"
        )
    lines.extend(
        [
            "",
            f"共 {report.scan.total_findings} 条发现。",
            "",
            "## 3. 修复前后差异",
            "",
        ]
    )
    diff = report.diff
    if diff is None or diff.previous_scan_id is None:
        lines.append("暂无上一份完成扫描，无法生成差异。")
    else:
        lines.extend(
            [
                f"上一扫描：`{diff.previous_scan_id}`",
                f"新增：{len(diff.new_findings)}；已验证修复：{len(diff.fixed_findings)}；"
                f"不再出现：{len(diff.no_longer_detected)}；仍开放：{len(diff.still_open)}。",
                "",
                diff.note,
            ]
        )
    lines.extend(["", "## 4. 剩余风险与未验证项", "", "### 剩余风险", ""])
    if report.remaining_risks:
        lines.extend(
            f"- [{item.severity}] {item.title}"
            + (f"（{item.location}）" if item.location else "")
            + f"：{item.reason}"
            for item in report.remaining_risks
        )
    else:
        lines.append("未记录开放风险；这不代表项目安全。")
    lines.extend(["", "### 未验证项", ""])
    if report.unverified:
        lines.extend(
            f"- **{item.area}**：{item.detail} 影响：{item.impact}"
            for item in report.unverified
        )
    else:
        lines.append("未记录额外未验证项。")

    lines.extend(
        [
            "",
            "## 5. 发现明细",
            "",
            "| 严重度 | 标题 | 位置 | 来源 | 状态 |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for item in report.findings:
        location = _location(item) or "项目级"
        lines.append(
            f"| {item.severity} | {_md_cell(item.title)} | {_md_cell(location)} | "
            f"{_md_cell(item.source_tool)} / {_md_cell(item.rule_id)} | {item.status} |"
        )
    if not report.findings:
        lines.append("| — | 未发现 | — | — | — |")

    lines.extend(["", "## 6. 审批、补丁与验证", ""])
    if report.approvals:
        lines.extend(
            f"- 审批 {item.action_title}：{item.status}"
            + (f"（{item.decided_by}）" if item.decided_by else "")
            for item in report.approvals
        )
    else:
        lines.append("- 无审批记录。")
    if report.patches:
        lines.extend(
            f"- 补丁 {item.patch_summary}：{item.execution_status} / "
            f"{item.verification_status}；文件：{', '.join(item.changed_files) or '—'}"
            for item in report.patches
        )
    else:
        lines.append("- 无补丁记录。")
    if report.verification:
        lines.extend(
            f"- 验证 {item.command_name}：{item.status}（exit={item.exit_code}）"
            for item in report.verification
        )
    else:
        lines.append("- 无验证记录。")

    lines.extend(["", "## 7. 架构蓝图", ""])
    blueprint = report.blueprint
    if blueprint is None:
        lines.append("尚无蓝图。")
    else:
        lines.extend(
            [
                f"### {blueprint.title}",
                "",
                blueprint.summary,
                "",
                "**当前状态**",
                "",
                *[f"- {item}" for item in blueprint.current_state],
                "",
                "**目标状态**",
                "",
                *[f"- {item}" for item in blueprint.target_state],
                "",
                "### 条件性中间件建议",
                "",
                "| 建议 | 状态 | 优先级 | 条件 | 成本 | 替代方案 |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for item in blueprint.middleware:
            lines.append(
                f"| {_md_cell(item.name)} | {item.status} | {item.priority} | "
                f"{_md_cell(_join(item.conditions))} | {_md_cell(item.cost)} | "
                f"{_md_cell(_join(item.alternatives))} |"
            )
        lines.extend(["", "### 实施顺序", ""])
        for step in blueprint.steps:
            lines.append(
                f"{step.order}. **{step.title}**：{step.description} "
                f"验收：{_join(step.acceptance_criteria)}"
            )
        lines.extend(["", "### 蓝图限制", ""])
        lines.extend(f"- {item}" for item in blueprint.limitations)

    lines.extend(["", "## 8. 能力限制", ""])
    lines.extend(f"- {item}" for item in report.limitations)
    lines.extend(
        [
            "",
            "## 9. 结论",
            "",
            report.conclusion,
            "",
            "---",
            "由 ShipShape AI Phase 6 生成；所有工具状态与验证结果以实际记录为准。",
            "",
        ]
    )
    return "\n".join(lines)
