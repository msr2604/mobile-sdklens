"""SARIF 2.1.0 output, for code-scanning tools. One run; the rules and results come from the
reports chosen. Levels are "note" or "warning", never "error": findings are evidence for review.
Results are emitted only where there is something to review (see the reports); each has a
`partialFingerprints` entry built from its rule, SDK and setting, so it keeps its identity
across runs.
"""

from __future__ import annotations

import hashlib
import json
import urllib.parse
from collections.abc import Sequence
from typing import Any

from sdklens.core import ReportOutput, SarifResult, ScanResult
from sdklens.core.text import json_safe
from sdklens.reports.scan.render import run_dict

INFORMATION_URI = "https://github.com/msr2604/mobile-sdklens"
FINGERPRINT = "sdklens/v1"
HELP_SUFFIX = (
    " sdklens reads the finished app without running it; it shows evidence for review, not "
    "legal advice, and never decides whether a rule applies."
)


def uri(path: str) -> str:
    """A path as a relative URI reference (SARIF 2.1.0 3.10.2, RFC 3986): spaces, `#`, `%`,
    `?`, control and non-ASCII characters percent-encoded, `/` kept."""
    try:  # a file name read from disk keeps undecodable bytes as surrogates: encode them back
        return urllib.parse.quote(path, safe="/", errors="surrogateescape")
    except UnicodeEncodeError:
        return urllib.parse.quote(path, safe="/", errors="replace")


def fingerprint(result: SarifResult) -> str:
    """Stable across runs: the rule, the SDK and (for settings) the setting key."""
    parts = [result.rule_id, str(result.properties.get("sdk_id", "")),
             str(result.properties.get("setting", ""))]  # fmt: skip
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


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
                "fullDescription": {"text": rule.description + HELP_SUFFIX},
                "help": {"text": rule.description + HELP_SUFFIX},
                "defaultConfiguration": {"level": "note"},
            }
            if rule.help_uri:
                entry["helpUri"] = rule.help_uri
            rules.append(entry)
    uris = [uri(path) for path in artifacts]
    locations = [
        {"physicalLocation": {"artifactLocation": {"uri": u, "index": i}}}
        for i, u in enumerate(uris)
    ]
    results = [
        {
            "ruleId": r.rule_id,
            "ruleIndex": index[r.rule_id],
            "level": r.level,
            "message": {"text": r.message},
            "locations": locations[:1],
            "partialFingerprints": {FINGERPRINT: fingerprint(r)},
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
                        "semanticVersion": tool_version,
                        "informationUri": INFORMATION_URI,
                        "rules": rules,
                    }
                },
                "artifacts": [{"location": {"uri": u}} for u in uris],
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
    return json_safe(json.dumps(doc, indent=2, ensure_ascii=False)) + "\n"
