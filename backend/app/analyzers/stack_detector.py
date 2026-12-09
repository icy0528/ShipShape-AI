"""Deterministic technology stack detection.

Every conclusion points at real files (relative paths) and documents why the
confidence is high, medium or low. Manifest-based evidence outranks filename
guesses; a README claim is never used as evidence. No model calls are made.
"""

from __future__ import annotations

from pathlib import Path

from app.analyzers.stack_index import (
    DependencyIndex,
    ProjectIndex,
    build_project_index,
    load_dependencies,
)
from app.analyzers.stack_rules import (
    COMPOSE_FILENAMES,
    DEPLOYMENT_FILES,
    MAX_FILES,
    MYSQL_NODE_DEPS,
    MYSQL_PYTHON_DEPS,
    POSTGRES_NODE_DEPS,
    POSTGRES_PYTHON_DEPS,
    REDIS_NODE_DEPS,
    REDIS_PYTHON_DEPS,
    SOURCE_SCAN_LIMIT,
    SOURCE_SCAN_MAX_FILES,
    SQLITE_NODE_DEPS,
    SQLITE_PYTHON_DEPS,
)
from app.schemas.project import (
    Confidence,
    DetectedTechnology,
    ProjectProfile,
    StackEvidence,
    TechnologyCategory,
)

CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}
LANGUAGE_PRIORITY = {"Python": 0, "TypeScript": 1, "JavaScript": 2, "Java": 3}
SUPPORTED_DEEP_LANGUAGES = {"python", "typescript", "javascript"}


def _evidence(rule_id: str, path: str, detail: str) -> StackEvidence:
    return StackEvidence(rule_id=rule_id, path=path, detail=detail)


def _tech(
    key: str,
    name: str,
    category: TechnologyCategory,
    confidence: Confidence,
    reason: str,
    *evidence: StackEvidence,
) -> DetectedTechnology:
    return DetectedTechnology(
        key=key,
        name=name,
        category=category,
        confidence=confidence,
        confidence_reason=reason,
        evidence=list(evidence)[:5],
    )


def _merge(bucket: dict[str, DetectedTechnology], tech: DetectedTechnology) -> None:
    existing = bucket.get(tech.key)
    if existing is None:
        bucket[tech.key] = tech
        return
    merged: list[StackEvidence] = []
    seen: set[tuple[str, str]] = set()
    for item in [*existing.evidence, *tech.evidence]:
        marker = (item.rule_id, item.path)
        if marker not in seen:
            seen.add(marker)
            merged.append(item)
    if CONFIDENCE_RANK[tech.confidence] > CONFIDENCE_RANK[existing.confidence]:
        tech.evidence = merged[:5]
        bucket[tech.key] = tech
    else:
        existing.evidence = merged[:5]


def _sorted(values: dict[str, DetectedTechnology]) -> list[DetectedTechnology]:
    return sorted(values.values(), key=lambda item: (-CONFIDENCE_RANK[item.confidence], item.name))


def _python_mention(index: ProjectIndex, tokens: tuple[str, ...]) -> str | None:
    scanned = 0
    for relative_path in sorted(index.files):
        if not relative_path.lower().endswith(".py"):
            continue
        if scanned >= SOURCE_SCAN_MAX_FILES:
            break
        scanned += 1
        text = index.read_text(relative_path, SOURCE_SCAN_LIMIT)
        if text and any(token in text.lower() for token in tokens):
            return relative_path
    return None


