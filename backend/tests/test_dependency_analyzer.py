"""Dependency inventory parsing and analyzer behavior."""

from __future__ import annotations

import json
from pathlib import Path

from app.analyzers.base import AnalyzerContext
from app.analyzers.dependency.advisories import OnlineAdvisoryProvider
from app.analyzers.dependency.analyzer import DependencyAnalyzer
from app.analyzers.dependency.inventory import build_inventory
from app.analyzers.dependency.models import DependencyPackage
from app.schemas.project import ProjectProfile


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_project(root: Path) -> None:
    write(
        root / "requirements.txt",
        "# runtime\nrequests==2.19.0\nflask>=2.0\n",
    )
    write(
        root / "pyproject.toml",
        (
            "[project]\n"
            'name = "demo"\n'
            'dependencies = ["requests==2.19.0", "django==2.2.0"]\n'
        ),
    )
    write(
        root / "package-lock.json",
        json.dumps(
            {
                "lockfileVersion": 3,
                "packages": {
                    "": {"name": "demo"},
                    "node_modules/lodash": {
                        "version": "4.17.20",
                        "license": "GPL-3.0",
                    },
                    "node_modules/minimist": {
                        "version": "1.2.5",
                        "dev": True,
                    },
                },
            }
        ),
    )
    write(
        root / "pom.xml",
        (
            "<project><properties><log4j.version>2.14.1</log4j.version>"
            "</properties><dependencies><dependency>"
            "<groupId>org.apache.logging.log4j</groupId>"
            "<artifactId>log4j-core</artifactId>"
            "<version>${log4j.version}</version>"
            "</dependency></dependencies></project>"
        ),
    )


def context(project: Path, max_findings: int = 500) -> AnalyzerContext:
    return AnalyzerContext(
        project_path=project,
        profile=ProjectProfile(),
        timeout_seconds=60,
        max_findings=max_findings,
    )


def test_inventory_parses_python_npm_and_maven(tmp_path: Path) -> None:
    build_project(tmp_path)

    inventory = build_inventory(tmp_path)

    keys = {(package.ecosystem, package.name, package.version) for package in inventory.packages}
    assert ("PyPI", "requests", "2.19.0") in keys
    assert ("PyPI", "django", "2.2.0") in keys
    assert ("npm", "lodash", "4.17.20") in keys
    assert ("npm", "minimist", "1.2.5") in keys
    assert ("Maven", "org.apache.logging.log4j:log4j-core", "2.14.1") in keys
    assert inventory.unpinned == 1
    assert "requirements.txt" in inventory.manifests
    assert any("精确版本" in item for item in inventory.limitations)
    lodash = next(package for package in inventory.packages if package.name == "lodash")
    assert lodash.license == "GPL-3.0"
    assert lodash.purl == "pkg:npm/lodash@4.17.20"
    log4j = next(package for package in inventory.packages if package.name.endswith("log4j-core"))
    assert log4j.purl == "pkg:maven/org.apache.logging.log4j/log4j-core@2.14.1"


def test_analyzer_matches_snapshot_vulnerabilities_and_licenses(
    tmp_path: Path,
) -> None:
    build_project(tmp_path)
    analyzer = DependencyAnalyzer(deny_licenses=("GPL-3.0",))

    result = analyzer.analyze(context(tmp_path))

    assert result.status in {"completed", "partial"}
    rules = {finding.rule_id for finding in result.findings}
    assert "dep.vulnerability" in rules
    assert "dep.license" in rules
    advisories = {
        finding.details["advisory_id"]
        for finding in result.findings
        if finding.rule_id == "dep.vulnerability"
    }
    assert {
        "CVE-2018-18074",
        "CVE-2021-23337",
        "CVE-2021-44906",
        "CVE-2021-44228",
    } <= advisories
    severe = {finding.severity for finding in result.findings}
    assert {"critical", "high", "medium"} <= severe
    request_finding = next(
        finding
        for finding in result.findings
        if finding.details.get("package") == "requests"
    )
    assert request_finding.details["fixed_version"] == "2.20.0"
    assert request_finding.file_path == "requirements.txt"

    profile = result.artifacts["profile"]
    assert profile["packages"] == 5
    assert profile["vulnerabilities"] == 4
    assert profile["severity_counts"]["critical"] == 2
    sbom = result.artifacts["raw_output"]["sbom"]
    assert sbom["bomFormat"] == "CycloneDX"
    assert len(sbom["components"]) == 5
    assert any(component["purl"] == "pkg:npm/lodash@4.17.20" for component in sbom["components"])


def test_analyzer_is_skipped_without_manifests(tmp_path: Path) -> None:
    write(tmp_path / "app.py", "print('hello')\n")

    result = DependencyAnalyzer().analyze(context(tmp_path))

    assert result.status == "skipped"
    assert result.findings == []


def test_analyzer_truncates_findings(tmp_path: Path) -> None:
    build_project(tmp_path)

    result = DependencyAnalyzer(deny_licenses=("GPL-3.0",)).analyze(
        context(tmp_path, max_findings=2)
    )

    assert len(result.findings) == 2
    assert result.status == "partial"
    assert any("上限" in item for item in result.limitations)


def test_online_provider_falls_back_to_snapshot(monkeypatch) -> None:
    provider = OnlineAdvisoryProvider()

    def fail(packages):
        raise OSError("network disabled")

    monkeypatch.setattr(provider, "_query", fail)
    lookup = provider.lookup(
        [
            DependencyPackage(
                ecosystem="PyPI",
                name="requests",
                version="2.19.0",
                manifest="requirements.txt",
            )
        ]
    )

    assert lookup.matches
    assert lookup.source == "bundled-osv-snapshot"
    assert any("回退到内置快照" in item for item in lookup.limitations)
