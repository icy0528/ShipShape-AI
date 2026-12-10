"""Rule catalog for deterministic structural checks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    title: str
    category: str
    severity: str
    confidence: str
    description: str
    impact: str
    recommended_action: str
    limitation: str


RULES: dict[str, RuleDefinition] = {
    "arch.layer.controller_to_repository": RuleDefinition(
        rule_id="arch.layer.controller_to_repository",
        title="入口层直接依赖数据访问层",
        category="architecture",
        severity="medium",
        confidence="medium",
        description=(
            "入口层（Controller/API/Route）直接依赖了数据访问层，"
            "跳过了业务服务层。"
        ),
        impact=(
            "业务规则容易散落在入口层，事务、校验和复用会变得困难；"
            "具体影响仍需结合业务上下文确认。"
        ),
        recommended_action=(
            "把业务编排下沉到 Service，由 Service 访问 Repository；"
            "入口层只负责参数校验和响应转换。"
        ),
        limitation="基于静态导入/字段类型推断，未做运行时类型解析。",
    ),
    "arch.layer.repository_to_service": RuleDefinition(
        rule_id="arch.layer.repository_to_service",
        title="数据访问层反向依赖业务层",
        category="architecture",
        severity="medium",
        confidence="medium",
        description="数据访问层反向依赖了业务服务层，违反了常见的分层依赖方向。",
        impact=(
            "数据层与业务层耦合，替换存储或单测数据层时会被业务逻辑拖累；"
            "也可能形成循环依赖。"
        ),
        recommended_action="把共享逻辑上移到 Service，或抽出独立的领域组件。",
        limitation="基于静态导入/字段类型推断，未做运行时类型解析。",
    ),
    "arch.cycle.module": RuleDefinition(
        rule_id="arch.cycle.module",
        title="模块存在循环依赖",
        category="architecture",
        severity="medium",
        confidence="high",
        description="两个或多个模块互相依赖，形成循环引用。",
        impact=(
            "模块无法独立理解、测试或替换；初始化顺序和导入副作用容易出问题。"
        ),
        recommended_action=(
            "找到环中真正的共同职责，抽到更低层的模块，或改为依赖接口。"
        ),
        limitation="只分析项目内静态导入，不包含运行时动态导入。",
    ),
    "arch.cycle.package": RuleDefinition(
        rule_id="arch.cycle.package",
        title="包之间存在循环依赖",
        category="architecture",
        severity="medium",
        confidence="high",
        description="两个或多个 Java 包互相引用，形成包级循环依赖。",
        impact="包边界失效，编译顺序、测试隔离和后续拆分都会受影响。",
        recommended_action="把共享类型下沉到更稳定的包，或引入接口打断环。",
        limitation="基于 import 语句构建包图，未做通配符导入与继承推导。",
    ),
    "arch.layer.forbidden_dependency": RuleDefinition(
        rule_id="arch.layer.forbidden_dependency",
        title="依赖方向违反项目架构约定",
        category="architecture",
        severity="medium",
        confidence="medium",
        description="项目内两个模块存在依赖，该依赖方向已被项目架构约定禁止。",
        impact=(
            "约定被突破后，层的边界会逐渐失效，修改一处可能牵连多个层；"
            "具体影响仍需结合业务上下文确认。"
        ),
        recommended_action=(
            "确认该依赖是否必要；如必要，把共享逻辑下沉到更稳定的层，"
            "或改为依赖接口，再由上层编排。"
        ),
        limitation=(
            "按项目确认的层前缀和禁止依赖判定；未被前缀匹配的模块不参与越层判定。"
        ),
    ),
    "dup.block": RuleDefinition(
        rule_id="dup.block",
        title="发现重复代码块",
        category="maintainability",
        severity="low",
        confidence="high",
        description="两处代码在去除注释和空白后完全一致。",
        impact=(
            "修改时需要同步多处，容易漏改；也可能说明缺少可复用函数。"
        ),
        recommended_action="确认两处是否表达同一业务规则，再抽取公共函数或组件。",
        limitation="只识别完全重复，不做语义相似度判断；生成代码可能误报。",
    ),
    "dead.function.suspected": RuleDefinition(
        rule_id="dead.function.suspected",
        title="疑似未使用的函数",
        category="maintainability",
        severity="info",
        confidence="low",
        description="静态引用中未发现该函数的调用方，可能已废弃或仅供外部使用。",
        impact="未使用代码会增加维护和阅读成本，但删除前必须确认外部调用。",
        recommended_action=(
            "确认是否被框架回调、动态调用或外部模块使用；确认废弃后再删除。"
        ),
        limitation=(
            "只做名称级引用统计，动态调用、字符串回调、反射和框架注册可能漏判。"
        ),
    ),
}


FORBIDDEN_LAYER_EDGES: dict[tuple[str, str], str] = {
    ("controller", "repository"): "arch.layer.controller_to_repository",
    ("repository", "service"): "arch.layer.repository_to_service",
}

CONTROLLER_SEGMENTS = frozenset(
    {
        "api",
        "apis",
        "route",
        "routes",
        "router",
        "routers",
        "controller",
        "controllers",
        "view",
        "views",
        "endpoint",
        "endpoints",
        "handler",
        "handlers",
        "resource",
        "resources",
    }
)
SERVICE_SEGMENTS = frozenset(
    {"service", "services", "usecase", "usecases", "application"}
)
REPOSITORY_SEGMENTS = frozenset(
    {
        "repository",
        "repositories",
        "repo",
        "repos",
        "dao",
        "daos",
        "persistence",
        "infra",
        "infrastructure",
    }
)
DOMAIN_SEGMENTS = frozenset({"domain", "entity", "entities", "model", "models"})

ANNOTATION_LAYERS = {
    "RestController": "controller",
    "Controller": "controller",
    "Service": "service",
    "Repository": "repository",
    "Entity": "domain",
    "Table": "domain",
    "Document": "domain",
}

CLASS_SUFFIX_LAYERS = (
    ("Controller", "controller"),
    ("Service", "service"),
    ("Repository", "repository"),
    ("Dao", "repository"),
    ("Entity", "domain"),
)


def segment_layer(segments: list[str]) -> str | None:
    """Infer a layer from package/path segments."""

    for segment in segments:
        lowered = segment.lower()
        if lowered in CONTROLLER_SEGMENTS:
            return "controller"
        if lowered in SERVICE_SEGMENTS:
            return "service"
        if lowered in REPOSITORY_SEGMENTS:
            return "repository"
        if lowered in DOMAIN_SEGMENTS:
            return "domain"
    return None


def rule_summaries() -> list[dict[str, str]]:
    return [
        {
            "rule_id": rule.rule_id,
            "title": rule.title,
            "category": rule.category,
            "severity": rule.severity,
            "confidence": rule.confidence,
        }
        for rule in RULES.values()
    ]