def _detect_languages(
    index: ProjectIndex, deps: DependencyIndex
) -> tuple[list[DetectedTechnology], dict[str, int]]:
    buckets: dict[str, DetectedTechnology] = {}
    scores: dict[str, int] = {}
    py_count = index.count_suffix(".py")
    ts_count = index.count_suffix(".ts", ".tsx")
    js_count = index.count_suffix(".js", ".jsx", ".mjs", ".cjs")
    java_count = index.count_suffix(".java")
    py_manifest = index.first("requirements.txt", "pyproject.toml", "Pipfile")
    java_manifest = index.first("pom.xml", "build.gradle", "build.gradle.kts")
    ts_manifest = index.first("tsconfig.json") or deps.node_source("typescript")

    if py_count:
        confidence: Confidence = "high" if py_count >= 3 or py_manifest else "medium"
        reason = f"发现 {py_count} 个 Python 源文件"
        evidence = [
            _evidence("language.python.sources", index.first_with_suffix(".py") or "", reason)
        ]
        if py_manifest:
            reason += "，并存在 Python 依赖清单"
            evidence.append(_evidence("language.python.manifest", py_manifest, "Python 依赖清单"))
        _merge(buckets, _tech("python", "Python", "language", confidence, reason, *evidence))
        scores["Python"] = py_count
    elif py_manifest:
        _merge(
            buckets,
            _tech(
                "python",
                "Python",
                "language",
                "low",
                "存在 Python 依赖清单，但未找到 .py 源文件",
                _evidence("language.python.manifest", py_manifest, "Python 依赖清单"),
            ),
        )
        scores["Python"] = 1

    if ts_count:
        confidence = "high" if ts_manifest else "medium"
        reason = f"发现 {ts_count} 个 TypeScript 源文件"
        evidence = [
            _evidence(
                "language.typescript.sources", index.first_with_suffix(".ts", ".tsx") or "", reason
            )
        ]
        if ts_manifest:
            reason += "，并存在 TypeScript 配置或依赖"
            evidence.append(
                _evidence("language.typescript.config", ts_manifest, "tsconfig 或 typescript 依赖")
            )
        _merge(
            buckets,
            _tech("typescript", "TypeScript", "language", confidence, reason, *evidence),
        )
        scores["TypeScript"] = ts_count

    if js_count:
        package_json = index.first("package.json")
        confidence = "high" if deps.package_json_valid else "medium"
        reason = f"发现 {js_count} 个 JavaScript 源文件"
        evidence = [
            _evidence(
                "language.javascript.sources", index.first_with_suffix(".js", ".jsx") or "", reason
            )
        ]
        if package_json:
            evidence.append(_evidence("language.javascript.manifest", package_json, "package.json"))
        _merge(
            buckets,
            _tech("javascript", "JavaScript", "language", confidence, reason, *evidence),
        )
        scores["JavaScript"] = js_count

    if java_count:
        confidence = "high" if java_manifest else "medium"
        reason = f"发现 {java_count} 个 Java 源文件"
        evidence = [
            _evidence("language.java.sources", index.first_with_suffix(".java") or "", reason)
        ]
        if java_manifest:
            reason += "，并存在 Maven/Gradle 构建文件"
            evidence.append(
                _evidence("language.java.build", java_manifest, "Maven/Gradle 构建文件")
            )
        _merge(buckets, _tech("java", "Java", "language", confidence, reason, *evidence))
        scores["Java"] = java_count
    elif java_manifest and not java_count:
        _merge(
            buckets,
            _tech(
                "java",
                "Java",
                "language",
                "medium",
                "存在 Maven/Gradle 构建文件，但未找到 .java 源文件",
                _evidence("language.java.build", java_manifest, "Maven/Gradle 构建文件"),
            ),
        )
        scores["Java"] = 1

    if not ts_count and not js_count and deps.package_json_valid:
        package_json = index.first("package.json") or ""
        _merge(
            buckets,
            _tech(
                "javascript",
                "JavaScript",
                "language",
                "low",
                "存在 package.json，但未找到 JS/TS 源文件",
                _evidence("language.javascript.manifest", package_json, "package.json"),
            ),
        )
        scores.setdefault("JavaScript", 1)

    return _sorted(buckets), scores


