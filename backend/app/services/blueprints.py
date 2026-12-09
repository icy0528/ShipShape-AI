"""Deterministic architecture blueprint generation.

The blueprint is rule-based and evidence-aware. It deliberately does not
recommend every middleware: each suggestion carries conditions, costs,
alternatives and a status. No LLM is required, so the generated advice is
reproducible and clearly labeled.
"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.project import Project
from app.models.report import ArchitectureBlueprint
from app.models.scan import Finding, Scan
from app.schemas.project import ProjectProfile
from app.schemas.report import (
    ArchitectureBlueprintData,
    BlueprintContent,
    BlueprintLayer,
    BlueprintMiddleware,
    BlueprintStep,
)
from app.services.remediation import get_latest_plan

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def blueprint_to_data(row: ArchitectureBlueprint) -> ArchitectureBlueprintData:
    content = BlueprintContent.model_validate(row.blueprint or {})
    return ArchitectureBlueprintData(
        id=row.id,
        scan_id=row.scan_id,
        version=row.version,
        title=row.title,
        summary=row.summary,
        generator=row.generator,
        created_at=row.created_at,
        **content.model_dump(),
    )


async def get_latest_blueprint(
    session: AsyncSession, scan_id: uuid.UUID
) -> ArchitectureBlueprint | None:
    return await session.scalar(
        select(ArchitectureBlueprint)
        .where(ArchitectureBlueprint.scan_id == scan_id)
        .order_by(ArchitectureBlueprint.version.desc())
        .limit(1)
    )


async def ensure_blueprint(
    session: AsyncSession, scan_id: uuid.UUID
) -> ArchitectureBlueprint:
    existing = await get_latest_blueprint(session, scan_id)
    if existing is not None:
        return existing
    return await generate_blueprint(session, scan_id)


async def generate_blueprint(
    session: AsyncSession, scan_id: uuid.UUID
) -> ArchitectureBlueprint:
    scan = await session.get(Scan, scan_id)
    if scan is None:
        raise NotFoundError("扫描不存在。", code="scan_not_found")
    project = await session.get(Project, scan.project_id)
    if project is None:
        raise NotFoundError("项目不存在。", code="project_not_found")

    profile = ProjectProfile.model_validate(project.profile or {})
    findings = list(
        (
            await session.scalars(
                select(Finding)
                .where(Finding.scan_id == scan_id)
                .order_by(Finding.severity, Finding.file_path)
            )
        ).all()
    )
    plan = await get_latest_plan(session, scan_id)
    current = await session.scalar(
        select(func.max(ArchitectureBlueprint.version)).where(
            ArchitectureBlueprint.scan_id == scan_id
        )
    )
    version = int(current or 0) + 1
    content = _build_content(scan, profile, findings, plan)
    row = ArchitectureBlueprint(
        scan_id=scan_id,
        version=version,
        title=f"架构与整改蓝图 v{version}",
        summary=(
            f"基于 {profile.primary_language or '未知主语言'} 项目的静态画像、"
            f"{len(findings)} 条扫描发现与当前修复状态生成。"
            "建议均附带条件、成本与替代方案，不要求一次性引入全部中间件。"
        ),
        blueprint=content.model_dump(mode="json"),
        generator="deterministic_rules",
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


def _names(items: list) -> str:
    return "、".join(item.name for item in items) if items else "未识别"


def _open_findings(findings: list[Finding], categories: set[str]) -> list[Finding]:
    return [
        item
        for item in findings
        if item.status == "open" and item.category in categories
    ]


def _location(finding: Finding) -> str:
    if not finding.file_path:
        return "项目级"
    if finding.line_start:
        return f"{finding.file_path}:{finding.line_start}"
    return finding.file_path


def _build_content(
    scan: Scan,
    profile: ProjectProfile,
    findings: list[Finding],
    plan,
) -> BlueprintContent:
    open_items = [item for item in findings if item.status == "open"]
    security_open = _open_findings(findings, {"security"})
    reliability_open = _open_findings(findings, {"reliability"})
    credential_security = [
        item
        for item in security_open
        if any(
            token
            in f"{item.rule_id} {item.title} {item.description}".lower()
            for token in ("password", "secret", "token", "credential", "b105", "b106")
        )
    ]
    elevated_security = [
        item
        for item in security_open
        if item.severity in {"critical", "high", "medium"}
    ]
    high_open = [
        item for item in open_items if item.severity in {"critical", "high"}
    ]
    fixed_findings = [item for item in findings if item.status == "fixed"]
    has_db = bool(profile.databases)
    has_cache = bool(profile.caches)
    has_deploy = bool(profile.deployment)
    has_framework = bool(profile.frameworks)

    security_rules = sorted({item.rule_id for item in elevated_security})[:6]
    credential_rules = sorted({item.rule_id for item in credential_security})[:6]
    reliability_rules = sorted({item.rule_id for item in reliability_open})[:6]

    current_state = [
        f"主语言：{profile.primary_language or '未识别'}",
        f"框架/运行时：{_names(profile.frameworks)}",
        f"数据层：{_names(profile.databases)}",
        f"缓存：{_names(profile.caches)}",
        f"部署：{_names(profile.deployment)}",
        f"文件：{profile.file_stats.total_files} 个 / "
        f"{profile.file_stats.total_bytes} bytes",
        f"扫描状态：{scan.status}；开放发现 {len(open_items)} 条，"
        f"其中严重/高危 {len(high_open)} 条",
    ]
    if fixed_findings:
        current_state.append(f"已标记修复：{len(fixed_findings)} 条")

    target_state = [
        "入口、业务、数据与异步任务边界清晰，跨层依赖有明确规则。",
        "配置与密钥外部化，代码库不保存凭据；环境差异由配置而非分支处理。",
        "关键路径具备结构化日志、请求关联 ID、延迟/错误指标与告警。",
        "高风险路径有自动化测试与可回滚的发布方案。",
        "中间件按测量到的瓶颈引入，每项都有适用条件、成本与替代方案。",
    ]

    principles = [
        "先修复已验证的高风险问题，再谈架构扩展。",
        "不为未测量的流量提前引入复杂中间件。",
        "安全边界、数据所有权和故障恢复优先于框架潮流。",
        "所有结论保留证据来源与未验证项。",
    ]

    layers = [
        BlueprintLayer(
            name="接入层",
            responsibility="HTTP/API 入口、认证、输入校验、限流与请求追踪。",
            current_state=f"{_names(profile.frameworks)} 提供入口；认证与限流未从静态证据确认。",
            target_state="入口具备请求 ID、边界校验、明确的认证/授权与按需限流。",
            actions=[
                "为公网/多用户接口补充认证与授权检查。",
                "统一错误响应，不向客户端泄露堆栈或密钥。",
                "仅在存在公网滥用风险时启用限流。",
            ],
        ),
        BlueprintLayer(
            name="业务层",
            responsibility="领域逻辑、用例编排、事务边界与外部服务调用。",
            current_state="模块按当前项目结构组织；跨模块边界未做运行时验证。",
            target_state="用例与领域逻辑可独立测试，外部 I/O 有超时与失败策略。",
            actions=[
                "按用例拆分过长模块，避免入口层直接写业务逻辑。",
                "为外部调用设置超时与有限重试；不要默认无限重试。",
            ],
        ),
        BlueprintLayer(
            name="数据层",
            responsibility="关系数据库、缓存、迁移与连接生命周期。",
            current_state=f"数据库：{_names(profile.databases)}；缓存：{_names(profile.caches)}。",
            target_state="连接池/事务边界明确，迁移可回滚；缓存仅在测量后引入。",
            actions=[
                "确保数据库迁移与备份/回滚流程可执行。",
                "缓存必须说明失效策略与一致性代价。",
            ],
        ),
        BlueprintLayer(
            name="异步任务层",
            responsibility="后台扫描、长任务、重试与幂等。",
            current_state="扫描使用数据库队列与单进程 worker；适用于当前演示规模。",
            target_state="任务具备幂等、重试上限、可见状态与失败恢复。",
            actions=[
                "多副本前拆分 worker 或引入分布式队列。",
                "为长任务设置超时、取消与重试上限。",
            ],
        ),
        BlueprintLayer(
            name="交付层",
            responsibility="容器、配置、健康检查、日志与发布回滚。",
            current_state=f"部署证据：{_names(profile.deployment)}。",
            target_state="镜像非 root、配置外部化、健康检查与回滚路径明确。",
            actions=[
                "为服务增加 liveness/readiness 与启动依赖超时。",
                "发布前执行迁移、测试与最小冒烟检查。",
            ],
        ),
    ]

    middleware = _build_middleware(
        security_rules=security_rules,
        credential_rules=credential_rules,
        reliability_rules=reliability_rules,
        has_db=has_db,
        has_cache=has_cache,
        has_deploy=has_deploy,
        has_framework=has_framework,
    )

    steps = [
        BlueprintStep(
            order=1,
            title="先关闭当前可验证的高风险",
            description=(
                f"处理 {len(high_open)} 条严重/高危开放发现；优先使用已审批的"
                "结构化补丁，其余人工修复后重新扫描。"
            ),
            acceptance_criteria=[
                "目标发现不再出现在复扫结果中，或有人工接受记录。",
                "原始项目与隔离副本的差异可追溯。",
            ],
        ),
        BlueprintStep(
            order=2,
            title="验证修复而不是只生成补丁",
            description=(
                "对已应用的补丁运行 compileall、项目测试与目标规则复扫；"
                "失败不得标记为已修复。"
            ),
            depends_on=["先关闭当前可验证的高风险"],
            acceptance_criteria=[
                "所有验证命令通过，或失败项在报告中明确列出。",
                "原始项目文件保持只读，回滚路径可执行。",
            ],
        ),
        BlueprintStep(
            order=3,
            title="建立最小可观测性",
            description="接入请求 ID、脱敏日志与关键路径延迟/错误指标。",
            depends_on=["先关闭当前可验证的高风险"],
            acceptance_criteria=[
                "日志不包含密钥、令牌或完整请求体。",
                "存在一条可执行的告警/排查手册。",
            ],
        ),
        BlueprintStep(
            order=4,
            title="按条件评估中间件",
            description=(
                "只对报告中标记为 recommended/conditional 且触发条件成立的项"
                "写 ADR；不要求一次性引入 Redis、队列或限流。"
            ),
            depends_on=["建立最小可观测性"],
            acceptance_criteria=[
                "每项中间件有触发条件、成本、替代方案与回滚方式。",
                "没有仅因“最佳实践”而引入的组件。",
            ],
        ),
        BlueprintStep(
            order=5,
            title="固化运行与发布手册",
            description="记录迁移、备份、回滚、密钥轮换与事故处理步骤。",
            acceptance_criteria=[
                "新环境可按手册启动并通过健康检查。",
                "关键故障有明确负责人和回滚开关。",
            ],
        ),
    ]

    limitations = [
        "蓝图基于静态技术栈、扫描发现与当前修复状态，不包含运行时负载、容量或成本实测。",
        "中间件建议是条件性建议，不代表必须引入；需结合业务规模与团队运维能力。",
        "未覆盖依赖漏洞、许可证、云资源配置与真实生产流量。",
    ]
    if scan.ai_status != "completed":
        limitations.append(
            f"AI 审查状态为 {scan.ai_status}；模型结论缺失或不完整，未作为确定性证据。"
        )
    for item in profile.capability_limitations[:4]:
        if item not in limitations:
            limitations.append(item)

    risks = [
        "静态扫描可能误报/漏报；0 条发现不代表安全。",
        "未运行负载/故障注入，不能据此宣称高可用。",
        "自动补丁仅覆盖 Ruff F401；其他修复需人工验证。",
    ]
    if high_open:
        risks.insert(0, f"仍有 {len(high_open)} 条严重/高危开放发现未关闭。")
    if security_open:
        risks.append("存在开放安全发现；密钥/凭据类问题应优先轮换。")
    if plan is not None and plan.status == "manual_only":
        risks.append("当前计划没有可安全自动执行的动作，需要人工整改。")

    return BlueprintContent(
        current_state=current_state,
        target_state=target_state,
        principles=principles,
        layers=layers,
        middleware=middleware,
        steps=steps,
        acceptance_criteria=[
            "没有未解释的 critical/high 开放发现。",
            "所有应用的补丁有真实测试/复扫记录，失败项已列出。",
            "关键路径具备最小可观测性且日志已脱敏。",
            "每项中间件/架构变更都有条件、成本、替代方案与回滚说明。",
            "报告明确列出未验证项与能力边界，不宣称绝对安全。",
        ],
        risks=risks,
        limitations=limitations,
    )


def _build_middleware(
    *,
    security_rules: list[str],
    credential_rules: list[str],
    reliability_rules: list[str],
    has_db: bool,
    has_cache: bool,
    has_deploy: bool,
    has_framework: bool,
) -> list[BlueprintMiddleware]:
    security_evidence = [f"finding:{rule}" for rule in security_rules]
    credential_evidence = [f"finding:{rule}" for rule in credential_rules]
    reliability_evidence = [f"finding:{rule}" for rule in reliability_rules]
    observability_status = "recommended" if has_deploy or has_framework else "conditional"
    secrets_status = "recommended" if credential_rules else "conditional"
    rate_limit_status = "recommended" if security_rules else "conditional"
    pool_status = (
        "recommended"
        if has_db and reliability_rules
        else ("conditional" if has_db else "not_needed")
    )

    return [
        BlueprintMiddleware(
            key="observability",
            name="结构化日志 + 指标 + 请求 ID",
            category="observability",
            status=observability_status,
            rationale=(
                "静态扫描无法验证运行时故障可见性；当前项目已有可部署/框架证据，"
                "最小可观测性优先于增加业务中间件。"
            ),
            conditions=[
                "所有入口注入 request_id，并贯穿日志与错误响应。",
                "日志字段脱敏，禁止记录密码、令牌、完整请求体。",
                "定义关键路径延迟、错误率与任务积压指标。",
            ],
            alternatives=[
                "先使用结构化日志 + 告警，再评估托管 APM。",
                "云平台自带监控仅在满足数据合规时使用。",
            ],
            cost="低：日志/指标存储与少量埋点；主要是持续运维成本。",
            priority="high",
            evidence=["deployment evidence" if has_deploy else "framework evidence"]
            + security_evidence[:2],
        ),
        BlueprintMiddleware(
            key="secrets",
            name="密钥与配置管理",
            category="security",
            status=secrets_status,
            rationale=(
                "检测到凭据/密钥类开放发现；隐藏日志不能替代迁移与轮换。"
                if credential_rules
                else "当前未确认存在硬编码凭据，但只要项目读取配置，就应保留密钥管理方案。"
            ),
            conditions=[
                "把硬编码凭据迁移到环境变量或密钥管理服务。",
                "已暴露的凭据必须轮换，不能只从代码中删除。",
                "不同环境使用独立密钥，并限制读取权限。",
            ],
            alternatives=[
                "环境变量 + 平台 Secret（小规模首选）。",
                "Vault/云 Secret Manager（多环境、审计要求高时）。",
            ],
            cost="中：接入、轮换流程与权限治理。",
            priority="high" if credential_evidence else "medium",
            evidence=credential_evidence or ["no confirmed secret finding"],
        ),
        BlueprintMiddleware(
            key="rate_limit",
            name="API 限流与滥用防护",
            category="rate_limit",
            status=rate_limit_status,
            rationale=(
                "存在中危及以上开放安全发现；在公网或多用户场景下，入口缺少限流会放大滥用风险。"
                if security_rules
                else "是否限流取决于暴露面与流量；不能仅凭框架存在就认定需要。"
            ),
            conditions=[
                "接口对公网、多租户或高成本操作开放。",
                "已经观测到滥用、爬取或突发流量。",
                "限流键、阈值与 429 行为有明确设计。",
            ],
            alternatives=[
                "网关/WAF 层限流，应用只保留关键业务配额。",
                "令牌桶 + Redis 仅在多实例共享配额时引入。",
            ],
            cost="低-中：网关配置或应用中间件；需监控误伤。",
            priority="high" if security_rules else "medium",
            evidence=security_evidence or ["no public exposure evidence"],
        ),
        BlueprintMiddleware(
            key="auth",
            name="认证与授权边界",
            category="security",
            status="conditional",
            rationale="仓库静态内容无法证明实际认证/授权质量；先确认是否存在用户、多租户或管理接口。",
            conditions=[
                "存在登录、管理后台、多租户或对象级数据访问。",
                "每个敏感操作有服务端授权检查，而非只靠前端隐藏。",
            ],
            alternatives=[
                "成熟 OIDC 提供商 + 服务端会话/令牌校验。",
                "网关统一认证 + 应用内对象级授权。",
            ],
            cost="高：身份模型、会话、权限与审计。",
            priority="medium",
            evidence=["static evidence only"],
        ),
        BlueprintMiddleware(
            key="redis_cache",
            name="Redis / 分布式缓存",
            category="cache",
            status="conditional" if (has_db or has_cache) else "not_needed",
            rationale=(
                "缓存不是正确性组件；只有测量到读压力或跨实例共享需求时才引入。"
                if (has_db or has_cache)
                else "未识别数据层/缓存需求，当前不推荐引入。"
            ),
            conditions=[
                "存在可测量热点读、重复计算或跨实例共享需求。",
                "能定义失效、穿透、雪崩与一致性策略。",
                "缓存故障不会破坏核心写入一致性。",
            ],
            alternatives=[
                "本地进程缓存（单实例、可容忍短暂不一致）。",
                "物化视图/数据库索引（读放大来自查询而非远程调用）。",
            ],
            cost="中：运维、失效策略与观测；高可用 Redis 成本更高。",
            priority="low",
            evidence=["database/cache profile evidence"],
        ),
        BlueprintMiddleware(
            key="connection_pool",
            name="数据库连接池与超时",
            category="database",
            status=pool_status,
            rationale=(
                "项目使用数据库且存在可靠性发现；连接生命周期与超时应有明确配置。"
                if has_db and reliability_rules
                else "数据层存在，但连接池参数需结合数据库上限与并发实测。"
            ),
            conditions=[
                "连接池上限小于数据库最大连接数，并留出运维余量。",
                "查询、事务与连接获取都有超时。",
                "连接泄漏有监控与回收策略。",
            ],
            alternatives=[
                "应用连接池（当前规模常用）。",
                "数据库代理/托管连接池（多语言、多服务时）。",
            ],
            cost="低：配置与监控；错误参数可能引发排队。",
            priority="medium" if has_db else "low",
            evidence=reliability_evidence or ["database profile evidence"],
        ),
        BlueprintMiddleware(
            key="task_queue",
            name="异步任务队列",
            category="queue",
            status="conditional",
            rationale="当前扫描使用数据库队列；只有在任务时长、吞吐或重试要求超出当前方案时才引入消息队列。",
            conditions=[
                "任务执行时间接近/超过 HTTP 请求预算。",
                "需要跨进程重试、死信、优先级或水平扩展。",
                "任务具备幂等键与重复执行保护。",
            ],
            alternatives=[
                "保留数据库队列（当前方案，运维成本最低）。",
                "Redis/Celery 或云队列（需要多 worker 时）。",
            ],
            cost="高：消息可靠性、重复消费、监控与部署复杂度。",
            priority="medium",
            evidence=["current database queue", *reliability_evidence[:2]],
        ),
        BlueprintMiddleware(
            key="retry_circuit_breaker",
            name="重试与熔断",
            category="resilience",
            status="conditional",
            rationale="没有外部依赖调用证据时不建议默认套用熔断；错误重试可能放大故障。",
            conditions=[
                "存在外部 HTTP/数据库/第三方服务调用。",
                "重试仅用于幂等操作，并有次数上限与退避。",
                "熔断/降级有业务可接受的行为。",
            ],
            alternatives=[
                "仅设置超时 + 有限重试（优先）。",
                "网关/服务网格统一熔断（多服务时）。",
            ],
            cost="低-中：需要故障演练与指标。",
            priority="low",
            evidence=["no external dependency evidence"],
        ),
        BlueprintMiddleware(
            key="deployment_health",
            name="健康检查与优雅停机",
            category="deployment",
            status="recommended" if has_deploy else "not_needed",
            rationale=(
                "存在容器/Compose 证据；健康检查和优雅停机能降低发布与重启风险。"
                if has_deploy
                else "未识别容器化部署；先确认实际交付方式。"
            ),
            conditions=[
                "liveness 不依赖数据库，readiness 检查关键依赖。",
                "停机时停止接新请求并等待在途任务完成/超时。",
                "迁移失败不会让旧副本静默继续提供错误服务。",
            ],
            alternatives=[
                "平台探针 + 启动脚本（简单）。",
                "编排系统滚动发布/回滚（多副本时）。",
            ],
            cost="低：配置与演练。",
            priority="medium",
            evidence=["deployment profile evidence"] if has_deploy else [],
        ),
    ]


__all__ = [
    "blueprint_to_data",
    "ensure_blueprint",
    "generate_blueprint",
    "get_latest_blueprint",
]
