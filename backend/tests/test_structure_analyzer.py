"""Deterministic structural analyzer tests (no database required)."""

from __future__ import annotations

import json
from pathlib import Path

from app.analyzers.base import AnalyzerContext, ArchitectureConfig
from app.analyzers.structure.analyzer import StructureAnalyzer
from app.schemas.project import ProjectProfile
from tests.helpers import materialize_project

DUPLICATE_BODY = """\
def {name}(order):
    if not order.items:
        raise ValueError("empty")
    if order.total <= 0:
        raise ValueError("invalid total")
    if order.user_id is None:
        raise ValueError("missing user")
    if order.status != "open":
        raise ValueError("closed")
    return True
"""


def python_project() -> dict[str, str]:
    return {
        "app/__init__.py": "",
        "app/api/__init__.py": "",
        "app/services/__init__.py": "",
        "app/repositories/__init__.py": "",
        "app/utils/__init__.py": "",
        "app/api/orders.py": (
            "from app.repositories.order_repo import OrderRepository\n\n"
            "class OrderController:\n"
            "    def __init__(self):\n"
            "        self.repo = OrderRepository()\n\n"
            "    def list_orders(self):\n"
            "        return self.repo.all()\n"
        ),
        "app/services/order_service.py": (
            "from app.repositories.order_repo import OrderRepository\n\n"
            "def run():\n"
            "    return OrderRepository()\n"
        ),
        "app/repositories/order_repo.py": (
            "from app.services.order_service import run\n\n"
            "class OrderRepository:\n"
            "    def all(self):\n"
            "        return run()\n"
        ),
        "app/utils/a.py": DUPLICATE_BODY.format(name="validate_a"),
        "app/utils/b.py": DUPLICATE_BODY.format(name="validate_b"),
    }


def java_project() -> dict[str, str]:
    return {
        "src/main/java/com/shop/controller/OrderController.java": (
            "package com.shop.controller;\n"
            "import com.shop.repository.OrderRepository;\n"
            "@RestController\n"
            "public class OrderController {\n"
            "    private final OrderRepository orderRepository;\n"
            "    public OrderController(OrderRepository orderRepository) {\n"
            "        this.orderRepository = orderRepository;\n"
            "    }\n"
            "}\n"
        ),
        "src/main/java/com/shop/repository/OrderRepository.java": (
            "package com.shop.repository;\n"
            "@Repository\n"
            "public class OrderRepository {\n"
            "}\n"
        ),
    }


def analyze(root: Path, config: ArchitectureConfig | None = None):
    return StructureAnalyzer().analyze(
        AnalyzerContext(
            project_path=root,
            profile=ProjectProfile(primary_language="Python"),
            timeout_seconds=30,
            max_findings=200,
            architecture=config or ArchitectureConfig(),
        )
    )


def finding_signature(result) -> list[tuple[str, str | None, int | None, str]]:
    return sorted(
        (
            item.rule_id,
            item.file_path,
            item.line_start,
            item.fingerprint,
        )
        for item in result.findings
    )


def test_python_layers_cycle_duplicate_and_determinism(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "python", python_project())

    result = analyze(root)
    rules = {item.rule_id for item in result.findings}

    assert result.status in {"completed", "partial"}
    assert "arch.layer.controller_to_repository" in rules
    assert "arch.layer.repository_to_service" in rules
    assert "arch.cycle.module" in rules
    assert "dup.block" in rules

    controller = next(
        item
        for item in result.findings
        if item.rule_id == "arch.layer.controller_to_repository"
    )
    assert controller.file_path == "app/api/orders.py"
    assert controller.line_start == 1
    assert controller.details["dependency_chain"] == [
        "app.api.orders",
        "app.repositories.order_repo",
    ]
    assert controller.details["confirmed"] is False
    json.dumps(controller.details)

    duplicates = [item for item in result.findings if item.rule_id == "dup.block"]
    assert len(duplicates[0].details["locations"]) == 2

    profile = result.artifacts["profile"]
    assert profile["layers"]["controller"] == 1
    assert profile["languages"] == ["python"]

    assert finding_signature(result) == finding_signature(analyze(root))


