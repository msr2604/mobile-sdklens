"""The origin report: for each SDK found, the companies its registry facts name (grouped by
entity), the countries each named rule picks from the owner chain, and which chosen country
lists name those countries, with sources.

Wording rules: facts and list names only, never a label for a company. The status is set only
by current, counting facts (sdklens.core.ownership.counts); news, low-confidence, historical,
data-controller and publisher facts are shown apart and never set it. The report never says
whether a rule applies, whether a threshold is met, or whether a company is a covered person.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib import resources
from typing import Any

from sdklens.core import (
    NOTE,
    ControlType,
    CountryList,
    Fact,
    FactField,
    ReportContext,
    ReportOutput,
    SarifResult,
    SarifRule,
    ScanResult,
    SdkFinding,
    ownership,
)
from sdklens.core.ownership import (
    COUNTRIES,
    COUNTRY_RULES,
    DEFAULT_RULES,
    Ownership,
    RuleResult,
    counts,
)
from sdklens.core.text import link, md
from sdklens.core.wording import detection

LISTED = "listed"
NOT_LISTED = "not_listed"
PARENT_UNKNOWN = "parent_unknown"
OWNER_UNKNOWN = "owner_unknown"
STATUSES = (LISTED, NOT_LISTED, PARENT_UNKNOWN, OWNER_UNKNOWN)

STATUS_TEXT = {
    LISTED: "a country in the owner chain is on a chosen list",
    NOT_LISTED: "no country recorded for the owner or its parents is on a chosen list",
    PARENT_UNKNOWN: "owner's country is not on a chosen list; parent company or its country "
    "not recorded",
    OWNER_UNKNOWN: "owner or owner's country not recorded in the registry",
}
SHORT_STATUS = {
    LISTED: "on a chosen list",
    NOT_LISTED: "not on a chosen list",
    PARENT_UNKNOWN: "parent not recorded",
    OWNER_UNKNOWN: "owner not recorded",
}

# Per-rule status
RULE_LISTED = "listed"
RULE_NOT_LISTED = "not_listed"

LIMITS = (
    "Not legal advice; evidence for review. Owner facts come from the sdklens registry, each "
    "with its source, the day it was read and, where known, the date its source describes; "
    "they can be out of date. The report shows which lists name a country; it does not say "
    "that any rule applies to your app or that any company is a covered person."
)
HOSTING_CAVEAT = (
    "This SDK can send data to a server the app maker runs; the owner's country may not say "
    "where data goes."
)
RULE_SET_TEXT = (
    "Default rule set: a country counts when it is the country of incorporation or "
    "headquarters of the owner, a parent or the ultimate parent, from current facts that are "
    "not low confidence and not news."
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
RULES = (RULE_COUNTRY_LIST, RULE_DISAGREE, RULE_OWNER_UNKNOWN)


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
        {"code": code, "name": context.country_name(code), "lists": _lists_for(code, chosen)}
        for code in result.countries
    ]
    if result.state != COUNTRIES:
        status = result.state
    elif any(c["lists"] for c in countries):
        status = RULE_LISTED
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


def _status(sdk_known: bool, rules: list[dict[str, Any]], rule_set: Sequence[str]) -> str:
    used = [r for r in rules if r["rule"] in rule_set]
    by_id = {r["rule"]: r for r in used}
    owner = [by_id[i] for i in ("owner_incorporation", "owner_hq") if i in by_id]
    if not sdk_known or not owner or all(r["status"] == "no_entity" for r in owner):
        return OWNER_UNKNOWN
    if any(r["status"] == RULE_LISTED for r in used):
        return LISTED
    if not any(r["countries"] for r in owner):
        return OWNER_UNKNOWN
    parents = [r for r in used if not r["rule"].startswith("owner_")]
    if not any(r["countries"] for r in parents):
        return PARENT_UNKNOWN
    return NOT_LISTED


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
    status = _status(known, rules, DEFAULT_RULES)
    listed_lists = list(
        dict.fromkeys(
            list_id
            for r in rules
            if r["rule"] in DEFAULT_RULES
            for c in r["countries"]
            for list_id in c["lists"]
        )
    )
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
    return {
        "sdk_id": item.sdk_id,
        "name": sdk.name,
        "category": sdk.category,
        "confidence": item.confidence.value,
        "detection": detection(item.confidence),
        "status": status,
        "status_text": STATUS_TEXT[status],
        "status_short": SHORT_STATUS[status],
        "rule_set": list(DEFAULT_RULES),
        "lists": listed_lists,
        "owner_known": known,
        "sources_disagree": owned.sources_disagree,
        "vie": [{"parent": v.parent, "scope": v.scope} for v in owned.vie],
        "hosting": _hosting(item, owned),
        "rules": rules,
        "entities": [
            {
                "key": e.key,
                "entity_id": e.entity_id,
                "name": e.name,
                "roles": list(e.roles),
                "other_roles": list(e.other_roles),
            }
            for e in owned.entities
        ]
        if known
        else [],
        "owner_chain": _chain(owned, context.today) if known else [],
        "countries": countries,
        "reported": reported,
        "other_entities": others,
        "historical": [_fact_entry(f, owned, context) for f in facts if f.historical],
    }


def _doj_context(
    result: ScanResult, context: ReportContext, sdks: Sequence[dict[str, Any]]
) -> dict[str, Any] | None:
    """The DOJ data rule's thresholds, only when the DOJ list is chosen and an SDK found has
    a country on it in its owner chain."""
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
        },
        "sdks": sdks,
        "doj_context": doj,
        "doj_not_shown": None
        if doj or "doj_28cfr202_601" not in chosen
        else data["bulk"]["not_shown"],
    }


# --- SARIF ---------------------------------------------------------------------------------


def _sarif(data: dict[str, Any]) -> tuple[SarifResult, ...]:
    """Results only where there is something to review: a country on a chosen list, sources
    that disagree, or no owner recorded. SDKs whose recorded countries are on no list get no
    result. Every result is a note."""
    labels = {c["id"]: c["label"] for c in data["country_lists"]}
    out = []
    for sdk in data["sdks"]:
        props = {"sdk_id": sdk["sdk_id"], "confidence": sdk["confidence"]}
        if sdk["status"] == LISTED:
            names = ", ".join(labels.get(i, i) for i in sdk["lists"])
            out.append(
                SarifResult(
                    RULE_COUNTRY_LIST.id,
                    NOTE,
                    f"{sdk['name']}: a country named in its ownership records is on the "
                    f"{names}. Evidence for review, not legal advice.",
                    {**props, "lists": sdk["lists"], "status": sdk["status"]},
                )
            )
        if sdk["status"] == OWNER_UNKNOWN:
            out.append(
                SarifResult(
                    RULE_OWNER_UNKNOWN.id,
                    NOTE,
                    f"{sdk['name']}: the registry records no owner, or no owner country. "
                    "Evidence for review, not legal advice.",
                    props,
                )
            )
        if sdk["sources_disagree"]:
            out.append(
                SarifResult(
                    RULE_DISAGREE.id,
                    NOTE,
                    f"{sdk['name']}: sources disagree about its ownership records; both sides "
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


_GLEIF_EXCEPTION = re.compile(r"\(GLEIF: ([A-Z_]+)\)")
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
        exception = _GLEIF_EXCEPTION.search(e["value"])
        if exception:
            # Not a company: GLEIF's reason for naming no parent.
            code_ = exception.group(1)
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
        codes = ", ".join(md(c["code"]) for c in r["countries"])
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


def sdk_markdown(sdk: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """The ownership lines of one SDK, for the scan's per-SDK details."""
    if not sdk["owner_known"]:
        return ["- Owner: not recorded in the registry yet."]
    out = [f"- Owner-country status: **{STATUS_TEXT[sdk['status']]}**."]
    out += _chain_md(sdk, data) or ["- Owner chain: no current owner fact that counts."]
    out.append(f"- Countries by rule: {_rules_md(sdk)}.")
    chain = {e["entity"] for e in sdk["owner_chain"]}
    outside = [c for c in sdk["countries"] if c["entity"] not in chain]
    if outside:
        out.append(
            "- Countries recorded for other companies (outside the owner chain; they never "
            "set the status): "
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


def _doj_md(doj: dict[str, Any]) -> list[str]:
    out = [
        "### DOJ data rule: context for the SDKs on the DOJ list",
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
    """The report-level sections: lists applied, ownership tests (when an SDK is on a list)
    and the DOJ context (when an SDK is on the DOJ list)."""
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
    if data["summary"][LISTED] and data["ownership_tests"]:
        out += [f"- {t['text']}" for t in data["ownership_tests"]]
        out += [f"- {data['determination_note']}", ""]
    if data["doj_context"]:
        out += _doj_md(data["doj_context"])
    elif data["doj_not_shown"]:
        out += [data["doj_not_shown"], ""]
    return out


def build_markdown(data: dict[str, Any]) -> list[str]:
    """The whole report on its own: used when it is rendered without the scan summary."""
    out = ["## Origin report: owners and country lists", "", f"> {data['limits']}", ""]
    for sdk in data["sdks"]:
        out += [f"### {md(sdk['name'])} ({md(sdk['detection'])})", "", *sdk_markdown(sdk, data)]
        out.append("")
    return out + context_markdown(data)


@dataclass(frozen=True, slots=True)
class OriginReport:
    name: str = "origin"

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput:
        data = build_data(result, context)
        return ReportOutput(self.name, data, tuple(build_markdown(data)), RULES, _sarif(data))
