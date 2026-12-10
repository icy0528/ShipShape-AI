"""Minimal CycloneDX SBOM generation from the dependency inventory."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.analyzers.dependency.models import DependencyPackage


def build_sbom(packages: list[DependencyPackage]) -> dict[str, Any]:
    components: list[dict[str, Any]] = []
    for package in packages:
        component: dict[str, Any] = {
            "type": "library",
            "bom-ref": package.purl,
            "name": package.name,
            "version": package.version,
            "purl": package.purl,
            "scope": "optional"
            if package.scope.startswith(("optional", "development"))
            else "required",
            "properties": [
                {"name": "shipshape:manifest", "value": package.manifest},
                {"name": "shipshape:ecosystem", "value": package.ecosystem},
            ],
        }
        if package.license:
            license_value = package.license.strip()
            if " " in license_value:
                component["licenses"] = [{"expression": license_value}]
            else:
                component["licenses"] = [{"license": {"id": license_value}}]
        components.append(component)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.now(UTC).isoformat(),
            "tools": [
                {
                    "vendor": "ShipShape AI",
                    "name": "dependency-analyzer",
                }
            ],
        },
        "components": components,
    }
