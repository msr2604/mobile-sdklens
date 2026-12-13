"""The report interface: what a report (`reports/origin`, `reports/kids`, ...) receives and what
it gives back.

The core runs once. The command line then hands the same ScanResult and a ReportContext to
every report the user picked; each report returns a ReportOutput: a JSON object, Markdown
lines, and SARIF rules and results. Reports register in a table in the command line (like
platform extractors), so a new report is a new module, not a change here.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from sdklens.core.data_reach import BUNDLE_PREFIX, DataReach
from sdklens.core.evidence import Confidence
from sdklens.core.result import ScanResult, SdkFinding
from sdklens.core.source import ComparedSdk, Comparison, Presence
from sdklens.registry.schema import (
    Country,
    CountryList,
    PartyList,
    PartyListEntry,
    PartyListLink,
)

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
    # The scan's date (UTC): facts read more than 12 months before it are marked as such.
    today: date | None = None
    # US government lists that name companies: only the lists the user chose to apply, and
    # every list entry and reviewed link the registry has (sdklens.core.party_lists).
    party_lists: tuple[PartyList, ...] = ()
    party_list_entries: tuple[PartyListEntry, ...] = ()
    party_list_links: tuple[PartyListLink, ...] = ()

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
    markdown: tuple[str, ...]  # the report on its own: Markdown lines from a "## " heading
    rules: tuple[SarifRule, ...] = ()
    results: tuple[SarifResult, ...] = ()
    # For the scan's Markdown, which places a report's parts itself: lines for one SDK's
    # details, by SDK id, and the report-level sections. A report that gives no `context` is
    # added as its whole `markdown`.
    sdk_lines: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    context: tuple[str, ...] | None = None
    result: object = None  # the report's typed result (OriginResult, KidsResult, ...)


class Report(Protocol):
    """A report. `name` is the id users pass to `--reports`."""

    @property
    def name(self) -> str: ...

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput: ...


def visible(result: ScanResult, minimum: Confidence) -> tuple[ScanResult, tuple[str, ...]]:
    """The scan result as shown at `minimum`, and the ids of the SDKs left out.

    An SDK found below `minimum` is treated as not found in every part of the output, not only
    in `findings`: its settings are left out; an age-signal check it would answer says
    `found: false` with `below_min_confidence: true`; in the source comparison it is no longer
    "in both" or "only in the build" (a declared SDK stays, as only in the source, with a
    hint); a framework package that names it no longer links to it; and a privacy manifest in
    its bundle, with the data reach from it, is attributed to the bundle instead."""
    kept: list[SdkFinding] = []
    hidden: list[SdkFinding] = []
    for finding in result.findings:
        (kept if at_least(finding.confidence, minimum) else hidden).append(finding)
    if not hidden:
        return result, ()
    hidden_ids = tuple(f.sdk_id for f in hidden)
    gone = set(hidden_ids)
    age = tuple(
        dataclasses.replace(a, found=False, evidence=(), below_min_confidence=True)
        if a.kind == "sdk" and a.found and a.sdk_id in gone
        else a
        for a in result.age_signals
    )
    comparison = result.comparison
    if comparison is not None:
        compared: list[ComparedSdk] = []
        for item in comparison.sdks:
            if item.sdk_id not in gone:
                compared.append(item)
            elif item.presence is Presence.BOTH:
                compared.append(
                    dataclasses.replace(
                        item,
                        presence=Presence.ONLY_IN_SOURCE,
                        build_version=None,
                        hints=(*item.hints, BELOW_MINIMUM_HINT.format(level=minimum.value)),
                    )
                )
            elif item.presence is Presence.ONLY_IN_SOURCE:
                # The source declares it and the build only hints at it (set up only): the
                # declaration stays in the comparison when the hint is hidden.
                compared.append(item)
        comparison = Comparison(tuple(compared))
    frameworks = tuple(
        dataclasses.replace(
            fw,
            links=tuple(
                dataclasses.replace(link, sdk_id=None, native=False)
                if link.sdk_id in gone
                else link
                for link in fw.links
            ),
        )
        for fw in result.frameworks
    )
    privacy = tuple(
        dataclasses.replace(d, attributed_to=BUNDLE_PREFIX + d.manifest.bundle)
        if d.attributed_to in gone
        else d
        for d in result.privacy_manifests
    )
    reach = tuple(
        dataclasses.replace(r, attributed_to=_bundle_of(r, result))
        if r.attributed_to in gone
        else r
        for r in result.data_reach
    )
    return (
        dataclasses.replace(
            result,
            findings=tuple(kept),
            settings=tuple(s for s in result.settings if s.sdk_id not in gone),
            age_signals=age,
            comparison=comparison,
            frameworks=frameworks,
            privacy_manifests=privacy,
            data_reach=reach,
        ),
        hidden_ids,
    )


BELOW_MINIMUM_HINT = "also found in the finished app, but only below --min-confidence {level}"


def _bundle_of(reach: DataReach, result: ScanResult) -> str:
    """The bundle of the privacy manifest a declaration came from."""
    for declared in result.privacy_manifests:
        if declared.manifest.location == reach.declared_in:
            return BUNDLE_PREFIX + declared.manifest.bundle
    return BUNDLE_PREFIX + reach.attributed_to
