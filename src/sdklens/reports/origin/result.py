"""The origin report's typed result: what other modules (the scan's Markdown and summary) may
read from it. The JSON object (`ReportOutput.data`) is the full record; these types are the
part other code depends on, so a renamed JSON key cannot silently break them."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class OriginSummary:
    """How many SDKs have each owner-chain status, and how many have other marks. The field
    order is the JSON order of `reports.origin.summary`."""

    listed: int
    review: int
    not_listed: int
    parent_unknown: int
    owner_unknown: int
    sources_disagree: int
    possible: int
    listed_possible: int  # of `listed`, how many rest on weak evidence of the SDK only
    review_possible: int
    us_lists: int
    owner_outside_us: int
    stakes: int


@dataclass(frozen=True, slots=True)
class ReviewItem:
    """A listed-country fact the report does not treat as settled."""

    entity: str | None
    name: str
    country: str
    text: str


@dataclass(frozen=True, slots=True)
class Stake:
    value: str  # as the source states it, such as "20.17% of issued shares"
    scope: str | None
    holder: str | None = None
    held: str | None = None
    equity_percent: float | None = None
    votes_percent: float | None = None
    at_or_above: tuple[str, ...] = ()  # list ids whose ownership test the share reaches
    listed_countries: tuple[str, ...] = ()  # codes of holders recorded in a listed country


@dataclass(frozen=True, slots=True)
class OriginSdk:
    sdk_id: str
    name: str
    status: str  # one of STATUSES
    status_text: str
    status_short: str
    detection: str  # "found" or "possible"
    owner_known: bool
    sources_disagree: bool
    listed_codes: tuple[str, ...]  # the listed countries behind `listed` or `review`
    owner_chain: tuple[tuple[str, str], ...]  # (role, company) for owner, parent, ultimate parent
    review: tuple[ReviewItem, ...]
    stakes: tuple[Stake, ...]
    us_list_links: int  # links from a company in its records to a US government list entry
    lines: tuple[str, ...]  # its ownership lines for the scan's per-SDK details (Markdown)


@dataclass(frozen=True, slots=True)
class Question:
    names: tuple[str, ...]  # the SDKs it is about
    text: str
    citation: str


@dataclass(frozen=True, slots=True)
class OriginResult:
    summary: OriginSummary
    sdks: tuple[OriginSdk, ...]
    country_lists: tuple[str, ...]  # labels of the lists applied
    us_lists: tuple[str, ...]  # short names of the US government lists applied
    questions: tuple[Question, ...]

    def sdk(self, sdk_id: str) -> OriginSdk | None:
        return next((s for s in self.sdks if s.sdk_id == sdk_id), None)