def _detect_frameworks(index: ProjectIndex, deps: DependencyIndex) -> list[DetectedTechnology]:
    buckets: dict[str, DetectedTechnology] = {}
    react_source = deps.node_source("react")
    if react_source:
        _merge(
            buckets,
            _tech(
                "react",
                "React",
                "framework",
                "high",
                "package.json 声明 react 依赖",
                _evidence("framework.react.dependency", react_source, "react dependency"),
            ),
        )
    else:
        jsx_file = index.first_with_suffix(".jsx", ".tsx")
        if jsx_file:
            _merge(
                buckets,
                _tech(
                    "react",
                    "React",
                    "framework",
                    "low",
                    "仅发现 JSX/TSX 组件文件，未确认 React 依赖",
                    _evidence("framework.react.extension", jsx_file, "JSX/TSX 文件"),
                ),
            )

    next_source = deps.node_source("next")
    next_config = index.first("next.config.js", "next.config.mjs", "next.config.ts")
    if next_source or next_config:
        _merge(
            buckets,
            _tech(
                "nextjs",
                "Next.js",
                "framework",
                "high",
                "存在 Next.js 依赖或配置文件",
                _evidence(
                    "framework.next.dependency",
                    next_source or next_config or "",
                    "next dependency/config",
                ),
            ),
        )

    express_source = deps.node_source("express")
    if express_source:
        _merge(
            buckets,
            _tech(
                "express",
                "Express",
                "framework",
                "high",
                "package.json 声明 express 依赖",
                _evidence("framework.express.dependency", express_source, "express dependency"),
            ),
        )

    for key, name, token in (
        ("fastapi", "FastAPI", "fastapi"),
        ("django", "Django", "django"),
        ("flask", "Flask", "flask"),
    ):
        manifest = deps.python_source(token)
        if manifest:
            _merge(
                buckets,
                _tech(
                    key,
                    name,
                    "framework",
                    "high",
                    f"Python 依赖清单声明 {token}",
                    _evidence(f"framework.{key}.dependency", manifest, f"{token} dependency"),
                ),
            )
            continue
        if key == "django" and index.first("manage.py"):
            _merge(
                buckets,
                _tech(
                    "django",
                    "Django",
                    "framework",
                    "high",
                    "存在 manage.py 入口文件",
                    _evidence(
                        "framework.django.manage", index.first("manage.py") or "", "manage.py"
                    ),
                ),
            )
            continue
        mention = _python_mention(index, (token,))
        if mention:
            _merge(
                buckets,
                _tech(
                    key,
                    name,
                    "framework",
                    "medium",
                    f"源码中出现 {token} 引用，但依赖清单未声明",
                    _evidence(f"framework.{key}.source", mention, f"{token} import"),
                ),
            )

    spring_source = deps.text_source("spring-boot")
    if spring_source:
        _merge(
            buckets,
            _tech(
                "spring_boot",
                "Spring Boot",
                "framework",
                "high",
                "构建文件中出现 spring-boot",
                _evidence("framework.spring.build", spring_source, "spring-boot reference"),
            ),
        )

    if deps.package_json_valid and "nextjs" not in buckets:
        package_json = index.first("package.json") or ""
        _merge(
            buckets,
            _tech(
                "nodejs",
                "Node.js 生态",
                "framework",
                "medium",
                "存在 package.json，表明使用 Node.js 工具链；未确认服务端运行时",
                _evidence("framework.node.manifest", package_json, "package.json"),
            ),
        )
    return _sorted(buckets)


