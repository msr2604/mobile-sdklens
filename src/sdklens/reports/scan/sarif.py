"""SARIF 2.1.0 output, for code-scanning tools. One run; the rules and results come from the
reports chosen. Levels are "note" or "warning", never "error": findings are evidence for review.
Results are emitted only where there is something to review (see the reports); each has a
`partialFingerprints` entry built from its rule, SDK and setting, so it keeps its identity
across runs.

An empty result list is not a clean bill: when the scan result says it may have missed
something (parts it could not read, SDKs hidden by --min-confidence, or any note the scan
made), one note-level `sdklens/scan/coverage` result says so. It is a result, with a location,
because that is what code-scanning tools show; they do not show `runs[].properties`.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
from collections.abc import Sequence
from typing import Any

from sdklens.core import NOTE, WARNING, ReportOutput, SarifResult, SarifRule, ScanResult
from sdklens.core.run import INCOMPLETE
from sdklens.core.text import json_safe, visible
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


HELP_URI = "https://github.com/msr2604/mobile-sdklens/blob/main/docs/output-schema.md#sarif"
RULE_COVERAGE = SarifRule(
    "sdklens/scan/coverage",
    "ScanCoverage",
    "What this scan could not read or did not show: unreadable parts, SDKs hidden by "
    "--min-confidence, and the scan's own notes. Few or no results do not show that an app "
    "has no third-party SDKs.",
    HELP_URI,
)
# Unreadable parts and notes quoted in the coverage message; the rest are counted.
MAX_COVERAGE_ITEMS = 5
NOT_PROOF = (
    "sdklens reports only SDKs that are in its registry, and can miss code that a shrinker "
    "renamed or that is loaded at run time. Few or no results do not show that the app has "
    "no third-party SDKs."
)


def _plain(text: str) -> str:
    """Text from a scanned app for a SARIF plain-text message: one line, control characters
    made visible, and `[`, `]` and `\\` escaped so it cannot form an embedded link (SARIF
    2.1.0 3.11.6)."""
    return re.sub(r"([\\\[\]])", r"\\\1", visible(text))


def _some(items: Sequence[str]) -> str:
    shown = " | ".join(_plain(item) for item in items[:MAX_COVERAGE_ITEMS])
    more = len(items) - MAX_COVERAGE_ITEMS
    return shown + (f" | and {more} more (see the JSON or Markdown report)" if more > 0 else "")


def hidden_count(reports: Sequence[ReportOutput], hidden: Sequence[str] = ()) -> int:
    """SDKs left out by --min-confidence: as given, or as the reports chosen recorded it."""
    counts = [int(r.data.get("hidden_below_min_confidence") or 0) for r in reports]
    return max([len(hidden), *counts])


def coverage_result(
    result: ScanResult, reports: Sequence[ReportOutput], hidden: Sequence[str] = ()
) -> SarifResult | None:
    """One note when the scan result carries anything that says the scan may have missed
    SDKs, so that an empty result list is not read as "nothing there". It quotes whatever
    the scan recorded (`unreadable`, `notes`, the run status) instead of a fixed list, so a
    new kind of note shows up here without a change. None when the scan recorded nothing."""
    unreadable = list(result.unreadable)
    incomplete = bool(unreadable) or (result.run is not None and result.run.status == INCOMPLETE)
    below = hidden_count(reports, hidden)
    parts = []
    if unreadable:
        parts.append(
            f"{len(unreadable)} part(s) could not be read, so SDKs only there are missing: "
            f"{_some(unreadable)}."
        )
    if below:
        parts.append(
            f"{below} SDK(s) found below the chosen --min-confidence are hidden and give no "
            "result here."
        )
    if result.notes:
        parts.append(f"Notes from the scan ({len(result.notes)}): {_some(result.notes)}")
    if not parts and not incomplete:
        return None
    head = "This scan is incomplete." if incomplete else "This scan may have missed SDKs."
    return SarifResult(
        RULE_COVERAGE.id,
        NOTE,
        " ".join([head, *parts, NOT_PROOF, "Evidence for review, not legal advice."]),
        {
            "incomplete": incomplete,
            "unreadable": len(unreadable),
            "hidden_below_min_confidence": below,
            "notes": len(result.notes),
        },
    )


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
    hidden: Sequence[str] = (),
) -> dict[str, Any]:
    """`artifacts` are the scanned paths as given (relative where possible); `hidden` the
    SDK ids left out by --min-confidence (when not given, the count the reports recorded)."""
    coverage = coverage_result(result, reports, hidden)
    if coverage is not None:
        scan = ReportOutput("scan", {}, (), (RULE_COVERAGE,), (coverage,))
        reports = [scan, *reports]
    # A rule's default level is the highest level its results have in this run.
    warned = {r.rule_id for report in reports for r in report.results if r.level == WARNING}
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
                "defaultConfiguration": {"level": WARNING if rule.id in warned else NOTE},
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
    hidden: Sequence[str] = (),
) -> str:
    doc = to_sarif(result, tool_version, reports, artifacts, hidden)
    return json_safe(json.dumps(doc, indent=2, ensure_ascii=False)) + "\n"
