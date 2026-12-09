"""Static, honest description of what this deployment can do today."""

from __future__ import annotations

from app.core.config import Settings
from app.schemas.system import Capability, RoadmapPhase, SystemInfo

CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        key="health",
        label="健康检查与依赖探测",
        status="available",
        phase="Phase 1",
        description="存活与就绪探针，真实查询 PostgreSQL 并报告 Alembic 版本。",
    ),
    Capability(
        key="system_info",
        label="运行信息与能力清单",
        status="available",
        phase="Phase 1",
        description="通过 /api/v1/system/info 暴露版本、环境、AI 配置状态与阶段边界。",
    ),
    Capability(
        key="zip_import",
        label="ZIP 项目导入",
        status="available",
        phase="Phase 2",
        description="流式接收、安全校验与隔离解压，保留原始项目版本并记录文件统计。",
    ),
    Capability(
        key="stack_detection",
        label="技术栈识别",
        status="available",
        phase="Phase 2",
        description="基于清单、依赖、配置与源码特征输出语言/框架/数据库/部署证据与置信度。",
    ),
    Capability(
        key="deterministic_scan",
        label="确定性扫描与统一风险模型",
        status="available",
        phase="Phase 3",
        description="Bandit/Ruff 真实静态扫描、后台队列、Analyzer 覆盖与 Finding 查询。",
    ),
    Capability(
        key="multi_agent",
        label="LangGraph 多 Agent 审查",
        status="available",
        phase="Phase 4",
        description="安全、架构、可靠性与部署 Agent、持久化工作流、风险归并、修复计划与 SSE 事件。",
    ),
    Capability(
        key="approval_and_patch",
        label="审批、隔离执行与验证",
        status="available",
        phase="Phase 5",
        description="策略门、审批中断/恢复、隔离副本补丁、固定测试命令、复扫与审计。",
    ),
    Capability(
        key="report",
        label="架构蓝图与审查报告",
        status="available",
        phase="Phase 6",
        description="条件性中间件建议、实施顺序、Markdown/JSON 导出与修复前后差异。",
    ),
    Capability(
        key="production_hardening",
        label="生产化加固与恢复",
        status="available",
        phase="Phase 7",
        description="安全响应头、生产配置校验、工作区清理、恢复测试与端到端验收。",
    ),
)

LIMITATIONS: tuple[str, ...] = (
    "确定性扫描仅对 Python 运行 Bandit/Ruff；未覆盖 JavaScript/TypeScript 深度扫描。",
    "未接入依赖漏洞数据库（OSV 等），不检查依赖版本、许可证或供应链风险。",
    "AI Agent 仅在配置 provider/model/API Key 后调用真实模型；未配置时记录为 skipped，不伪造分析。",
    "AI 推断发现的可信度最高为 medium、严重度最高为 medium，必须人工复核。",
    "静态扫描与模型分析都不执行项目代码，也不验证运行时行为或实际可利用性。",
    "Semgrep/OSV 适配器未接入；工具缺失时会明确显示 skipped。",
    "尚未实现用户系统，仅适用于可信的本地或受保护演示环境。",
    "自动补丁目前仅支持单行未使用导入（Ruff F401）；其他问题只生成人工建议。",
    "执行器使用隔离文件副本、固定命令和资源限制，但不是完整容器沙箱；出站网络未强制禁用。",
    "测试命令只支持 Python pytest/compileall；依赖安装与 JS 测试不会自动运行。",
    "审批为单用户演示模式，无真实身份系统；不得暴露公网。",
    "扫描在单进程 worker 中执行，单后端副本假设；多副本部署需拆分或禁用 worker。",
    "架构蓝图基于静态画像与扫描结果，不包含负载/成本实测；中间件建议均为条件性建议。",
    "报告不构成安全认证或上线许可；未验证项与剩余风险必须人工确认。",
)

ROADMAP: tuple[RoadmapPhase, ...] = (
    RoadmapPhase(phase="Phase 0", title="仓库检查与实施计划", status="completed"),
    RoadmapPhase(phase="Phase 1", title="最小可运行骨架", status="completed"),
    RoadmapPhase(phase="Phase 2", title="项目导入与技术栈识别", status="completed"),
    RoadmapPhase(phase="Phase 3", title="确定性扫描与风险模型", status="completed"),
    RoadmapPhase(phase="Phase 4", title="LangGraph 多 Agent 工作流", status="completed"),
    RoadmapPhase(phase="Phase 5", title="审批、隔离执行与验证", status="completed"),
    RoadmapPhase(phase="Phase 6", title="架构蓝图与最终报告", status="completed"),
    RoadmapPhase(phase="Phase 7", title="完整测试与部署", status="completed"),
)


def build_system_info(settings: Settings) -> SystemInfo:
    return SystemInfo(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env.value,
        phase=settings.app_phase,
        api_prefix=settings.api_v1_prefix,
        database_driver=settings.database_driver,
        ai_analysis_enabled=settings.llm_configured,
        llm_provider=settings.llm_provider,
        llm_model=settings.llm_model,
        capabilities=list(CAPABILITIES),
        limitations=list(LIMITATIONS),
        roadmap=list(ROADMAP),
    )