def _detect_package_managers(
    index: ProjectIndex, deps: DependencyIndex
) -> list[DetectedTechnology]:
    buckets: dict[str, DetectedTechnology] = {}
    package_json = index.first("package.json")
    package_lock = index.first("package-lock.json")
    if package_lock:
        _merge(
            buckets,
            _tech(
                "npm",
                "npm",
                "package_manager",
                "high",
                "存在 package-lock.json",
                _evidence("manager.npm.lock", package_lock, "package-lock.json"),
            ),
        )
    elif package_json:
        _merge(
            buckets,
            _tech(
                "npm",
                "npm",
                "package_manager",
                "medium",
                "存在 package.json 但无锁文件，具体包管理器未确认",
                _evidence("manager.npm.manifest", package_json, "package.json"),
            ),
        )
    for key, name, filename in (
        ("yarn", "Yarn", "yarn.lock"),
        ("pnpm", "pnpm", "pnpm-lock.yaml"),
    ):
        lock = index.first(filename)
        if lock:
            _merge(
                buckets,
                _tech(
                    key,
                    name,
                    "package_manager",
                    "high",
                    f"存在 {filename}",
                    _evidence(f"manager.{key}.lock", lock, filename),
                ),
            )

    requirements = index.first("requirements.txt")
    if requirements:
        _merge(
            buckets,
            _tech(
                "pip",
                "pip",
                "package_manager",
                "high",
                "存在 requirements.txt",
                _evidence("manager.pip.requirements", requirements, "requirements.txt"),
            ),
        )
    pyproject = index.first("pyproject.toml")
    if pyproject:
        text = (index.read_text(pyproject) or "").lower()
        if "[tool.poetry]" in text:
            _merge(
                buckets,
                _tech(
                    "poetry",
                    "Poetry",
                    "package_manager",
                    "high",
                    "pyproject.toml 包含 [tool.poetry]",
                    _evidence("manager.poetry.config", pyproject, "[tool.poetry]"),
                ),
            )
        elif "pip" not in buckets:
            _merge(
                buckets,
                _tech(
                    "pip",
                    "pip / PEP 621",
                    "package_manager",
                    "medium",
                    "存在 pyproject.toml，具体安装器未确认",
                    _evidence("manager.pep621", pyproject, "pyproject.toml"),
                ),
            )
    pipfile = index.first("Pipfile")
    if pipfile:
        _merge(
            buckets,
            _tech(
                "pipenv",
                "Pipenv",
                "package_manager",
                "high",
                "存在 Pipfile",
                _evidence("manager.pipenv", pipfile, "Pipfile"),
            ),
        )
    pom = index.first("pom.xml")
    if pom:
        _merge(
            buckets,
            _tech(
                "maven",
                "Maven",
                "package_manager",
                "high",
                "存在 pom.xml",
                _evidence("manager.maven", pom, "pom.xml"),
            ),
        )
    gradle = index.first("build.gradle", "build.gradle.kts")
    if gradle:
        _merge(
            buckets,
            _tech(
                "gradle",
                "Gradle",
                "package_manager",
                "high",
                "存在 Gradle 构建文件",
                _evidence("manager.gradle", gradle, "build.gradle"),
            ),
        )
    return _sorted(buckets)


def _detect_databases(deps: DependencyIndex) -> list[DetectedTechnology]:
    buckets: dict[str, DetectedTechnology] = {}
    images = deps.compose_images()
    rules = (
        ("postgresql", "PostgreSQL", POSTGRES_PYTHON_DEPS, POSTGRES_NODE_DEPS, ("postgres",)),
        ("mysql", "MySQL", MYSQL_PYTHON_DEPS, MYSQL_NODE_DEPS, ("mysql", "mariadb")),
        ("sqlite", "SQLite", SQLITE_PYTHON_DEPS, SQLITE_NODE_DEPS, ()),
    )
    for key, name, py_deps, node_deps, image_names in rules:
        source = deps.python_source(*py_deps) or deps.node_source(*node_deps)
        if source:
            _merge(
                buckets,
                _tech(
                    key,
                    name,
                    "database",
                    "high",
                    "依赖清单声明对应数据库驱动或客户端",
                    _evidence(f"database.{key}.dependency", source, f"{name} driver"),
                ),
            )
        for image in image_names:
            compose_file = images.get(image)
            if compose_file:
                _merge(
                    buckets,
                    _tech(
                        key,
                        name,
                        "database",
                        "medium",
                        f"compose 服务使用 {image} 镜像",
                        _evidence(f"database.{key}.compose", compose_file, f"image: {image}"),
                    ),
                )
    return _sorted(buckets)


def _detect_caches(deps: DependencyIndex) -> list[DetectedTechnology]:
    buckets: dict[str, DetectedTechnology] = {}
    source = deps.python_source(*REDIS_PYTHON_DEPS) or deps.node_source(*REDIS_NODE_DEPS)
    if source:
        _merge(
            buckets,
            _tech(
                "redis",
                "Redis",
                "cache",
                "high",
                "依赖清单声明 Redis 客户端",
                _evidence("cache.redis.dependency", source, "redis client"),
            ),
        )
    compose_file = deps.compose_images().get("redis")
    if compose_file:
        _merge(
            buckets,
            _tech(
                "redis",
                "Redis",
                "cache",
                "medium",
                "compose 服务使用 redis 镜像",
                _evidence("cache.redis.compose", compose_file, "image: redis"),
            ),
        )
    return _sorted(buckets)


