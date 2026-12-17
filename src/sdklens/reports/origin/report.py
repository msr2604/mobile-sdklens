"""The origin report: for each SDK found, the companies its registry facts name (grouped by
entity), the countries each named rule picks from the owner chain, and which chosen country
lists name those countries, with sources. Apart from that, the US government lists that name
companies (Commerce Entity List, FCC Covered List, OFAC lists): which companies in the SDK's
records a reviewed registry link ties to an entry on a chosen list (sdklens.core.party_lists).
These never change the country status.

Wording rules: facts and list names only, never a label for a company. The status is set only
by current, counting facts (sdklens.core.ownership.counts); news, low-confidence, historical,
data-controller and publisher facts are shown apart and never set it. The report never says
whether a rule applies, whether a threshold is met, or whether a company is a covered person.
"""

from __future__ import annotations

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib import resources
from typing import Any

from sdklens.core import (
    COUNTRIES,
    COUNTRY_RULES,
    DEFAULT_RULES,
    NOTE,
    Confidence,
    ControlType,
    CountryList,
    Entity,
    Fact,
    FactField,
    ListAuthority,
    Ownership,
    PartyList,
    PartyListMatch,
    ReportContext,
    ReportOutput,
    RuleResult,
    SarifResult,
    SarifRule,
    ScanResult,
    SdkFinding,
    counts,
    gleif_exception,
    ownership,
    party_list_matches,
)
from sdklens.reports.common import link, md
from sdklens.reports.common.wording import SET_UP_SHORT, detection, detection_label, set_up_text
from sdklens.reports.origin.result import (
    OriginResult,
    OriginSdk,
    OriginSummary,
    Question,
    ReviewItem,
    Stake,
)

LISTED = "listed"
REVIEW = "review"
NOT_LISTED = "not_listed"
PARENT_UNKNOWN = "parent_unknown"
OWNER_UNKNOWN = "owner_unknown"
STATUSES = (LISTED, REVIEW, NOT_LISTED, PARENT_UNKNOWN, OWNER_UNKNOWN)

STATUS_TEXT = {
    LISTED: "a country of the owner or one of its parents is on a chosen list",
    REVIEW: "a country on a chosen list appears in this SDK's records, but not as a confirmed, "
    "undisputed country of the owner or its parents: review the facts below",
    NOT_LISTED: "no country recorded for the owner or its parents is on a chosen list",
    PARENT_UNKNOWN: "owner's country is not on a chosen list; parent company or its country "
    "not recorded",
    OWNER_UNKNOWN: "owner or owner's country not recorded in the registry",
}
SHORT_STATUS = {
    LISTED: "on a chosen list",
    REVIEW: "listed country in records: review",
    NOT_LISTED: "no listed country recorded (not a clearance)",
    PARENT_UNKNOWN: "parent not recorded",
    OWNER_UNKNOWN: "owner not recorded",
}

# Per-rule status
RULE_LISTED = "listed"
RULE_REVIEW = "review"  # a listed country, but every fact giving it is disputed
RULE_NOT_LISTED = "not_listed"

# Why an SDK's status is "review": one entry per listed country fact that could not set "listed".
REVIEW_REASON_TEXT = {
    "sources_disagree": "sources disagree about this country",
    "owner_not_confirmed": "recorded for a parent, but no confirmed fact names the owner",
    "outside_owner_chain": "recorded for a company that no confirmed fact puts in the owner chain",
    "unnamed_region": "a chosen list does not name this region separately",
    "stake": "holds, directly or through companies it owns a majority of, a recorded share of "
    "the owner chain at or above the list's ownership test",
}

LIMITS = (
    "Not legal advice; evidence for review. Owner facts come from the sdklens registry, each "
    "with its source, the day it was read and, where known, the date its source describes; "
    "they can be out of date. The report shows which lists name a country; it does not say "
    'that any rule applies to your app or that any company is a covered person. "Not on a '
    'chosen list" describes the recorded facts only: it is not a finding that an SDK or its '
    "owner is outside any rule."
)
HOSTING_CAVEAT = (
    "This SDK can send data to a server the app maker runs; the owner's country may not say "
    "where data goes."
)
RULE_SET_TEXT = (
    "Default rule set: a country counts when it is the country of incorporation or "
    "headquarters of the owner, a parent or the ultimate parent, from current facts that are "
    "not low confidence, not news and not disputed by another source. A listed country in a "
    "disputed fact, or recorded for a company that is not confirmed as part of the owner "
    'chain, gives the status "review" instead.'
)

ROLE_LABEL = {
    FactField.OWNER: "Owner",
    FactField.PARENT: "Parent",
    FactField.ULTIMATE_PARENT: "Ultimate parent",
    FactField.OWNERSHIP_PERCENT: "Ownership",
    FactField.COUNTRY_INCORPORATION: "Country of incorporation",
    FactField.COUNTRY_HQ: "Headquarters country",
    FactField.LEI: "LEI",
    FactField.DATA_CONTROLLER: "Named as data controller",
    FactField.PUBLISHER: "Named as publisher",
}
CONTROL_TEXT = {
    ControlType.EQUITY: "control by shares",
    ControlType.CONTRACTUAL_VIE: "control by contracts (VIE), not shares",
    ControlType.UNKNOWN: "how control works is not stated",
}

HELP_URI = "https://github.com/msr2604/mobile-sdklens/blob/main/docs/output-schema.md#sarif"
RULE_COUNTRY_LIST = SarifRule(
    "sdklens/origin/country-list-match",
    "CountryListMatchInOwnershipRecord",
    "A country named in this SDK's ownership records (owner, parent or ultimate parent) is on "
    "a chosen country list. Evidence for review, not legal advice.",
    HELP_URI,
)
RULE_DISAGREE = SarifRule(
    "sdklens/origin/sources-disagree",
    "OwnershipSourcesDisagree",
    "Sources disagree about this SDK's ownership records; both sides are listed. Evidence for "
    "review, not legal advice.",
    HELP_URI,
)
RULE_OWNER_UNKNOWN = SarifRule(
    "sdklens/origin/owner-not-recorded",
    "OwnerNotRecorded",
    "The registry records no owner, or no country for the owner, of this SDK. Evidence for "
    "review, not legal advice.",
    HELP_URI,
)
RULE_US_LIST = SarifRule(
    "sdklens/origin/us-government-list",
    "CompanyInOwnershipRecordOnUsGovernmentList",
    "A company in this SDK's ownership records (owner, parent, ultimate parent, data controller "
    "or publisher) appears on a chosen US government list, through a reviewed link in the "
    "registry. Evidence for review, not legal advice.",
    HELP_URI,
)
RULE_COUNTRY_REVIEW = SarifRule(
    "sdklens/origin/country-list-review",
    "ListedCountryInRecordsNeedsReview",
    "A country on a chosen country list appears in this SDK's records, but not as a confirmed, "
    "undisputed country of the owner or its parents (sources disagree, the owner is not "
    "confirmed, or the company is outside the owner chain). Evidence for review, not legal "
    "advice.",
    HELP_URI,
)
RULES = (
    RULE_COUNTRY_LIST,
    RULE_COUNTRY_REVIEW,
    RULE_DISAGREE,
    RULE_OWNER_UNKNOWN,
    RULE_US_LIST,
)

