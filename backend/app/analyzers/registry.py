"""Analyzer registry and tool availability reporting."""

from __future__ import annotations

import importlib.metadata
import importlib.util
from dataclasses import dataclass, field

from app.analyzers.bandit_analyzer import BanditAnalyzer
from app.analyzers.base import Analyzer
from app.analyzers.ruff_analyzer import RuffAnalyzer, resolve_ruff_binary, ruff_version
from app.analyzers.structure.analyzer import StructureAnalyzer


@dataclass(frozen=True)
class ToolStatus:
    name: str
    label: str
    available: bool
    version: str | None
    detail: str
    supported_languages: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


class AnalyzerRegistry:
    """Owns the deterministic analyzers and reports tool availability."""

    def __init__(self) -> None:
        self.analyzers: list[Analyzer] = [
            BanditAnalyzer(),
            RuffAnalyzer(),
            StructureAnalyzer(),
        ]
        self._tools = self._detect_tools()

    def _detect_tools(self) -> list[ToolStatus]:
        bandit_available = importlib.util.find_spec("bandit") is not None
        bandit_version = _package_version("bandit") if bandit_available else None
        ruff_binary = resolve_ruff_binary()
        ruff_installed_version = ruff_version()

        return [
            ToolStatus(
                name="bandit",
                label="Bandit",
                available=bandit_available,
                version=bandit_version,
                detail=(
                    "Python 安全静态分析（AST），本地执行，不联网。"
                    if bandit_available
                    else "Bandit 未安装，安全扫描将标记为 skipped。"
                ),
                supported_languages=["python"],
                limitations=[
                    "仅覆盖 Python 源码，不检查依赖漏洞或运行时行为。"
                ],
            ),
            ToolStatus(
                name="ruff",
                label="Ruff",
                available=ruff_binary is not None,
                version=ruff_installed_version,
                detail=(
                    "Python 正确性/可靠性规则（E9/F63/F7/F82/B），离线执行。"
                    if ruff_binary
                    else "Ruff 可执行文件缺失，代码规则检查将标记为 skipped。"
                ),
                supported_languages=["python"],
                limitations=[
                    "不是完整安全扫描；不覆盖 JavaScript/TypeScript。"
                ],
            ),
            ToolStatus(
                name="structure",
                label="结构检查",
                available=True,
                version=None,
                detail=(
                    "确定性结构检查：分层越界、循环依赖、重复代码块、"
                    "疑似未使用函数；只读取源码，不执行项目代码。"
                ),
                supported_languages=["python", "java"],
                limitations=[
                    "Java 使用轻量解析，不做类型解析、继承推导与 Lombok 展开。",
                    "分层规则来自内置默认约定，尚未按项目确认；仅作为建议。",
                ],
            ),
            ToolStatus(
                name="semgrep",
                label="Semgrep",
                available=False,
                version=None,
                detail=(
                    "Phase 3 未接入 Semgrep 适配器；接入前需要固定规则集与"
                    "离线/受控网络策略。"
                ),
                supported_languages=[],
                limitations=["多语言规则扫描尚未提供。"],
            ),
            ToolStatus(
                name="osv-scanner",
                label="OSV Scanner",
                available=False,
                version=None,
                detail=(
                    "未接入依赖漏洞扫描；需要受控的漏洞数据库或网络访问，"
                    "Phase 3 不执行网络查询。"
                ),
                supported_languages=[],
                limitations=["依赖漏洞与许可证检查尚未提供。"],
            ),
        ]

    def tool_statuses(self) -> list[ToolStatus]:
        return list(self._tools)

    def available_tools(self) -> list[ToolStatus]:
        return [tool for tool in self._tools if tool.available]
