"""Dependency inventory, advisory and SBOM data structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote


@dataclass(frozen=True)
class DependencyPackage:
    ecosystem: str
    name: str
    version: str
    manifest: str
    scope: str = "runtime"
    license: str | None = None
    line: int | None = None

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.ecosystem, self.name.lower(), self.version)

    @property
    def purl(self) -> str:
        if self.ecosystem == "npm":
            package = quote(self.name, safe="/")
        elif self.ecosystem == "Maven":
            package = quote(self.name.replace(":", "/"), safe="/.")
        else:
            normalized = self.name.lower().replace("_", "-").replace(".", "-")
            package = quote(normalized, safe="-")
        return f"pkg:{self.ecosystem.lower()}/{package}@{quote(self.version, safe='.-_+')}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ecosystem": self.ecosystem,
            "name": self.name,
            "version": self.version,
            "manifest": self.manifest,
            "scope": self.scope,
            "license": self.license,
            "purl": self.purl,
        }


@dataclass
class DependencyInventory:
    packages: list[DependencyPackage] = field(default_factory=list)
    manifests: list[str] = field(default_factory=list)
    unpinned: int = 0
    truncated: bool = False
    limitations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Advisory:
    id: str
    aliases: tuple[str, ...]
    summary: str
    severity: str
    fixed_versions: tuple[str, ...]
    url: str | None = None


@dataclass(frozen=True)
class VulnerabilityMatch:
    package: DependencyPackage
    advisory: Advisory

    def to_dict(self) -> dict[str, Any]:
        return {
            "ecosystem": self.package.ecosystem,
            "package": self.package.name,
            "version": self.package.version,
            "manifest": self.package.manifest,
            "advisory_id": self.advisory.id,
            "aliases": list(self.advisory.aliases),
            "summary": self.advisory.summary,
            "severity": self.advisory.severity,
            "fixed_versions": list(self.advisory.fixed_versions),
            "url": self.advisory.url,
        }


@dataclass
class AdvisoryLookup:
    matches: list[VulnerabilityMatch]
    source: str
    generated_at: str | None = None
    limitations: list[str] = field(default_factory=list)
