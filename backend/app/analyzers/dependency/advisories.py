"""Offline snapshot and optional OSV online advisory providers."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.error import URLError
from urllib.request import Request, urlopen

from app.analyzers.dependency.models import (
    Advisory,
    AdvisoryLookup,
    DependencyPackage,
    VulnerabilityMatch,
)

SNAPSHOT_PATH = Path(__file__).with_name("data") / "osv_snapshot.json"
DEFAULT_OSV_ENDPOINT = "https://api.osv.dev/v1/querybatch"
SEVERITY_MAP = {
    "CRITICAL": "critical",
    "HIGH": "high",
    "MODERATE": "medium",
    "MEDIUM": "medium",
    "LOW": "low",
}


class AdvisoryProvider(Protocol):
    def lookup(self, packages: list[DependencyPackage]) -> AdvisoryLookup: ...


@dataclass(frozen=True)
class SnapshotEntry:
    ecosystem: str
    name: str
    versions: tuple[str, ...]
    advisory: Advisory


def _normalize_severity(value: object) -> str:
    if isinstance(value, str):
        return SEVERITY_MAP.get(value.strip().upper(), "medium")
    return "medium"


def _load_entries(path: Path) -> tuple[list[SnapshotEntry], str | None, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries: list[SnapshotEntry] = []
    raw_entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(raw_entries, list):
        return [], None, "bundled-osv-snapshot"
    for item in raw_entries:
        if not isinstance(item, dict):
            continue
        versions = item.get("versions")
        if not isinstance(versions, list):
            continue
        advisory = Advisory(
            id=str(item.get("id") or "unknown"),
            aliases=tuple(str(alias) for alias in item.get("aliases") or []),
            summary=str(item.get("summary") or ""),
            severity=_normalize_severity(item.get("severity")),
            fixed_versions=tuple(
                str(version) for version in item.get("fixed_versions") or []
            ),
            url=str(item.get("url")) if item.get("url") else None,
        )
        entries.append(
            SnapshotEntry(
                ecosystem=str(item.get("ecosystem") or ""),
                name=str(item.get("name") or "").lower(),
                versions=tuple(str(version) for version in versions),
                advisory=advisory,
            )
        )
    generated_at = (
        str(data.get("generated_at")) if isinstance(data, dict) else None
    )
    source = (
        str(data.get("source") or "bundled-osv-snapshot")
        if isinstance(data, dict)
        else "bundled-osv-snapshot"
    )
    return entries, generated_at, source


class SnapshotAdvisoryProvider:
    name = "bundled-osv-snapshot"

    def __init__(self, path: Path = SNAPSHOT_PATH) -> None:
        self._entries, self._generated_at, self._source = _load_entries(path)
        self._by_package: dict[tuple[str, str], list[SnapshotEntry]] = {}
        for entry in self._entries:
            key = (entry.ecosystem.lower(), entry.name.lower())
            self._by_package.setdefault(key, []).append(entry)

    def lookup(self, packages: list[DependencyPackage]) -> AdvisoryLookup:
        matches: list[VulnerabilityMatch] = []
        for package in packages:
            key = (package.ecosystem.lower(), package.name.lower())
            for entry in self._by_package.get(key, []):
                if package.version in entry.versions:
                    matches.append(
                        VulnerabilityMatch(package, entry.advisory)
                    )
        return AdvisoryLookup(
            matches=matches,
            source=self._source,
            generated_at=self._generated_at,
            limitations=[
                "离线漏洞快照只包含少量示例通告，不代表完整 OSV 数据。"
            ],
        )


class OnlineAdvisoryProvider:
    """Query OSV, cache results, and fall back to the bundled snapshot."""

    name = "osv-online"

    def __init__(
        self,
        snapshot: SnapshotAdvisoryProvider | None = None,
        *,
        endpoint: str = DEFAULT_OSV_ENDPOINT,
        timeout_seconds: int = 10,
        cache_dir: Path | None = None,
        cache_ttl_hours: int = 24,
    ) -> None:
        self._snapshot = snapshot or SnapshotAdvisoryProvider()
        self._endpoint = endpoint
        self._timeout = timeout_seconds
        self._cache_dir = cache_dir
        self._ttl = cache_ttl_hours * 3600
        self._cache: dict[str, dict[str, Any]] = self._load_cache()

    def lookup(self, packages: list[DependencyPackage]) -> AdvisoryLookup:
        limitations: list[str] = []
        results: list[VulnerabilityMatch] = []
        missing: list[DependencyPackage] = []
        for package in packages:
            cached = self._cache.get(_cache_key(package))
            if cached and _fresh(cached, self._ttl):
                results.extend(
                    _matches_from_vulns(package, cached.get("vulns") or [])
                )
            else:
                missing.append(package)

        fallback = False
        if missing:
            try:
                payloads = self._query(missing)
            except (OSError, URLError, ValueError, TimeoutError) as exc:
                fallback = True
                limitations.append(
                    f"在线 OSV 查询失败，已回退到内置快照：{type(exc).__name__}"
                )
                payloads = []
            for package, vulns in zip(missing, payloads, strict=False):
                self._cache[_cache_key(package)] = {
                    "fetched_at": time.time(),
                    "vulns": vulns,
                }
                results.extend(_matches_from_vulns(package, vulns))
            if payloads:
                self._save_cache()

        snapshot = self._snapshot.lookup(packages)
        if fallback:
            results = snapshot.matches
        else:
            known = {
                (match.package.key, match.advisory.id) for match in results
            }
            results.extend(
                match
                for match in snapshot.matches
                if (match.package.key, match.advisory.id) not in known
            )
        limitations.extend(snapshot.limitations)
        return AdvisoryLookup(
            matches=results,
            source=snapshot.source if fallback else self.name,
            generated_at=snapshot.generated_at,
            limitations=limitations,
        )

    def _query(self, packages: list[DependencyPackage]) -> list[list[dict]]:
        body = {
            "queries": [
                {
                    "package": {
                        "ecosystem": package.ecosystem,
                        "name": package.name,
                    },
                    "version": package.version,
                }
                for package in packages
            ]
        }
        request = Request(
            self._endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "ShipShape-AI/dependency-scanner",
            },
            method="POST",
        )
        with urlopen(request, timeout=self._timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list):
            raise ValueError("OSV response is missing results")
        return [
            list(item.get("vulns") or []) if isinstance(item, dict) else []
            for item in results
        ]

    def _load_cache(self) -> dict[str, dict[str, Any]]:
        if self._cache_dir is None:
            return {}
        path = self._cache_dir / "osv-cache.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save_cache(self) -> None:
        if self._cache_dir is None:
            return
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            (self._cache_dir / "osv-cache.json").write_text(
                json.dumps(self._cache, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            return


def _cache_key(package: DependencyPackage) -> str:
    raw = f"{package.ecosystem}|{package.name.lower()}|{package.version}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _fresh(entry: dict[str, Any], ttl: int) -> bool:
    fetched = entry.get("fetched_at")
    return isinstance(fetched, (int, float)) and time.time() - fetched < ttl


def _matches_from_vulns(
    package: DependencyPackage, vulns: list
) -> list[VulnerabilityMatch]:
    matches: list[VulnerabilityMatch] = []
    for vuln in vulns:
        if not isinstance(vuln, dict):
            continue
        fixed: list[str] = []
        for affected in vuln.get("affected") or []:
            if not isinstance(affected, dict):
                continue
            for range_item in affected.get("ranges") or []:
                if not isinstance(range_item, dict):
                    continue
                for event in range_item.get("events") or []:
                    if isinstance(event, dict) and event.get("fixed"):
                        fixed.append(str(event["fixed"]))
        database_specific = vuln.get("database_specific") or {}
        advisory = Advisory(
            id=str(vuln.get("id") or "unknown"),
            aliases=tuple(str(alias) for alias in vuln.get("aliases") or []),
            summary=str(vuln.get("summary") or vuln.get("details") or "")[:400],
            severity=_normalize_severity(
                database_specific.get("severity")
                if isinstance(database_specific, dict)
                else None
            ),
            fixed_versions=tuple(sorted(set(fixed))),
            url=(
                f"https://osv.dev/vulnerability/{vuln.get('id')}"
                if vuln.get("id")
                else None
            ),
        )
        matches.append(VulnerabilityMatch(package, advisory))
    return matches