US_LISTS_NOTE = (
    "These lists are separate from the country lists and never change the owner-chain country "
    "status. sdklens ties a company to a list entry only through a hand-written link in its "
    "registry, with sources and a written reason; it never matches names automatically, so a "
    "company not shown here may still be on a list. A company is checked when current facts "
    "name it as owner, parent, ultimate parent, data controller or publisher. Appearing on a "
    "list does not by itself mean that using an SDK is unlawful: what a listing means depends "
    "on the list, the facts and the law, which sdklens does not assess. This is evidence for "
    "review, not legal advice."
)
LINK_BASIS_TEXT = {
    "identifier": "the entry gives a registration number, tax ID or LEI that the company's own "
    "record also gives",
    "company_statement": "the listed name is the company's full legal name, and the company says "
    "in its own filing that it is the listed party",
    "name_and_group": "the entry names a parent and its subsidiary, and the companies' own filings "
    "give the same full names and the same relation",
    "name_and_address": "the listed name and street address match the company's published name "
    "and registered address",
    "name_and_city": "the listed name is the company's full legal name, and the listed city "
    "matches its published address",
    "same_name_as_linked_entry": "the list gives only names; the listed name is letter for letter "
    "the name of another US list entry that is tied to the same company by a registration number",
}


# --- data file -----------------------------------------------------------------------------


@cache
def rule_data() -> dict[str, Any]:
    text = resources.files("sdklens.reports.origin").joinpath("data/doj_rule.toml")
    return tomllib.loads(text.read_text("utf-8"))


def _list_info(list_id: str) -> dict[str, Any]:
    for info in rule_data()["list_info"]:
        if info["id"] == list_id:
            return dict(info)
    return {}


def list_label(country_list: CountryList) -> str:
    return str(_list_info(country_list.id).get("label") or f"{country_list.citation} list")


# --- building ------------------------------------------------------------------------------


def _date(value: object) -> str | None:
    return value.isoformat() if value is not None and hasattr(value, "isoformat") else None


CORRECTIONS_URL = "https://github.com/msr2604/mobile-sdklens/blob/main/CORRECTIONS.md"
STALE_AFTER_DAYS = 365  # as the registry validator: a fact read longer ago is re-checked


def _source(fact: Fact, today: date | None) -> dict[str, Any]:
    return {
        "url": fact.source_url,
        "source_type": fact.source_type.value,
        "retrieved": fact.retrieved.isoformat(),
        "as_of": _date(fact.as_of),
        "confidence": fact.confidence.value,
        # The source was last read more than 12 months before this scan.
        "stale": today is not None and (today - fact.retrieved).days > STALE_AFTER_DAYS,
    }


DOJ_LIST = "doj_28cfr202_601"
_DATA_DEAL_CATEGORIES = ("ads", "attribution")  # SDKs whose business is usually the data
MAJORITY = 50.0  # a holder of this share of a company holds what that company holds


def _countries_of(entity: Entity | None) -> list[str]:
    """The countries in an entity's current counting country facts, first-seen order."""
    if entity is None:
        return []
    return list(
        dict.fromkeys(
            f.value
            for f in entity.facts
            if f.field in (FactField.COUNTRY_INCORPORATION, FactField.COUNTRY_HQ) and counts(f)
        )
    )


def _majority_holders(
    holder: Entity | None, stakes: Sequence[Fact], owned: Ownership
) -> list[tuple[Fact, Entity | None]]:
    """The companies above `holder` that each own a majority of the shares of the one below,
    nearest first: they hold the stake through it."""
    out: list[tuple[Fact, Entity | None]] = []
    seen: set[str] = set()
    while holder is not None and holder.entity_id and holder.entity_id not in seen:
        seen.add(holder.entity_id)
        above = next(
            (
                g
                for g in stakes
                if g.held_id == holder.entity_id and (g.equity_percent or 0) >= MAJORITY
            ),
            None,
        )
        if above is None:
            break
        holder = owned.entity_of(above)
        out.append((above, holder))
    return out


def _stakes(owned: Ownership, context: ReportContext) -> list[dict[str, Any]]:
    """Current stakes in a company of the owner chain that reach a chosen list's ownership
    test (20 percent for PADFA, 50% for the DOJ rule) by share, or give a majority of the
    votes. A stake is followed up through companies that own a majority of its holder, and
    each holder's recorded countries are shown. Nothing is added up; the stake is as the
    source states it, and where a person lives is never recorded."""
    chosen = {c.id for c in context.country_lists}
    tests = [t for t in rule_data()["ownership_test"] if t["list"] in chosen]
    stakes = [f for f in owned.facts if f.field is FactField.OWNERSHIP_PERCENT and counts(f)]
    chain = {e.entity_id for e in owned.entities if e.roles and e.entity_id}
    out = []
    for fact in stakes:
        if fact.held_id is not None and fact.held_id not in chain:
            continue  # a link above a holder (shown with the stake it leads to), or elsewhere
        equity, votes = fact.equity_percent, fact.votes_percent
        met = [t["list"] for t in tests if equity is not None and equity >= t["percent"]]
        majority_votes = votes is not None and votes > MAJORITY
        if not met and not majority_votes:
            continue
        holder = owned.entity_of(fact)
        levels = [(fact, holder), *_majority_holders(holder, stakes, owned)]
        holders: list[dict[str, Any]] = [
            {
                "holder": g.holder,
                "holder_type": g.holder_type.value if g.holder_type else None,
                "equity_percent": g.equity_percent,
                "countries": _countries_of(e),
            }
            for g, e in levels
        ]
        names = [e.name if e else g.holder for g, e in levels]  # as review reasons name them
        listed = [
            {"list": i, "holder": name, "country": code}
            for i in met
            for h, name in zip(holders, names, strict=True)
            for code in h["countries"]
            if code in _list_countries(i, context)
        ]
        out.append(
            {
                "holder": fact.holder,
                "holder_type": fact.holder_type.value if fact.holder_type else None,
                "held": fact.held,
                "equity_percent": equity,
                "votes_percent": votes,
                "value": fact.value,
                "scope": fact.scope,
                "countries": holders[0]["countries"],
                "through": holders[1:],  # companies that hold the stake through the holder
                "at_or_above": met,
                "listed_holder": listed,
                "majority_votes": majority_votes,
                "source": _source(fact, context.today),
            }
        )
    return out


def _list_countries(list_id: str, context: ReportContext) -> frozenset[str]:
    for c in context.country_lists:
        if c.id == list_id:
            return frozenset(c.countries)
    return frozenset()


def _disputed(fact: Fact, owned: Ownership) -> bool:
    return bool(fact.conflicts_with) or (fact.id is not None and fact.id in owned.disputed)


def _entity_name(owned: Ownership, fact: Fact) -> str | None:
    entity = owned.entity_of(fact)
    return entity.name if entity else None


def _lists_for(code: str, chosen: Sequence[CountryList]) -> list[str]:
    return [c.id for c in chosen if code in c.countries]


