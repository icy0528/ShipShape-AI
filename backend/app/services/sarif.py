"""SARIF 2.1.0 adapter for the platform's normalized findings.

Uses the public SARIF schema and reviewdog's documented input contract.
No upstream source is copied; see docs/OPEN_SOURCE_REFERENCES.md.
"""

from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
from urllib.parse import quote

from app.schemas.scan import AnalyzerRunSummary, FindingItem

SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
LEVELS = {"critical": "error", "high": "error", "medium": "warning",
          "low": "note", "info": "note"}


def source_uri(path: str | None) -> str | None:
    """Emit only repository-relative URIs, never host paths or remote URLs."""
    if not path or "\\" in path or ":" in path or any(ord(c) < 32 for c in path):
        return None
    parts = path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        return None
    if PurePosixPath(path).is_absolute():
        return None
    return quote(path, safe="/")


def render_sarif(
    findings: list[FindingItem],
    analyzer_runs: list[AnalyzerRunSummary],
    *,
    scan_id: str,
    scan_status: str,
) -> dict:
    """Include every supplied finding, retaining AI provenance and fix status.

    The scan describes the original upload. A verified fix in a separate copy
    therefore remains a result, with its status recorded as a property.
    """
    rules: list[dict] = []
    indices: dict[str, int] = {}
    results: list[dict] = []
    for finding in findings:
        rule_id = f"{finding.source_tool}/{finding.rule_id}"
        if rule_id not in indices:
            indices[rule_id] = len(rules)
            rules.append({
                "id": rule_id,
                "shortDescription": {"text": finding.rule_id},
            })
        uri = source_uri(finding.file_path)
        identity = f"{rule_id}\0{uri or ''}\0{finding.line_start}\0{finding.title}"
        result = {
            "ruleId": rule_id,
            "ruleIndex": indices[rule_id],
            "level": LEVELS[finding.severity],
            "message": {"text": f"{finding.title}\n{finding.description}"},
            "partialFingerprints": {
                "shipshape/v1": hashlib.sha256(identity.encode()).hexdigest(),
            },
            "properties": {
                "findingId": str(finding.id),
                "status": finding.status,
                "severity": finding.severity,
                "confidence": finding.confidence,
                "evidenceKind": finding.evidence_kind,
                "sourceAgent": finding.source_agent,
                "recommendedAction": finding.recommended_action,
            },
        }
        if uri:
            physical: dict = {"artifactLocation": {"uri": uri}}
            if finding.line_start and finding.line_start > 0:
                region = {"startLine": finding.line_start}
                if finding.line_end and finding.line_end >= finding.line_start:
                    region["endLine"] = finding.line_end
                physical["region"] = region
            result["locations"] = [{"physicalLocation": physical}]
        results.append(result)

    # A failed/partial/skipped analyzer must not look like a clean scan.
    complete = scan_status == "completed" and bool(analyzer_runs) and all(
        run.status == "completed" for run in analyzer_runs
    )
    return {
        "$schema": SCHEMA,
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "ShipShape AI", "rules": rules}},
            "invocations": [{"executionSuccessful": complete}],
            "results": results,
            "properties": {
                "scanId": scan_id,
                "scanStatus": scan_status,
                "analyzerRuns": [run.model_dump(mode="json") for run in analyzer_runs],
                "scope": "Original uploaded project; fixes are verified in a separate copy.",
            },
        }],
    }