def _detect_deployment(index: ProjectIndex, deps: DependencyIndex) -> list[DetectedTechnology]:
    buckets: dict[str, DetectedTechnology] = {}
    dockerfile = index.first("Dockerfile")
    if dockerfile:
        _merge(
            buckets,
            _tech(
                "docker",
                "Docker",
                "deployment",
                "high",
                "存在 Dockerfile；未验证镜像可构建或安全",
                _evidence("deployment.dockerfile", dockerfile, "Dockerfile"),
            ),
        )
    compose = index.first(*COMPOSE_FILENAMES)
    if compose:
        _merge(
            buckets,
            _tech(
                "docker_compose",
                "Docker Compose",
                "deployment",
                "high",
                "存在 Docker Compose 配置",
                _evidence("deployment.compose", compose, "compose file"),
            ),
        )
    nginx_conf = index.first("nginx.conf")
    if nginx_conf:
        _merge(
            buckets,
            _tech(
                "nginx",
                "Nginx",
                "deployment",
                "high",
                "存在 Nginx 配置",
                _evidence("deployment.nginx", nginx_conf, "nginx.conf"),
            ),
        )
    nginx_compose = deps.compose_images().get("nginx")
    if nginx_compose:
        _merge(
            buckets,
            _tech(
                "nginx",
                "Nginx",
                "deployment",
                "medium",
                "compose 服务使用 nginx 镜像",
                _evidence("deployment.nginx.compose", nginx_compose, "image: nginx"),
            ),
        )
    for filename, (name, detail) in DEPLOYMENT_FILES.items():
        relative_path = index.first(filename)
        if relative_path:
            _merge(
                buckets,
                _tech(
                    name.lower().replace(".", "").replace(" ", "_"),
                    name,
                    "deployment",
                    "medium",
                    detail,
                    _evidence(f"deployment.{filename}", relative_path, filename),
                ),
            )
    return _sorted(buckets)


def _build_limitations(
    index: ProjectIndex,
    deps: DependencyIndex,
    languages: list[DetectedTechnology],
    frameworks: list[DetectedTechnology],
    deployment: list[DetectedTechnology],
) -> list[str]:
    limitations = [
        "技术栈识别只描述项目结构与依赖声明，不包含安全扫描结论；扫描结果见扫描任务。",
        "技术栈结论来自文件清单、依赖声明与配置文本，属于静态证据，未在运行时验证。",
        "深度分析能力目前仅覆盖 Python 的静态规则，其他语言只做识别。",
    ]
    if any(item.key == "docker" for item in deployment):
        limitations.append(
            "检测到 Dockerfile 仅表示存在容器构建配置，不代表项目已正确容器化或配置安全。"
        )
    detected = {item.key for item in languages}
    if "java" in detected:
        limitations.append("Java 项目当前仅支持技术栈识别，深度检查尚未实现。")
    if any(item.key == "spring_boot" for item in frameworks):
        limitations.append("Spring Boot 项目当前仅支持技术栈识别，深度检查尚未实现。")
    if deps.warnings:
        joined = ", ".join(sorted(set(deps.warnings))[:4])
        limitations.append(f"部分清单未能解析（{joined}），相关结论置信度已降低。")
    if index.truncated:
        limitations.append("文件数量超过识别上限，部分文件未参与统计，结果可能不完整。")
    return limitations


def detect_project_profile(root: Path, max_files: int = MAX_FILES) -> ProjectProfile:
    if not root.is_dir():
        raise FileNotFoundError(f"project directory is missing: {root}")

    index = build_project_index(root, max_files)
    deps = load_dependencies(index)
    languages, scores = _detect_languages(index, deps)
    frameworks = _detect_frameworks(index, deps)
    package_managers = _detect_package_managers(index, deps)
    databases = _detect_databases(deps)
    caches = _detect_caches(deps)
    deployment = _detect_deployment(index, deps)

    primary_language = None
    if scores:
        primary_language = sorted(
            scores,
            key=lambda name: (-scores[name], LANGUAGE_PRIORITY.get(name, 99)),
        )[0]

    deep_supported = any(item.key in SUPPORTED_DEEP_LANGUAGES for item in languages)
    return ProjectProfile(
        primary_language=primary_language,
        languages=languages,
        frameworks=frameworks,
        package_managers=package_managers,
        databases=databases,
        caches=caches,
        deployment=deployment,
        deep_analysis_supported=deep_supported,
        supported_analyzers=["file_inventory", "stack_detection"],
        capability_limitations=_build_limitations(index, deps, languages, frameworks, deployment),
        file_stats=index.stats,
    )