def _fact_entry(fact: Fact, owned: Ownership, context: ReportContext) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": fact.id,
        "field": fact.field.value,
        "value": fact.value,
        "statement": fact.statement,
        "scope": fact.scope,
        "entity": _entity_name(owned, fact),
        "entity_id": fact.entity_id,
        "control_type": fact.control_type.value if fact.control_type else None,
        "valid_from": _date(fact.valid_from),
        "valid_to": _date(fact.valid_to),
        "valid_to_approx": fact.valid_to_approx,
        "disputed": _disputed(fact, owned),
        "note": fact.note,
        "source": _source(fact, context.today),
    }
    if fact.field in (FactField.COUNTRY_INCORPORATION, FactField.COUNTRY_HQ):
        entry["name"] = context.country_name(fact.value)
        entry["lists"] = _lists_for(fact.value, context.country_lists)
    return entry


def _chain(owned: Ownership, today: date | None) -> list[dict[str, Any]]:
    """Current counting owner-chain facts, owner first, grouped when several sources state
    the same thing."""
    entries: dict[tuple[str, str, str | None, str | None], dict[str, Any]] = {}
    for wanted in (*(FactField.OWNER, FactField.PARENT, FactField.ULTIMATE_PARENT),
                   FactField.OWNERSHIP_PERCENT):  # fmt: skip
        for fact in owned.facts:
            if fact.field is not wanted or not counts(fact):
                continue
            control = fact.control_type.value if fact.control_type else None
            key = (fact.field.value, fact.value, fact.scope, control)
            entry = entries.get(key)
            if entry is None:
                entry = entries[key] = {
                    "role": fact.field.value,
                    "value": fact.value,
                    "scope": fact.scope,
                    "entity": _entity_name(owned, fact),
                    "entity_id": fact.entity_id,
                    # Set when the value names no company: GLEIF's reason for naming no parent.
                    "gleif_exception": gleif_exception(fact.value),
                    "control_type": control,
                    "note": fact.note,
                    "disputed": False,
                    "sources": [],
                }
            entry["sources"].append(_source(fact, today))
            entry["disputed"] = entry["disputed"] or _disputed(fact, owned)
    return list(entries.values())


def _rule_entry(result: RuleResult, owned: Ownership, context: ReportContext) -> dict[str, Any]:
    chosen = context.country_lists
    countries = [
        {
            "code": code,
            "name": context.country_name(code),
            "lists": _lists_for(code, chosen),
            # Every fact giving this country at this level is disputed by another source.
            "disputed": all(_disputed(f, owned) for f in result.facts if f.value == code),
        }
        for code in result.countries
    ]
    if result.state != COUNTRIES:
        status = result.state
    elif any(c["lists"] and not c["disputed"] for c in countries):
        status = RULE_LISTED
    elif any(c["lists"] for c in countries):
        status = RULE_REVIEW
    else:
        status = RULE_NOT_LISTED
    names = [e.name for key in result.entities if (e := owned.entity(key))]
    return {
        "rule": result.rule.id,
        "text": result.rule.text,
        "entities": names,
        "countries": countries,
        "status": status,
    }


def _status(
    sdk_known: bool,
    rules: list[dict[str, Any]],
    rule_set: Sequence[str],
    listed_in_records: bool = False,
) -> str:
    """The SDK's status, most serious first.

    `listed`: a confirmed owner exists and a rule picks a listed country from a fact no other
    source disputes. `review`: not that, but some current counting country fact in the SDK's
    records (`listed_in_records`) names a listed country: a disputed fact, a parent's country
    when the owner is not confirmed, or a company outside the owner chain. News and
    low-confidence facts never set a status. Only then the "not recorded" and "not listed"
    answers.
    """
    if not sdk_known:
        return OWNER_UNKNOWN
    used = [r for r in rules if r["rule"] in rule_set]
    by_id = {r["rule"]: r for r in used}
    owner = [by_id[i] for i in ("owner_incorporation", "owner_hq") if i in by_id]
    has_owner = bool(owner) and not all(r["status"] == "no_entity" for r in owner)
    if has_owner and any(r["status"] == RULE_LISTED for r in used):
        return LISTED
    if listed_in_records:
        return REVIEW
    if not has_owner or not any(r["countries"] for r in owner):
        return OWNER_UNKNOWN
    parents = [r for r in used if not r["rule"].startswith("owner_")]
    if not any(r["countries"] for r in parents):
        return PARENT_UNKNOWN
    return NOT_LISTED


def _review_reasons(owned: Ownership, context: ReportContext) -> list[dict[str, Any]]:
    """Every counting country fact naming a listed country, with why it did not set "listed"."""
    out: dict[tuple[str, str, str | None], dict[str, Any]] = {}
    for fact in owned.facts:
        if not counts(fact) or fact.field not in (
            FactField.COUNTRY_INCORPORATION,
            FactField.COUNTRY_HQ,
        ):
            continue
        lists = _lists_for(fact.value, context.country_lists)
        entity = owned.entity_of(fact)
        text = None
        if not lists:
            # A region a chosen list does not name separately (Hong Kong under PADFA): the
            # list's text does not settle it, so it is never "not listed" without a word.
            unnamed = [
                (c.id, _list_info(c.id).get("unnamed_region_note"))
                for c in context.country_lists
                if fact.value in _list_info(c.id).get("unnamed_regions", [])
            ]
            if not unnamed:
                continue
            lists, reason, text = [i for i, _ in unnamed], "unnamed_region", unnamed[0][1]
        elif entity is None or not entity.roles:
            reason = "outside_owner_chain"
        elif _disputed(fact, owned):
            reason = "sources_disagree"
        else:
            reason = "owner_not_confirmed"
        name = entity.name if entity else fact.scope
        out.setdefault(
            (reason, fact.value, name),
            {
                "reason": reason,
                "text": text or REVIEW_REASON_TEXT[reason],
                "country": fact.value,
                "name": context.country_name(fact.value),
                "entity": name,
                "lists": lists,
            },
        )
    return list(out.values())


def _stake_reasons(
    stakes: Sequence[dict[str, Any]], context: ReportContext
) -> list[dict[str, Any]]:
    """A recorded stake at or above a chosen list's ownership test, held directly or through
    majority-owned companies by a company recorded in a country on that list."""
    out: dict[tuple[str, str | None], dict[str, Any]] = {}
    for stake in stakes:
        for hit in stake["listed_holder"]:
            entry = out.setdefault(
                (hit["country"], hit["holder"]),
                {
                    "reason": "stake",
                    "text": REVIEW_REASON_TEXT["stake"],
                    "country": hit["country"],
                    "name": context.country_name(hit["country"]),
                    "entity": hit["holder"],
                    "lists": [],
                },
            )
            if hit["list"] not in entry["lists"]:
                entry["lists"].append(hit["list"])
    return list(out.values())


