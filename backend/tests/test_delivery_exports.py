"""Consumer-oriented checks: Git can apply exports and source URIs stay local."""

from __future__ import annotations

import hashlib
import subprocess
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.core.errors import ConflictError
from app.policies.engine import evaluate_plan
from app.schemas.scan import AnalyzerRunSummary, FindingItem
from app.services.patch_export import render_verified_patch
from app.services.sarif import render_sarif, source_uri


def make_items(root, name="app.py", raw=b"import os\nvalue = 1\n"):
    (root / name).write_bytes(raw)
    plan = SimpleNamespace(id=uuid.uuid4(), version=1, actions=[{
        "title": "Remove unused import", "severity": "low", "strategy": "remove",
        "required_permission": "L2", "rollback_plan": "restore original",
        "patch": {
            "file_path": name, "line_start": 1, "line_end": 1,
            "replacement": "", "original_sha256": hashlib.sha256(raw).hexdigest(),
            "summary": "remove unused os",
        },
    }])
    return evaluate_plan(scan_id=uuid.uuid4(), plan=plan, project_path=root).executable


@pytest.mark.parametrize("name", ["app.py", "hello world.py", "示例.py"])
@pytest.mark.parametrize("raw", [b"import os\nvalue = 1\n", b"import os\nvalue = 1", b"import os"])
def test_export_can_be_applied_by_git(tmp_path, name, raw):
    items = make_items(tmp_path, name, raw)
    patch = render_verified_patch(tmp_path, items)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    applied = subprocess.run(
        ["git", "apply", "-"], input=patch.encode(), cwd=tmp_path,
        capture_output=True, check=False,
    )
    assert applied.returncode == 0, applied.stderr.decode()
    assert (tmp_path / name).read_bytes() == b"".join(raw.splitlines(keepends=True)[1:])


def test_export_rejects_changed_source_and_symlink(tmp_path):
    items = make_items(tmp_path)
    (tmp_path / "app.py").write_text("changed\n")
    with pytest.raises(ConflictError, match="摘要"):
        render_verified_patch(tmp_path, items)
    (tmp_path / "app.py").unlink()
    (tmp_path / "elsewhere.py").write_text("import os\nvalue = 1\n")
    (tmp_path / "app.py").symlink_to(tmp_path / "elsewhere.py")
    with pytest.raises(ConflictError, match="不可用"):
        render_verified_patch(tmp_path, items)


def test_export_rejects_overlapping_changes(tmp_path):
    items = make_items(tmp_path)
    with pytest.raises(ConflictError, match="重叠"):
        render_verified_patch(tmp_path, items + items)


@pytest.mark.parametrize("path", ["/etc/passwd", "../secret", "a/../b", "C:/secret",
                                     "https://example.com/a", "a\\b", "a\nb", "./a", "a//b"])
def test_sarif_rejects_non_repository_paths(path):
    assert source_uri(path) is None


def test_sarif_preserves_provenance_status_and_tool_failure():
    finding = FindingItem(
        id=uuid.uuid4(), scan_id=uuid.uuid4(), category="security", severity="high",
        title="Risk", description="Inspect this", file_path="src/示例 file.py",
        line_start=4, line_end=2, confidence="medium", impact="impact",
        recommended_action="review", source_tool="agent", source_agent="security",
        evidence_kind="inferred", rule_id="B101", status="fixed", created_at=datetime.now(UTC),
    )
    run = AnalyzerRunSummary(
        tool_name="bandit", status="failed", finding_count=0,
    )
    payload = render_sarif([finding], [run], scan_id=str(finding.scan_id), scan_status="completed")
    exported = payload["runs"][0]
    assert exported["invocations"][0]["executionSuccessful"] is False
    result = exported["results"][0]
    assert result["ruleId"] == "agent/B101"
    assert result["level"] == "error"
    assert result["properties"]["evidenceKind"] == "inferred"
    assert result["properties"]["status"] == "fixed"
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "src/%E7%A4%BA%E4%BE%8B%20file.py"
    assert location["region"] == {"startLine": 4}
    assert render_sarif([], [], scan_id="id", scan_status="completed")["runs"][0]["results"] == []
