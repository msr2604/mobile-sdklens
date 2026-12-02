"""SARIF 2.1.0 output, for code-scanning tools. One run; the rules and results come from the
reports chosen. Levels are "note" or "warning", never "error": findings are evidence for review.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sdklens.core import ReportOutput, ScanResult
from sdklens.reports.scan.render import run_dict

SARIF_VERSION = "2.1.0"
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


def to_sarif(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput],
    artifacts: Sequence[str],
) -> dict[str, Any]:
    """`artifacts` are the scanned paths as given (relative where possible)."""
    rules: list[dict[str, Any]] = []
    index: dict[str, int] = {}
    for report in reports:
        for rule in report.rules:
            if rule.id in index:
                continue
            index[rule.id] = len(rules)
            entry: dict[str, Any] = {
                "id": rule.id,
                "name": rule.name,
                "shortDescription": {"text": rule.description},
                "defaultConfiguration": {"level": "note"},
            }
            if rule.help_uri:
                entry["helpUri"] = rule.help_uri
            rules.append(entry)
    locations = [
        {"physicalLocation": {"artifactLocation": {"uri": path, "index": i}}}
        for i, path in enumerate(artifacts)
    ]
    results = [
        {
            "ruleId": r.rule_id,
            "ruleIndex": index[r.rule_id],
            "level": r.level,
            "message": {"text": r.message},
            "locations": locations[:1],
            "properties": {"report": report.name, **r.properties},
        }
        for report in reports
        for r in report.results
    ]
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "sdklens",
                        "version": tool_version,
                        "rules": rules,
                    }
                },
                "artifacts": [{"location": {"uri": path}} for path in artifacts],
                "results": results,
                "properties": {
                    "app_id": result.identity.app_id,
                    "limits": result.limits,
                    "run": run_dict(result.run),
                },
            }
        ],
    }


def render_sarif(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput],
    artifacts: Sequence[str],
) -> str:
    doc = to_sarif(result, tool_version, reports, artifacts)
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