def _drop_explained(review: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A company outside the owner chain whose stake reaches a test is already explained by
    the stake: keep that one reason."""
    staked = {(r["country"], r["entity"]) for r in review if r["reason"] == "stake"}
    return [
        r
        for r in review
        if not (r["reason"] == "outside_owner_chain" and (r["country"], r["entity"]) in staked)
    ]


def _hosting(item: SdkFinding, owned: Ownership) -> dict[str, Any] | None:
    hosting = item.sdk.hosting
    if hosting is None:
        return None
    return {
        "modes": [m.value for m in hosting.modes],
        "statement": hosting.statement,
        "source_url": hosting.source_url,
        "retrieved": hosting.retrieved.isoformat(),
        "caveat": HOSTING_CAVEAT if owned.hosting_caveat else None,
    }


def _sdk(item: SdkFinding, context: ReportContext) -> dict[str, Any]:
    sdk = item.sdk
    owned = ownership(sdk)
    known = not sdk.owner_unknown
    rules = [_rule_entry(r, owned, context) for r in owned.rules] if known else []
    stakes = _stakes(owned, context) if known else []
    review = _stake_reasons(stakes, context) + (_review_reasons(owned, context) if known else [])
    review = _drop_explained(review)
    status = _status(known, rules, DEFAULT_RULES, bool(review))
    if status == LISTED:
        # The lists named by the undisputed countries that set the status.
        review = []
        listed_lists = list(
            dict.fromkeys(
                list_id
                for r in rules
                if r["rule"] in DEFAULT_RULES
                for c in r["countries"]
                if not c["disputed"]
                for list_id in c["lists"]
            )
        )
    else:  # "review": the lists named by the facts to review; any other status: none
        listed_lists = list(dict.fromkeys(i for r in review for i in r["lists"]))
    facts = owned.facts if known else ()
    countries = [
        _fact_entry(f, owned, context)
        for f in facts
        if f.field in (FactField.COUNTRY_INCORPORATION, FactField.COUNTRY_HQ) and counts(f)
    ]
    reported = [
        _fact_entry(f, owned, context)
        for f in facts
        if not f.historical and not counts(f)
        and f.field not in (FactField.DATA_CONTROLLER, FactField.PUBLISHER)
    ]  # fmt: skip
    others = [
        _fact_entry(f, owned, context)
        for f in facts
        if not f.historical and f.field in (FactField.DATA_CONTROLLER, FactField.PUBLISHER)
    ]
    matches = (
        party_list_matches(
            owned, context.party_lists, context.party_list_entries, context.party_list_links
        )
        if known
        else ()
    )
    return {
        "sdk_id": item.sdk_id,
        "name": sdk.name,
        "category": sdk.category,
        "confidence": item.confidence.value,
        "detection": detection(item.confidence),
        "set_up_only": item.set_up_only,
        "status": status,
        "status_text": STATUS_TEXT[status],
        "status_short": SHORT_STATUS[status],
        "rule_set": list(DEFAULT_RULES),
        "lists": listed_lists,
        "review": review,
        "owner_known": known,
        "sources_disagree": owned.sources_disagree,
        "vie": [{"parent": v.parent, "scope": v.scope} for v in owned.vie],
        "hosting": _hosting(item, owned),
        "rules": rules,
        "owner_chain": _chain(owned, context.today) if known else [],
        # The owner's recorded country (incorporation or headquarters) is not only the US.
        "owner_outside_us": any(
            c["code"] != "US"
            for r in rules
            if r["rule"].startswith("owner_")
            for c in r["countries"]
        ),
        "stakes": stakes,
        "countries": countries,
        "reported": reported,
        "other_entities": others,
        "historical": [_fact_entry(f, owned, context) for f in facts if f.historical],
        "us_lists": [_us_match(m, context) for m in matches],
    }


# --- US government lists ---------------------------------------------------------------------

ROLE_PHRASE = {
    "owner": "The owner, {name},",
    "parent": "The owner's parent, {name},",
    "ultimate_parent": "The owner's ultimate parent, {name},",
    "data_controller": "{name}, named as a data controller for this SDK,",
    "publisher": "{name}, named as this SDK's publisher,",
}
# When every fact giving that role is scoped (a region, or the company a parent fact is
# about), the sentence says so: "The owner, X, for Chinese-mainland accounts, appears ...".
SCOPE_PHRASE = {
    "owner": " for {scope},",
    "parent": " as parent of {scope},",
    "ultimate_parent": " as ultimate parent of {scope},",
    "data_controller": " for {scope},",
    "publisher": " for {scope},",
}


def _role_scope(m: PartyListMatch) -> str | None:
    """The scope of the role, when every fact giving it has one; else None (unscoped)."""
    scopes = [f.scope for f in m.role_facts]
    if not scopes or not all(scopes):
        return None
    return "; ".join(dict.fromkeys(s for s in scopes if s))


def _stale(read: date, today: date | None) -> bool:
    return today is not None and (today - read).days > STALE_AFTER_DAYS


def _listing_text(m: PartyListMatch, authority: ListAuthority | None) -> str:
    """`84 FR 22961, 2019-05-21` or `OFAC record 32087; programs CMIC-EO13959; listed
    2021-06-03`: where the entry was published, as its list cites it."""
    entry = m.entry
    if authority is ListAuthority.OFAC:
        parts = []
        if entry.record_id:
            parts.append(f"OFAC record {entry.record_id}")
        if entry.programs:
            parts.append(f"programs {', '.join(entry.programs)}")
        if entry.listed_on:
            parts.append(f"listed {entry.listed_on.isoformat()}")
        return "; ".join(parts)
    return "; ".join(f"{c.cite}, {c.published.isoformat()}" for c in entry.citations)


def _us_match(m: PartyListMatch, context: ReportContext) -> dict[str, Any]:
    chosen = {c.id: c for c in context.party_lists}
    lists = [chosen[i] for i in m.lists]
    authority = lists[0].authority if lists else None
    names = " and the ".join(c.short_name for c in lists)
    listing = _listing_text(m, authority)
    scope = _role_scope(m)
    text = (
        ROLE_PHRASE[m.role].format(name=m.entity_name)
        + (SCOPE_PHRASE[m.role].format(scope=scope) if scope else "")
        + f" appears on the {names} as '{m.entry.listed_name}'"
        + (f" ({listing})" if listing else "")
        + "."
        + (f" {m.entry.company_response}" if m.entry.company_response else "")
    )
    entry = m.entry
    return {
        "entity": m.entity_name,
        "entity_id": m.entity_id,
        "role": m.role,
        "roles": list(m.roles),
        "lists": list(m.lists),
        "role_scope": scope,
        "role_sources": [
            {
                "source_url": f.source_url,
                "retrieved": f.retrieved.isoformat(),
                "as_of": _date(f.as_of),
                "old": _stale(f.as_of or f.retrieved, context.today),
            }
            for f in m.role_facts
        ],
        "text": text,
        "entry": {
            "id": entry.id,
            "listed_name": entry.listed_name,
            "aliases": list(entry.aliases),
            "addresses": list(entry.addresses),
            "identifiers": list(entry.identifiers),
            "listed_under": entry.listed_under,
            "citations": [
                {
                    "kind": c.kind.value,
                    "cite": c.cite,
                    "date": c.published.isoformat(),
                    "document": c.document,
                    "url": c.url,
                }
                for c in entry.citations
            ],
            "record_id": entry.record_id,
            "programs": list(entry.programs),
            "listed_on": _date(entry.listed_on),
            "note": entry.note,
            "source": {
                "url": entry.source_url,
                "retrieved": entry.retrieved.isoformat(),
                "as_of": _date(entry.as_of),
                "stale": _stale(entry.retrieved, context.today),
            },
        },
        "link": {
            "basis": m.link.basis.value,
            "basis_text": LINK_BASIS_TEXT[m.link.basis.value],
            "statement": m.link.statement,
            "source_urls": list(m.link.source_urls),
            "retrieved": m.link.retrieved.isoformat(),
            "stale": _stale(m.link.retrieved, context.today),
        },
    }


def _us_list(c: PartyList) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "short_name": c.short_name,
        "authority": c.authority.value,
        "legal_basis": c.legal_basis,
        "about": c.about,
        "source_url": c.source_url,
        "retrieved": c.retrieved.isoformat(),
        "as_of": _date(c.as_of),
        "note": c.note,
    }


def _doj_context(
    result: ScanResult, context: ReportContext, sdks: Sequence[dict[str, Any]]
) -> dict[str, Any] | None:
    """The DOJ data rule's thresholds, only when the DOJ list is chosen and an SDK found has
    a country on it in its records (status "listed" or "review")."""
    data = rule_data()
    bulk = data["bulk"]
    if not any(c.id == bulk["list"] for c in context.country_lists):
        return None
    triggered = [s["sdk_id"] for s in sdks if bulk["list"] in s["lists"]]
    if not triggered:
        return None
    categories = []
    for t in data["threshold"]:
        reached = [
            {"category": r.category, "label": r.label, "attributed_to": r.attributed_to}
            for r in result.data_reach
            if r.category in t["reach"]
        ]
        categories.append(
            {
                "id": t["id"],
                "label": t["label"],
                "more_than": t["more_than"],
                "counted": t["counted"],
                "app_can_reach": bool(reached),
                "reach": reached,
                "note": t.get("note"),
                "definition": t["definition"],
                "definition_url": t["definition_url"],
            }
        )
    return {
        "sdks": triggered,
        "intro": bulk["intro"],
        "counting": bulk["counting"],
        "cannot_know": bulk["cannot_know"],
        "citation": bulk["citation"],
        "source_url": bulk["source_url"],
        "retrieved": bulk["retrieved"].isoformat(),
        "categories": categories,
        "other": [
            {
                "id": o["id"],
                "text": o["text"],
                "citation": o["citation"],
                "source_url": o["source_url"],
                "retrieved": o["retrieved"].isoformat(),
            }
            for o in data["other"]
        ],
    }


def _country_list(c: CountryList) -> dict[str, Any]:
    info = _list_info(c.id)
    return {
        "id": c.id,
        "label": list_label(c),
        "citation": info.get("citation", c.citation),
        "countries": list(c.countries),
        "note": info.get("note", ""),
        "source_url": info.get("source_url", c.source_url),
        "retrieved": _date(info.get("retrieved")) or c.retrieved.isoformat(),
        "unnamed_regions": list(info.get("unnamed_regions", [])),
        "unnamed_region_note": info.get("unnamed_region_note"),
    }


def _questions(
    sdks: Sequence[dict[str, Any]], data: dict[str, Any], chosen: set[str]
) -> list[dict[str, Any]]:
    """The questions that go with what this scan found, each with the SDKs it is about. They
    are questions for counsel and vendors: the report never answers them."""

    def on_doj(sdk: dict[str, Any]) -> bool:
        return sdk["status"] in (LISTED, REVIEW) and DOJ_LIST in sdk["lists"]

    about = {
        "listed": [s for s in sdks if on_doj(s)],
        "foreign_owner": [
            s for s in sdks if s["category"] in _DATA_DEAL_CATEGORIES and s["owner_outside_us"]
        ],
        "vendor": [
            s
            for s in sdks
            if on_doj(s) and s["category"] not in (*_DATA_DEAL_CATEGORIES, "payments")
        ],
        "payments": [s for s in sdks if on_doj(s) and s["category"] == "payments"],
        "stake": [s for s in sdks if s["stakes"]],
    }
    out = []
    for q in data["question"]:
        found = about.get(q["when"], [])
        if not found or (q["when"] != "stake" and DOJ_LIST not in chosen):
            continue
        out.append(
            {
                "when": q["when"],
                "sdks": [s["sdk_id"] for s in found],
                "names": [s["name"] for s in found],
                "text": q["text"],
                "citation": q["citation"],
                "source_url": q["source_url"],
                "retrieved": q["retrieved"].isoformat(),
            }
        )
    return out


def build_data(result: ScanResult, context: ReportContext) -> dict[str, Any]:
    sdks = [_sdk(item, context) for item in result.findings]
    chosen = {c.id for c in context.country_lists}
    doj = _doj_context(result, context, sdks)
    data = rule_data()
    return {
        "limits": LIMITS,
        "corrections_url": CORRECTIONS_URL,
        "min_confidence": context.min_confidence.value,
        "hidden_below_min_confidence": len(context.hidden_findings),
        "rule_set": {"id": "default", "rules": list(DEFAULT_RULES), "text": RULE_SET_TEXT},
        "rules": [{"id": r.id, "text": r.text} for r in COUNTRY_RULES],
        "country_lists": [_country_list(c) for c in context.country_lists],
        "us_lists": [_us_list(c) for c in context.party_lists],
        "us_lists_note": US_LISTS_NOTE,
        "ownership_tests": [
            {
                "list": t["list"],
                "percent": t["percent"],
                "text": t["text"],
                "citation": t["citation"],
                "source_url": t["source_url"],
                "retrieved": t["retrieved"].isoformat(),
            }
            for t in data["ownership_test"]
            if t["list"] in chosen
        ],
        "determination_note": data["determination_note"],
        "summary": {
            **{status: sum(s["status"] == status for s in sdks) for status in STATUSES},
            "sources_disagree": sum(s["sources_disagree"] for s in sdks),
            "possible": sum(s["detection"] == "possible" for s in sdks),
            # A status is about the SDK's owner, not about how sure the scan is that the SDK
            # is in the app. These say how many of the counts above rest on weak evidence only.
            "listed_possible": sum(
                s["status"] == LISTED and s["detection"] == "possible" for s in sdks
            ),
            "review_possible": sum(
                s["status"] == REVIEW and s["detection"] == "possible" for s in sdks
            ),
            "us_lists": sum(bool(s["us_lists"]) for s in sdks),
            "owner_outside_us": sum(s["owner_outside_us"] for s in sdks),
            "stakes": sum(bool(s["stakes"]) for s in sdks),
        },
        "questions": _questions(sdks, data, chosen),
        "stake_note": data["stake_note"],
        "sdks": sdks,
        "doj_context": doj,
        "doj_not_shown": None
        if doj or "doj_28cfr202_601" not in chosen
        else data["bulk"]["not_shown"],
    }


# --- SARIF ---------------------------------------------------------------------------------


def _sarif(data: dict[str, Any]) -> tuple[SarifResult, ...]:
    """Results only where there is something to review: a country on a chosen list (in the
    owner chain, or elsewhere in the records), sources that disagree, or no owner recorded.
    SDKs whose recorded countries are on no list get no result. Every result is a note."""
    labels = {c["id"]: c["label"] for c in data["country_lists"]}
    out = []
    for sdk in data["sdks"]:
        props = {
            "sdk_id": sdk["sdk_id"],
            "confidence": sdk["confidence"],
            "set_up_only": sdk["set_up_only"],
        }
        name = sdk["name"]
        if sdk["set_up_only"]:
            name += f" ({SET_UP_SHORT}: the app is set up for it)"
        elif sdk["detection"] == "possible":
            name += " (possible: only weak evidence that it is in the app)"
        if sdk["status"] == LISTED:
            names = ", ".join(labels.get(i, i) for i in sdk["lists"])
            out.append(
                SarifResult(
                    RULE_COUNTRY_LIST.id,
                    NOTE,
                    f"{name}: a country named in its ownership records is on the "
                    f"{names}. Evidence for review, not legal advice.",
                    {**props, "lists": sdk["lists"], "status": sdk["status"]},
                )
            )
        if sdk["status"] == REVIEW:
            names = ", ".join(labels.get(i, i) for i in sdk["lists"])
            out.append(
                SarifResult(
                    RULE_COUNTRY_REVIEW.id,
                    NOTE,
                    f"{name}: a country on the {names} appears in its records, but not as a "
                    "confirmed, undisputed country of the owner or its parents. Evidence for "
                    "review, not legal advice.",
                    {
                        **props,
                        "lists": sdk["lists"],
                        "status": sdk["status"],
                        "reasons": list(dict.fromkeys(r["reason"] for r in sdk["review"])),
                    },
                )
            )
        if sdk["status"] == OWNER_UNKNOWN:
            out.append(
                SarifResult(
                    RULE_OWNER_UNKNOWN.id,
                    NOTE,
                    f"{name}: the registry records no owner, or no owner country. "
                    "Evidence for review, not legal advice.",
                    props,
                )
            )
        if sdk["us_lists"]:
            out.append(
                SarifResult(
                    RULE_US_LIST.id,
                    NOTE,
                    f"{name}: "
                    + " ".join(m["text"] for m in sdk["us_lists"])
                    + " Evidence for review, not legal advice.",
                    {
                        **props,
                        "us_lists": list(
                            dict.fromkeys(i for m in sdk["us_lists"] for i in m["lists"])
                        ),
                        "entries": [m["entry"]["id"] for m in sdk["us_lists"]],
                    },
                )
            )
        if sdk["sources_disagree"]:
            out.append(
                SarifResult(
                    RULE_DISAGREE.id,
                    NOTE,
                    f"{name}: sources disagree about its ownership records; both sides "
                    "are listed. Evidence for review, not legal advice.",
                    props,
                )
            )
    return tuple(out)


# --- Markdown ------------------------------------------------------------------------------


def source_md(source: dict[str, Any]) -> str:
    """`gleif.org (registry, read 2026-12-01, reported as of 2025-01-01, fact confidence high)`"""
    kind = str(source["source_type"]).replace("_", " ")
    parts = [kind, f"read {source['retrieved']}"]
    if source.get("as_of"):
        parts.append(f"reported as of {source['as_of']}")
    parts.append(f"fact confidence {source['confidence']}")
    text = f"{link(str(source['url']))} ({', '.join(md(p) for p in parts)})"
    if source.get("stale"):
        text += " **(last checked more than 12 months before this scan)**"
    return text


def _when(entry: dict[str, Any]) -> str:
    start, end = entry.get("valid_from"), entry.get("valid_to")
    if end and entry.get("valid_to_approx"):
        return f"last seen {end}" + (f"; from {start}" if start else "")
    if start and end:
        return f"from {start} to {end}"
    if end:
        return f"until {end}"
    return f"from {start}" if start else ""


def _country_text(code: str, name: str, lists: Sequence[str], data: dict[str, Any]) -> str:
    text = f"{md(code)} ({md(name)})"
    labels = [c["label"] for c in data["country_lists"] if c["id"] in lists]
    if labels:
        text += f", **on the {' and '.join(labels)}**"
    for c in data["country_lists"]:
        if code in c["unnamed_regions"] and c["id"] not in lists and c["unnamed_region_note"]:
            text += f" ({md(c['unnamed_region_note'])})"
    return text


def _stop(line: str) -> str:
    """`line` ending in one full stop (a value such as "Pushwoosh Inc." already has one)."""
    return line if line.endswith(".") else line + "."


def _country_lines(
    sdk: dict[str, Any], entity: str | None, data: dict[str, Any], shown: set[int]
) -> list[str]:
    """The entity's country facts, each with its own source (and, where sources disagree, its
    statement), so the source of every fact that sets the status is visible."""
    out = []
    for i, c in enumerate(sdk["countries"]):
        if c["entity"] != entity or i in shown:
            continue
        shown.add(i)
        kind = "Incorporated" if c["field"] == FactField.COUNTRY_INCORPORATION.value else "HQ"
        line = f"  - {kind}: {_country_text(c['value'], c['name'], c['lists'], data)}"
        if c.get("scope"):
            line += f" ({md(c['scope'])})"
        line = _stop(line) + f" Source: {source_md(c['source'])}."
        if sdk["sources_disagree"] or c["disputed"]:
            line += f" Statement: {md(c['statement'])}"
        if c["disputed"]:
            line += " **Sources disagree on this.**"
        out.append(line)
    return out


_NOTE_SOURCES = {"government", "news"}  # a filing or article about something else: show why


_GLEIF_REASONS = {
    "NON_CONSOLIDATING": "the parent does not consolidate it in its accounts",
    "NO_LEI": "the parent has no LEI",
    "NATURAL_PERSONS": "it is controlled by natural persons",
    "NON_PUBLIC": "the parent's identity is not disclosed",
    "NO_KNOWN_PERSON": "no known controlling person",
}


def _chain_md(sdk: dict[str, Any], data: dict[str, Any]) -> list[str]:
    out = []
    shown: set[int] = set()
    for e in sdk["owner_chain"]:
        role = FactField(e["role"])
        code_ = gleif_exception(e["value"])
        if code_:
            # Not a company: GLEIF's reason for naming no parent.
            whose = f"{md(e['scope'])}'s" if e["scope"] else "the company's"
            out.append(
                _stop(
                    f"- {ROLE_LABEL[role]}: GLEIF names none; its reporting exception for "
                    f"{whose} {ROLE_LABEL[role].lower()} is {md(code_)}"
                    + (f" ({_GLEIF_REASONS[code_]})" if code_ in _GLEIF_REASONS else "")
                )
                + " Source: "
                + "; ".join(source_md(s) for s in e["sources"])
                + "."
            )
            continue
        line = f"- {ROLE_LABEL[role]}: {md(e['value'])}"
        extras = [md(e["scope"])] if e["scope"] else []
        if e["control_type"]:
            extras.append(CONTROL_TEXT[ControlType(e["control_type"])])
        if extras:
            line += f" ({'; '.join(extras)})"
        line = _stop(line) + " Source: " + "; ".join(source_md(s) for s in e["sources"]) + "."
        if e.get("note") and any(s["source_type"] in _NOTE_SOURCES for s in e["sources"]):
            line += f" Note: {md(e['note'])}"
        if e["disputed"]:
            line += " **Sources disagree on this.**"
        out.append(line)
        if role is not FactField.OWNERSHIP_PERCENT:
            out += _country_lines(sdk, e["entity"], data, shown)
    return out


def _rules_md(sdk: dict[str, Any]) -> str:
    parts = []
    for r in sdk["rules"]:
        name = r["rule"].replace("_", " ").replace(" hq", " HQ")
        codes = ", ".join(
            md(c["code"]) + (" (disputed)" if c["disputed"] else "") for c in r["countries"]
        )
        value = codes or {"no_entity": "none recorded", "no_country": "not recorded"}.get(
            r["status"], "-"
        )
        parts.append(f"{name} {value}")
    return "; ".join(parts)


def _fact_md(entry: dict[str, Any], label: str, statement: bool = False) -> str:
    line = f"  - {label}: {md(entry['value'])}"
    if entry.get("scope"):
        line += f" ({md(entry['scope'])})"
    when = _when(entry)
    if when:
        line += f", {when}"
    line = _stop(line) + f" Source: {source_md(entry['source'])}."
    if statement and entry.get("statement"):
        line += f" Statement: {md(entry['statement'])}"
    if entry.get("note"):
        line += f" Note: {md(entry['note'])}"
    if entry.get("disputed"):
        line += " **Sources disagree on this.**"
    return line


def _list_label(data: dict[str, Any], list_id: str) -> str:
    return next((c["label"] for c in data["country_lists"] if c["id"] == list_id), list_id)


def _percent_text(number: float) -> str:
    return f"{number:g}%"


def _holder_md(name: str | None, kind: str | None, countries: Sequence[str]) -> str:
    where = (
        f" (recorded in {', '.join(md(c) for c in countries)})"
        if countries
        else " (where this person lives is not recorded)"
        if kind == "person"
        else " (no country recorded)"
    )
    return f"{md(name or '-')}{where}"


def _stake_md(stake: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """A recorded stake: who holds what of which company, through whom, and what it reaches."""
    shares = [
        f"{_percent_text(stake['equity_percent'])} of the shares"
        if stake["equity_percent"] is not None
        else "",
        f"{_percent_text(stake['votes_percent'])} of the votes"
        if stake["votes_percent"] is not None
        else "",
    ]
    held = " and ".join(x for x in shares if x)
    line = (
        f"- Recorded stake: {_holder_md(stake['holder'], stake['holder_type'], stake['countries'])}"
        f" holds {held} of {md(stake['held'] or '-')}"
    )
    for above in stake["through"]:
        line += (
            f", and {_holder_md(above['holder'], above['holder_type'], above['countries'])} "
            f"owns {_percent_text(above['equity_percent'] or 0)} of that holder"
        )
    out = [f"{line}{'' if line.endswith('.') else '.'} Source: {source_md(stake['source'])}."]
    labels = {t["list"]: f"{t['percent']}%" for t in data["ownership_tests"]}
    for list_id in stake["at_or_above"]:
        hits = [h for h in stake["listed_holder"] if h["list"] == list_id]
        test = f"the {md(_list_label(data, list_id))}'s {labels.get(list_id, '')} ownership test"
        if hits:
            who = "; ".join(f"{md(h['holder'])} is recorded in {md(h['country'])}" for h in hits)
            out.append(f"  - The share is at or above {test}, and {who}, a country on that list.")
        else:
            out.append(
                f"  - The share is at or above {test}; no holder above is recorded in a "
                "country on that list."
            )
    if stake["majority_votes"]:
        out.append(
            "  - A majority of the votes: a question of control, not of the share tests, which "
            "count what is owned (PADFA also covers direction or control, 15 U.S.C. "
            "9901(c)(2)(C))."
        )
    return out


def sdk_markdown(sdk: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """The ownership lines of one SDK, for the scan's per-SDK details."""
    set_up = (
        [
            f"- Set up only: {md(set_up_text(sdk['name']))}. The ownership facts below are "
            "about the SDK's vendor."
        ]
        if sdk.get("set_up_only")
        else []
    )
    if not sdk["owner_known"]:
        return [*set_up, "- Owner: not recorded in the registry yet."]
    out = [*set_up, f"- Owner-chain country status: **{STATUS_TEXT[sdk['status']]}**."]
    if sdk["status"] == LISTED:
        by = [
            f"{r['text']}: "
            + ", ".join(md(c["code"]) for c in r["countries"] if c["lists"] and not c["disputed"])
            for r in sdk["rules"]
            if r["status"] == RULE_LISTED
        ]
        out.append(f"  - Set by: {'; '.join(by)}.")
    for r in sdk["review"]:
        who = f"{md(r['entity'])}: " if r["entity"] else ""
        out.append(
            f"  - To review: {who}{_country_text(r['country'], r['name'], r['lists'], data)}; "
            f"{r['text']}."
        )
    out += _chain_md(sdk, data) or ["- Owner chain: no current owner fact that counts."]
    for stake in sdk["stakes"]:
        out += _stake_md(stake, data)
    if sdk["stakes"]:
        out.append(f"  - {data['stake_note']}")
    out.append(f"- Countries by rule: {_rules_md(sdk)}.")
    chain = {e["entity"] for e in sdk["owner_chain"]}
    outside = [c for c in sdk["countries"] if c["entity"] not in chain]
    if outside:
        out.append(
            "- Countries recorded for other companies (outside the owner chain; a listed "
            'country here gives "review", never "on a chosen list"): '
            + "; ".join(
                f"{md(c['entity'] or c['scope'] or '-')}: "
                f"{_country_text(c['value'], c['name'], c['lists'], data)}"
                for c in outside
            )
            + "."
        )
    by_scope: dict[str, list[str]] = {}
    for v in sdk["vie"]:  # one line per controlled company, naming every parent
        by_scope.setdefault(v["scope"], []).append(md(v["parent"]))
    for scope, parents in by_scope.items():
        out.append(
            f"- Control by contracts (VIE) for {md(scope)}: {' and '.join(parents)} "
            f"{'controls' if len(parents) == 1 else 'control'} {md(scope)} through contracts, "
            "not shares. Other entities in this chain may be held by shares."
        )
    if sdk["sources_disagree"]:
        out.append(
            "- **Sources disagree** about this SDK's ownership records; both sides are listed, "
            "and sdklens does not pick one."
        )
    hosting = sdk["hosting"]
    if hosting and hosting["caveat"]:
        out.append(f"- Hosting: {hosting['caveat']} Source: {link(hosting['source_url'])}.")
    if sdk["us_lists"]:
        out.append("- US government lists (separate from the owner-chain country status):")
        out += [_us_match_md(m) for m in sdk["us_lists"]]
    if sdk["reported"]:
        out.append("- Reported, not confirmed (news or low-confidence sources; never sets a "
                   "status):")  # fmt: skip
        disputed = sdk["sources_disagree"]
        out += [_fact_md(r, ROLE_LABEL[FactField(r["field"])], disputed) for r in sdk["reported"]]
    if sdk["other_entities"]:
        out.append("- Other companies named (not ownership):")
        out += [_fact_md(r, ROLE_LABEL[FactField(r["field"])]) for r in sdk["other_entities"]]
    if sdk["historical"]:
        out.append("- History (not current):")
        out += [_fact_md(h, ROLE_LABEL[FactField(h["field"])]) for h in sdk["historical"]]
    return out


