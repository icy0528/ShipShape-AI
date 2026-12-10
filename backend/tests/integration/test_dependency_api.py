"""End-to-end dependency scan, profile and SBOM API."""

from __future__ import annotations

import uuid

import httpx
import pytest
from sqlalchemy import text

from app.services.scan_runner import ScanRunner
from tests.helpers import build_zip


@pytest.fixture(autouse=True)
async def clean_scan_data(app) -> None:
    async with app.state.db.session_factory() as session:
        await session.execute(text("DELETE FROM findings"))
        await session.execute(text("DELETE FROM scan_analyzer_runs"))
        await session.execute(text("DELETE FROM scans"))
        await session.execute(text("DELETE FROM projects"))
        await session.commit()
    yield


async def upload_zip(
    client: httpx.AsyncClient, files: dict[str, str], name: str
) -> str:
    response = await client.post(
        "/api/v1/projects",
        data={"name": name},
        files={"archive": ("project.zip", build_zip(files), "application/zip")},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


async def test_dependency_profile_findings_and_sbom(
    client: httpx.AsyncClient, app, test_settings
) -> None:
    project_id = await upload_zip(
        client,
        {
            "requirements.txt": "requests==2.19.0\n",
            "app.py": "print('ok')\n",
        },
        "vulnerable-dependency",
    )
    created = await client.post(f"/api/v1/projects/{project_id}/scans")
    scan_id = created.json()["data"]["id"]

    runner = ScanRunner(
        app.state.db.session_factory,
        test_settings,
        app.state.storage,
        app.state.analyzer_registry,
    )
    await runner.run(uuid.UUID(scan_id))

    scan = (await client.get(f"/api/v1/scans/{scan_id}")).json()["data"]
    assert scan["status"] == "completed"
    profile = scan["dependency_profile"]
    assert profile is not None
    assert profile["status"] in {"completed", "partial"}
    assert profile["packages"] == 1
    assert profile["vulnerabilities"] == 1
    assert profile["severity_counts"]["high"] == 1
    assert profile["advisory_source"] == "bundled-osv-snapshot"
    runs = {run["tool_name"]: run for run in scan["analyzer_runs"]}
    assert runs["dependency"]["status"] in {"completed", "partial"}
    assert runs["dependency"]["finding_count"] >= 1

    findings = (
        await client.get(
            f"/api/v1/scans/{scan_id}/findings",
            params={"category": "dependency"},
        )
    ).json()["data"]["items"]
    assert findings
    finding = findings[0]
    assert finding["rule_id"] == "dep.vulnerability"
    assert finding["source_tool"] == "dependency"
    assert finding["details"]["fixed_version"] == "2.20.0"

    sbom = await client.get(f"/api/v1/scans/{scan_id}/sbom")
    assert sbom.status_code == 200
    assert "cyclonedx" in sbom.headers["content-type"]
    payload = sbom.json()
    assert payload["bomFormat"] == "CycloneDX"
    assert payload["specVersion"] == "1.5"
    assert payload["components"][0]["purl"] == "pkg:pypi/requests@2.19.0"