def test_java_controller_depends_on_repository(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "java", java_project())

    result = analyze(root)
    findings = [
        item
        for item in result.findings
        if item.rule_id == "arch.layer.controller_to_repository"
    ]

    assert findings
    finding = findings[0]
    assert finding.file_path == "src/main/java/com/shop/controller/OrderController.java"
    assert finding.line_start == 2
    assert finding.details["source"]["layer"] == "controller"
    assert finding.details["target"]["layer"] == "repository"
    assert finding.details["target"]["key"] == "com.shop.repository.OrderRepository"


def test_java_package_cycle_is_reported(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "cycle",
        {
            "src/main/java/com/shop/a/A.java": (
                "package com.shop.a;\n"
                "import com.shop.b.B;\n"
                "public class A {\n"
                "    private B b;\n"
                "}\n"
            ),
            "src/main/java/com/shop/b/B.java": (
                "package com.shop.b;\n"
                "import com.shop.a.A;\n"
                "public class B {\n"
                "    private A a;\n"
                "}\n"
            ),
        },
    )

    result = analyze(root)
    cycles = [
        item for item in result.findings if item.rule_id == "arch.cycle.package"
    ]

    assert cycles
    assert cycles[0].details["cycle_path"][0] == "com.shop.a"
    assert "com.shop.b" in cycles[0].details["cycle_path"]


def test_unparseable_sources_mark_incomplete(tmp_path: Path) -> None:
    root = materialize_project(
        tmp_path / "broken",
        {"broken.py": "def broken(:\n    pass\n"},
    )

    result = analyze(root)

    assert result.status == "partial"
    assert any("无法读取或解析" in item for item in result.limitations)
    assert result.findings == []


def test_project_without_supported_sources_is_skipped(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "docs", {"README.md": "# demo\n"})

    result = analyze(root)

    assert result.status == "skipped"
    assert "Python 或 Java" in (result.error_summary or "")


def test_confirmed_project_rules_drive_layer_violations(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "configured", python_project())
    config = ArchitectureConfig(
        source="project-confirmed",
        version=2,
        confirmed=True,
        layers={
            "controller": ("app/api",),
            "repository": ("app/repositories",),
        },
        forbidden_edges=(("controller", "repository"),),
    )

    result = analyze(root, config)
    violations = [
        item
        for item in result.findings
        if item.rule_id == "arch.layer.forbidden_dependency"
    ]

    assert violations
    finding = violations[0]
    assert finding.details["config"] == "project-confirmed"
    assert finding.details["config_version"] == 2
    assert finding.details["confirmed"] is True
    assert finding.details["forbidden_pair"] == ["controller", "repository"]
    assert finding.details["source_layer"] == "controller"
    assert finding.details["target_layer"] == "repository"
    profile = result.artifacts["profile"]
    assert profile["config_source"] == "project-confirmed"
    assert profile["config_version"] == 2
    assert profile["config_confirmed"] is True


def test_draft_rules_are_reported_as_suggestions(tmp_path: Path) -> None:
    root = materialize_project(tmp_path / "draft", python_project())
    config = ArchitectureConfig(
        source="project-draft",
        version=0,
        confirmed=False,
        layers={
            "controller": ("app/api",),
            "repository": ("app/repositories",),
        },
        forbidden_edges=(("controller", "repository"),),
    )

    result = analyze(root, config)
    violations = [
        item
        for item in result.findings
        if item.rule_id == "arch.layer.forbidden_dependency"
    ]

    assert violations
    assert all(item.details["confirmed"] is False for item in violations)
    assert all(
        item.details["config"] == "project-draft" for item in violations
    )


def test_unmapped_modules_are_excluded_from_configured_rules(
    tmp_path: Path,
) -> None:
    root = materialize_project(tmp_path / "partial", python_project())
    config = ArchitectureConfig(
        source="project-confirmed",
        version=1,
        confirmed=True,
        layers={"controller": ("app/api",)},
        forbidden_edges=(("controller", "repository"),),
    )

    result = analyze(root, config)

    assert not [
        item
        for item in result.findings
        if item.rule_id == "arch.layer.forbidden_dependency"
    ]
    assert any("未匹配" in item for item in result.limitations)