def _us_match_md(m: dict[str, Any]) -> str:
    entry, link_ = m["entry"], m["link"]
    line = f"  - {md(m['text'])}"
    line += f" Entry read at {link(entry['source']['url'])} on {entry['source']['retrieved']}"
    if entry["source"]["stale"]:
        line += " **(more than 12 months before this scan)**"
    line += (
        f". Why this is the same company ({md(link_['basis_text'])}): {md(link_['statement'])} "
        f"Sources: {', '.join(link(u) for u in link_['source_urls'])}, read {link_['retrieved']}"
    )
    if link_["stale"]:
        line += " **(more than 12 months before this scan)**"
    roles = [
        f"{link(r['source_url'])} ("
        + (f"as of {r['as_of']}" if r["as_of"] else f"read {r['retrieved']}")
        + (", **more than 12 months before this scan**" if r["old"] else "")
        + ")"
        for r in m["role_sources"]
    ]
    if roles:
        line += f". Its role in this SDK rests on: {', '.join(roles)}"
    return line + "."


def us_lists_markdown(data: dict[str, Any]) -> list[str]:
    """The report-level section on the US government lists: what each chosen list is."""
    out = ["## US government lists", "", f"- {md(data['us_lists_note'])}"]
    if not data["us_lists"]:
        out.append("- No US government list was chosen, so none was checked.")
    for c in data["us_lists"]:
        read = f"read {c['retrieved']}" + (f", as of {c['as_of']}" if c["as_of"] else "")
        out.append(
            f"- **{md(c['short_name'])}** ({md(c['legal_basis'])}; {link(c['source_url'])}, "
            f"{read}): {md(c['about'])}"
        )
    return [*out, ""]


