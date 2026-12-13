"""The kids report's typed result: what other modules (the scan's Markdown and summary) may
read from it. The JSON object (`ReportOutput.data`) is the full record."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class KidsSummary:
    """Counts of the ad, analytics, attribution and tracking SDKs and their settings. The
    field order is the JSON order of `reports.kids.summary`; the last eight fields are the
    setting statuses (sdklens.reports.common.wording.SETTING_STATUSES)."""

    sdks: int
    sdks_possible: int
    sdks_set_up_only: int
    sdks_without_documented_settings: int
    other_sdks: int
    other_settings_checked: int  # settings of the other SDKs: not in the counts below
    other_settings_differ: int
    settings: int
    child_directed_settings: int
    child_directed_checked: int
    checked: int
    not_visible: int
    at_documented_value: int
    differs_from_documented_value: int
    not_found: int
    set_in_code: int
    found_in_source: int
    server_side: int
    unresolved: int
    not_checked: int


@dataclass(frozen=True, slots=True)
class KidsResult:
    summary: KidsSummary
    undocumented: tuple[str, ...]  # names of the SDKs with no documented settings
    min_confidence: str
    hidden_below_min_confidence: int
