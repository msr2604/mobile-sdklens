"""The report interface: what a report (`reports/origin`, `reports/kids`, ...) receives and what
it gives back.

The core runs once. The command line then hands the same ScanResult and a ReportContext to
every report the user picked; each report returns a ReportOutput: a JSON object, Markdown
lines, and SARIF rules and results. Reports register in a table in the command line (like
platform extractors), so a new report is a new module, not a change here.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Protocol

from sdklens.core.evidence import Confidence
from sdklens.core.matcher import ScanResult, SdkFinding
from sdklens.registry.schema import Country, CountryList

# Lowest first. A finding is shown when its level is at or above the minimum.
CONFIDENCE_ORDER: tuple[Confidence, ...] = (
    Confidence.UNKNOWN,
    Confidence.LOW,
    Confidence.MEDIUM,
    Confidence.HIGH,
)

NOTE = "note"  # SARIF levels sdklens uses; it never uses "error": findings are for review
WARNING = "warning"


def at_least(level: Confidence, minimum: Confidence) -> bool:
    return CONFIDENCE_ORDER.index(level) >= CONFIDENCE_ORDER.index(minimum)


@dataclass(frozen=True, slots=True)
class ReportContext:
    """What every report gets besides the scan result."""

    tool_version: str
    countries: tuple[Country, ...] = ()  # every country the registry names
    country_lists: tuple[CountryList, ...] = ()  # only the lists the user chose to apply
    min_confidence: Confidence = Confidence.LOW
    hidden_findings: tuple[str, ...] = ()  # SDK ids left out because of min_confidence

    def country_name(self, code: str) -> str:
        for country in self.countries:
            if country.code == code:
                return country.name
        return code


@dataclass(frozen=True, slots=True)
class SarifRule:
    id: str  # "sdklens/origin/listed-country"
    name: str  # "ListedCountry"
    description: str  # one plain sentence
    help_uri: str | None = None


@dataclass(frozen=True, slots=True)
class SarifResult:
    rule_id: str
    level: str  # NOTE or WARNING
    message: str
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ReportOutput:
    name: str  # the report id: "origin", "kids"
    data: dict[str, Any]  # the JSON object under "reports"
    markdown: tuple[str, ...]  # Markdown lines, starting with a "## " heading
    rules: tuple[SarifRule, ...] = ()
    results: tuple[SarifResult, ...] = ()


class Report(Protocol):
    """A report. `name` is the id users pass to `--reports`."""

    @property
    def name(self) -> str: ...

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput: ...


def visible(result: ScanResult, minimum: Confidence) -> tuple[ScanResult, tuple[str, ...]]:
    """The scan result with findings below `minimum` (and their settings) left out, and the
    ids of the SDKs left out. Everything else stays as it is."""
    kept: list[SdkFinding] = []
    hidden: list[SdkFinding] = []
    for finding in result.findings:
        (kept if at_least(finding.confidence, minimum) else hidden).append(finding)
    if not hidden:
        return result, ()
    hidden_ids = tuple(f.sdk_id for f in hidden)
    return (
        dataclasses.replace(
            result,
            findings=tuple(kept),
            settings=tuple(s for s in result.settings if s.sdk_id not in hidden_ids),
        ),
        hidden_ids,
    )