def _doj_md(doj: dict[str, Any]) -> list[str]:
    out = [
        "### DOJ data rule: context for the SDKs with a DOJ-listed country in their records",
        "",
        f"{doj['intro']} {doj['counting']} **{doj['cannot_know']}** "
        f"({doj['citation']}, {link(doj['source_url'])}, read {doj['retrieved']})",
        "",
        '| Kind of data | "Bulk" means more than | What the build shows |',
        "|---|---|---|",
    ]
    for c in doj["categories"]:
        if c["app_can_reach"]:
            shows = "permissions reach it: " + ", ".join(md(r["label"]) for r in c["reach"])
        else:
            shows = "no permission in the build maps to it"
        if c["note"]:
            shows += f". {c['note']}"
        out.append(f"| {c['label']} | {c['more_than']:,} {c['counted']} | {shows} |")
    out.append("")
    out += [f"- {o['text']} ({o['citation']})" for o in doj["other"]]
    return [*out, ""]


def context_markdown(data: dict[str, Any]) -> list[str]:
    """The report-level sections: lists applied, ownership tests (when an SDK is on a list),
    the DOJ context (when an SDK is on the DOJ list) and the US government lists."""
    out = ["## Country lists and rules", ""]
    if data["country_lists"]:
        out += [
            f"- {md(c['label'])} ({md(c['citation'])}, {link(c['source_url'])}): "
            f"{', '.join(md(x) for x in c['countries'])}. {md(c['note'])}"
            for c in data["country_lists"]
        ]
    else:
        out.append("- No country list was chosen, so no country is checked against a list.")
    out += [f"- {data['rule_set']['text']}", ""]
    s = data["summary"]
    if (s[LISTED] or s[REVIEW] or s["stakes"]) and data["ownership_tests"]:
        out += [f"- {t['text']}" for t in data["ownership_tests"]]
        out += [f"- {data['determination_note']}", ""]
    if data["questions"]:
        out += [
            "### Questions to ask",
            "",
            "For your counsel and your vendors. They follow from what the scan found; they are "
            "not findings, and sdklens does not answer them.",
            "",
        ]
        out += [
            f"- **{', '.join(md(n) for n in q['names'])}:** {q['text']} "
            f"({md(q['citation'])}, {link(q['source_url'])}, read {q['retrieved']})"
            for q in data["questions"]
        ]
        out.append("")
    if data["doj_context"]:
        out += _doj_md(data["doj_context"])
    elif data["doj_not_shown"]:
        out += [data["doj_not_shown"], ""]
    return out + us_lists_markdown(data)


def build_markdown(data: dict[str, Any]) -> list[str]:
    """The whole report on its own: used when it is rendered without the scan summary."""
    out = ["## Origin report: owners and country lists", "", f"> {data['limits']}", ""]
    for sdk in data["sdks"]:
        label = detection_label(Confidence(sdk["confidence"]), sdk["set_up_only"])
        out += [f"### {md(sdk['name'])} ({md(label)})", "", *sdk_markdown(sdk, data)]
        out.append("")
    return out + context_markdown(data)


def _listed_codes(sdk: dict[str, Any]) -> tuple[str, ...]:
    """The listed countries behind an SDK's status: from the rules (listed) or the facts to
    review (review)."""
    codes = [
        c["code"] for r in sdk["rules"] for c in r["countries"] if c["lists"] and not c["disputed"]
    ]
    codes += [r["country"] for r in sdk["review"]]
    return tuple(dict.fromkeys(codes))


def _typed_sdk(sdk: dict[str, Any], data: dict[str, Any]) -> OriginSdk:
    chain = tuple(
        dict.fromkeys(
            (e["role"], e["value"])
            for e in sdk["owner_chain"]
            if e["role"] in ("owner", "parent", "ultimate_parent") and not e["gleif_exception"]
        )
    )
    return OriginSdk(
        sdk_id=sdk["sdk_id"],
        name=sdk["name"],
        status=sdk["status"],
        status_text=sdk["status_text"],
        status_short=sdk["status_short"],
        detection=sdk["detection"],
        owner_known=sdk["owner_known"],
        sources_disagree=sdk["sources_disagree"],
        listed_codes=_listed_codes(sdk) if sdk["status"] in (LISTED, REVIEW) else (),
        owner_chain=chain,
        review=tuple(
            ReviewItem(r["entity"], r["name"], r["country"], r["text"]) for r in sdk["review"]
        ),
        stakes=tuple(
            Stake(
                x["value"],
                x["scope"],
                holder=x["holder"],
                held=x["held"],
                equity_percent=x["equity_percent"],
                votes_percent=x["votes_percent"],
                at_or_above=tuple(x["at_or_above"]),
                listed_countries=tuple(sorted({h["country"] for h in x["listed_holder"]})),
            )
            for x in sdk["stakes"]
        ),
        us_list_links=len(sdk["us_lists"]),
        # The scan's own evidence lines already say when an SDK is set up only.
        lines=tuple(
            line
            for line in sdk_markdown(sdk, data)
            if line and not line.startswith("- Set up only:")
        ),
    )


def typed(data: dict[str, Any]) -> OriginResult:
    """The typed result other modules read, from the report's JSON object."""
    return OriginResult(
        summary=OriginSummary(**data["summary"]),
        sdks=tuple(_typed_sdk(s, data) for s in data["sdks"]),
        country_lists=tuple(c["label"] for c in data["country_lists"]),
        us_lists=tuple(c["short_name"] for c in data["us_lists"]),
        questions=tuple(
            Question(tuple(q["names"]), q["text"], q["citation"]) for q in data["questions"]
        ),
    )


@dataclass(frozen=True, slots=True)
class OriginReport:
    name: str = "origin"

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput:
        data = build_data(result, context)
        found = typed(data)
        return ReportOutput(
            self.name,
            data,
            tuple(build_markdown(data)),
            RULES,
            _sarif(data),
            sdk_lines={s.sdk_id: s.lines for s in found.sdks},
            context=tuple(context_markdown(data)),
            result=found,
        )
