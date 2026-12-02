"""The origin report: for each SDK found, its current owner chain, the countries the registry
names for it, and which of the chosen country lists name those countries, with sources.

Wording rule: facts and list names only. The report says "the country of incorporation is on
the DOJ 28 CFR 202.601 list (source, date)"; it never labels a company. It never decides
whether a DOJ bulk threshold is met: it cannot know how many users an app has.
"""

from __future__ import annotations

import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

from sdklens.core import (
    NOTE,
    WARNING,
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

LISTED = "listed"
NOT_LISTED = "not_listed"
OWNER_UNKNOWN = "owner_unknown"
SOURCES_DISAGREE = "sources_disagree"
STATUSES = (LISTED, NOT_LISTED, OWNER_UNKNOWN, SOURCES_DISAGREE)

STATUS_TEXT = {
    LISTED: "Owner's country is on a chosen list",
    NOT_LISTED: "Owner's country is not on a chosen list",
    OWNER_UNKNOWN: "Owner or owner's country unknown",
    SOURCES_DISAGREE: "Sources disagree",
}

LIMITS = (
    "Evidence for review, not legal advice. Owner facts come from the sdklens registry, each "
    "with its source and the day it was read; they can be out of date. The report shows which "
    "lists name a country; it does not say that any rule applies to your app."
)

CHAIN_FIELDS = (
    FactField.OWNER,
    FactField.PARENT,
    FactField.ULTIMATE_PARENT,
    FactField.OWNERSHIP_PERCENT,
)
CHAIN_LABEL = {
    FactField.OWNER: "Owner",
    FactField.PARENT: "Parent",
    FactField.ULTIMATE_PARENT: "Ultimate parent",
    FactField.OWNERSHIP_PERCENT: "Ownership",
    FactField.COUNTRY_INCORPORATION: "Country of incorporation",
    FactField.COUNTRY_HQ: "Headquarters country",
    FactField.LEI: "LEI",
}
CONTROL_TEXT = {
    ControlType.EQUITY: "control by shares (equity)",
    ControlType.CONTRACTUAL_VIE: "control by contracts (a variable interest entity, VIE), "
    "not by shares",
    ControlType.UNKNOWN: "how control works is not stated",
}

RULES = (
    SarifRule(
        "sdklens/origin/listed-country",
        "ListedCountry",
        "A country the registry names for this SDK's owner is on a chosen country list.",
    ),
    SarifRule(
        "sdklens/origin/sources-disagree",
        "SourcesDisagree",
        "Sources disagree about this SDK's owner or country; both sides are listed.",
    ),
    SarifRule(
        "sdklens/origin/owner-unknown",
        "OwnerUnknown",
        "The registry has no owner or country facts for this SDK yet.",
    ),
    SarifRule(
        "sdklens/origin/not-listed",
        "NotListed",
        "No country the registry names for this SDK's owner is on a chosen country list.",
    ),
)
RULE_FOR = {
    LISTED: RULES[0].id,
    SOURCES_DISAGREE: RULES[1].id,
    OWNER_UNKNOWN: RULES[2].id,
    NOT_LISTED: RULES[3].id,
}


# --- data file -----------------------------------------------------------------------------


@cache
def rule_data() -> dict[str, Any]:
    text = resources.files("sdklens.reports.origin").joinpath("data/doj_rule.toml")
    return tomllib.loads(text.read_text("utf-8"))


def list_label(country_list: CountryList) -> str:
    labels: dict[str, str] = rule_data()["list_labels"]
    return labels.get(country_list.id, f"{country_list.citation} list")


# --- building ------------------------------------------------------------------------------


def _source(fact: Fact) -> dict[str, Any]:
    return {
        "url": fact.source_url,
        "source_type": fact.source_type.value,
        "retrieved": fact.retrieved.isoformat(),
        "confidence": fact.confidence.value,
    }


def _disputed(fact: Fact, disputed: frozenset[str]) -> bool:
    return bool(fact.conflicts_with) or (fact.id is not None and fact.id in disputed)


def _chain(facts: Sequence[Fact], disputed: frozenset[str]) -> list[dict[str, Any]]:
    """Current owner-chain facts, owner first, grouped when several sources state the same."""
    entries: dict[tuple[str, str, str | None, str | None], dict[str, Any]] = {}
    for wanted in CHAIN_FIELDS:
        for fact in facts:
            if fact.field is not wanted or fact.historical:
                continue
            control = fact.control_type.value if fact.control_type else None
            key = (fact.field.value, fact.value, fact.scope, control)
            entry = entries.get(key)
            if entry is None:
                entry = entries[key] = {
                    "role": fact.field.value,
                    "value": fact.value,
                    "scope": fact.scope,
                    "control_type": control,
                    "note": fact.note,
                    "disputed": False,
                    "sources": [],
                }
            entry["sources"].append(_source(fact))
            entry["disputed"] = entry["disputed"] or _disputed(fact, disputed)
    return list(entries.values())


def _list_ref(country_list: CountryList) -> dict[str, Any]:
    return {
        "id": country_list.id,
        "label": list_label(country_list),
        "citation": country_list.citation,
        "source_url": country_list.source_url,
        "retrieved": country_list.retrieved.isoformat(),
    }


def _countries(
    facts: Sequence[Fact], disputed: frozenset[str], context: ReportContext
) -> list[dict[str, Any]]:
    out = []
    for fact in facts:
        if fact.historical or fact.field not in (
            FactField.COUNTRY_INCORPORATION,
            FactField.COUNTRY_HQ,
        ):
            continue
        out.append(
            {
                "field": fact.field.value,
                "code": fact.value,
                "name": context.country_name(fact.value),
                "scope": fact.scope,
                "lists": [_list_ref(c) for c in context.country_lists if fact.value in c.countries],
                "disputed": _disputed(fact, disputed),
                "note": fact.note,
                "source": _source(fact),
            }
        )
    return out


def _historical(facts: Sequence[Fact]) -> list[dict[str, Any]]:
    return [
        {
            "field": f.field.value,
            "value": f.value,
            "scope": f.scope,
            "valid_from": f.valid_from.isoformat() if f.valid_from else None,
            "valid_to": f.valid_to.isoformat() if f.valid_to else None,
            "note": f.note,
            "source": _source(f),
        }
        for f in facts
        if f.historical
    ]


def _sdk(item: SdkFinding, context: ReportContext) -> dict[str, Any]:
    sdk = item.sdk
    owned = ownership(sdk)
    chain = [] if sdk.owner_unknown else _chain(owned.facts, owned.disputed)
    countries = [] if sdk.owner_unknown else _countries(owned.facts, owned.disputed, context)
    lists = list(dict.fromkeys(ref["id"] for c in countries for ref in c["lists"]))
    if sdk.owner_unknown or not countries:
        status = OWNER_UNKNOWN
    elif owned.sources_disagree:
        status = SOURCES_DISAGREE
    elif lists:
        status = LISTED
    else:
        status = NOT_LISTED
    return {
        "sdk_id": item.sdk_id,
        "name": sdk.name,
        "category": sdk.category,
        "confidence": item.confidence.value,
        "status": status,
        "owner_known": not sdk.owner_unknown,
        "sources_disagree": owned.sources_disagree,
        "contractual_control": any(
            e["control_type"] == ControlType.CONTRACTUAL_VIE.value for e in chain
        ),
        "lists": lists,
        "owner_chain": chain,
        "countries": countries,
        "historical": [] if sdk.owner_unknown else _historical(owned.facts),
    }


def _doj_context(result: ScanResult, context: ReportContext) -> dict[str, Any] | None:
    data = rule_data()
    bulk = data["bulk"]
    if not any(c.id == bulk["list"] for c in context.country_lists):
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
                "applies_if": f"This applies if your app has this data on more than "
                f"{t['more_than']:,} {t['counted']} {bulk['window']}.",
                "app_can_reach": bool(reached),
                "reach": reached,
                "note": t.get("note"),
                "definition": t["definition"],
                "definition_url": t["definition_url"],
            }
        )
    return {
        "note": "sdklens does not know how many users or devices your app has, so it never "
        "says whether a threshold is met.",
        "window": bulk["window"],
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


def build_data(result: ScanResult, context: ReportContext) -> dict[str, Any]:
    sdks = [_sdk(item, context) for item in result.findings]
    chosen = {c.id for c in context.country_lists}
    return {
        "limits": LIMITS,
        "min_confidence": context.min_confidence.value,
        "hidden_below_min_confidence": len(context.hidden_findings),
        "country_lists": [
            {
                **_list_ref(c),
                "countries": list(c.countries),
                "note": c.note,
                "source_type": c.source_type.value,
                "confidence": c.confidence.value,
            }
            for c in context.country_lists
        ],
        "ownership_tests": [
            {
                "list": t["list"],
                "percent": t["percent"],
                "text": t["text"],
                "citation": t["citation"],
                "source_url": t["source_url"],
                "retrieved": t["retrieved"].isoformat(),
            }
            for t in rule_data()["ownership_test"]
            if t["list"] in chosen
        ],
        "summary": {status: sum(s["status"] == status for s in sdks) for status in STATUSES},
        "sdks": sdks,
        "doj_context": _doj_context(result, context),
    }


# --- SARIF ---------------------------------------------------------------------------------


def _sarif(data: dict[str, Any]) -> tuple[SarifResult, ...]:
    out = []
    for sdk in data["sdks"]:
        status = sdk["status"]
        labels = [
            ref["label"]
            for c in sdk["countries"]
            for ref in c["lists"]
            if ref["id"] in sdk["lists"]
        ]
        text = f"{sdk['name']}: {STATUS_TEXT[status].lower()}"
        if labels:
            text += f" ({', '.join(dict.fromkeys(labels))})"
        out.append(
            SarifResult(
                RULE_FOR[status],
                WARNING if status in (LISTED, SOURCES_DISAGREE) else NOTE,
                text + ". Evidence for review, not legal advice.",
                {"sdk_id": sdk["sdk_id"], "confidence": sdk["confidence"]},
            )
        )
    return tuple(out)


# --- Markdown ------------------------------------------------------------------------------


def _sources_md(sources: Sequence[dict[str, Any]]) -> str:
    return "; ".join(
        f"{s['url']} ({s['source_type']}, read {s['retrieved']}, confidence {s['confidence']})"
        for s in sources
    )


def _chain_md(entry: dict[str, Any]) -> str:
    extras = [entry["scope"]] if entry["scope"] else []
    if entry["control_type"]:
        extras.append(CONTROL_TEXT[ControlType(entry["control_type"])])
    line = f"  - {CHAIN_LABEL[FactField(entry['role'])]}: {entry['value']}"
    if extras:
        line += f" ({'; '.join(extras)})"
    line = line.rstrip(".") + f". Source: {_sources_md(entry['sources'])}."
    if entry["note"]:
        line += f" Note: {entry['note']}"
    if entry["disputed"]:
        line += " **Sources disagree on this.**"
    return line


def _country_md(entry: dict[str, Any], chosen: Sequence[CountryList]) -> str:
    incorporation = entry["field"] == FactField.COUNTRY_INCORPORATION.value
    noun = "country of incorporation" if incorporation else "headquarters country"
    subject = (
        f"{noun[0].upper()}{noun[1:]} ({entry['scope']})" if entry["scope"] else (f"Owner's {noun}")
    )
    line = f"  - {subject} is {entry['code']} ({entry['name']})"
    if entry["lists"]:
        refs = [
            f"the {ref['label']} ({ref['citation']}; {ref['source_url']}, retrieved "
            f"{ref['retrieved']})"
            for ref in entry["lists"]
        ]
        line += ", which is on " + " and on ".join(refs)
    elif chosen:
        line += ", which is not on " + " or ".join(f"the {list_label(c)}" for c in chosen)
    source = entry["source"]
    line += (
        f". Fact source: {source['url']} ({source['source_type']}, read {source['retrieved']}, "
        f"confidence {source['confidence']})."
    )
    if entry["disputed"]:
        line += " **Sources disagree on this.**"
    return line


def _sdk_md(sdk: dict[str, Any], chosen: Sequence[CountryList]) -> list[str]:
    out = [
        f"### {sdk['name']} (`{sdk['sdk_id']}`)",
        "",
        f"- Category: {sdk['category']}; detection confidence: {sdk['confidence']}",
        f"- Status: {STATUS_TEXT[sdk['status']]}",
    ]
    if sdk["sources_disagree"]:
        out.append(
            "- **Sources disagree** about this SDK's owner or country. Both sides are listed; "
            "sdklens does not pick one."
        )
    if not sdk["owner_known"]:
        return [*out, "- **Owner unknown**: the registry has no owner facts for this SDK yet.", ""]
    if sdk["contractual_control"]:
        out.append(
            "- **Control by contracts (VIE)**: a parent controls the operating company through "
            "contracts (a variable interest entity), not by owning its shares."
        )
    out.append("- Current owner chain:")
    out += [_chain_md(e) for e in sdk["owner_chain"]] or ["  - not stated in the registry"]
    out.append("- Countries:")
    if sdk["countries"]:
        out += [_country_md(c, chosen) for c in sdk["countries"]]
    else:
        out.append("  - **Owner's country unknown**: the registry has no country facts yet.")
    if sdk["historical"]:
        out.append("- Former owners and past facts (history, not current):")
        for h in sdk["historical"]:
            dates = " to ".join(d for d in (h["valid_from"], h["valid_to"]) if d)
            scope = f"; {h['scope']}" if h["scope"] else ""
            out.append(
                f"  - {CHAIN_LABEL[FactField(h['field'])]}: {h['value']} (until {dates}{scope}). "
                f"Source: {_sources_md([h['source']])}."
            )
    return [*out, ""]


def _doj_md(doj: dict[str, Any]) -> list[str]:
    out = [
        "### The DOJ data rule in plain words",
        "",
        "Not legal advice. The DOJ rule counts some kinds of US personal data as sensitive and "
        f"sets bulk thresholds for them ({doj['citation']}, {doj['source_url']}, retrieved "
        f"{doj['retrieved']}). {doj['note']}",
        "",
        "| Kind of data | Applies if | The app can reach it | Defined in |",
        "|---|---|---|---|",
    ]
    for c in doj["categories"]:
        reach = ", ".join(r["label"] for r in c["reach"])
        can = f"yes: {reach}" if c["app_can_reach"] else "not seen"
        if c["note"]:
            can += f". {c['note']}"
        out.append(f"| {c['label']} | {c['applies_if']} | {can} | {c['definition']} |")
    out.append("")
    out += [f"- {o['text']} ({o['citation']}, {o['source_url']})" for o in doj["other"]]
    return [*out, ""]


def build_markdown(data: dict[str, Any], chosen: Sequence[CountryList]) -> list[str]:
    out = ["## Origin report: owners and country lists", "", f"> {data['limits']}", ""]
    if chosen:
        out.append("Country lists applied:")
        out.append("")
        for c in data["country_lists"]:
            out.append(
                f"- {c['label']} ({c['citation']}): {', '.join(c['countries'])}. "
                f"Source: {c['source_url']}, retrieved {c['retrieved']}. {c['note']}"
            )
        out.append("")
    else:
        out += ["No country list was chosen, so no country is checked against a list.", ""]
    out += ["### Summary", "", "| Status | SDKs |", "|---|---|"]
    out += [f"| {STATUS_TEXT[s]} | {n} |" for s, n in data["summary"].items()]
    out.append("")
    disagree = [s["name"] for s in data["sdks"] if s["sources_disagree"]]
    if disagree:
        out += [f"**Sources disagree** for: {', '.join(disagree)}. See below.", ""]
    hidden = data["hidden_below_min_confidence"]
    if hidden:
        out += [
            f"{hidden} SDK(s) found with confidence below {data['min_confidence']} are not shown.",
            "",
        ]
    for sdk in data["sdks"]:
        out += _sdk_md(sdk, chosen)
    if data["ownership_tests"]:
        out += ["### Ownership tests behind the lists", ""]
        out += [
            f"- {t['text']} ({t['citation']}, {t['source_url']}, retrieved {t['retrieved']})"
            for t in data["ownership_tests"]
        ]
        out += [
            "",
            "The registry gives percentages only where a source states them; compare them "
            "with these tests yourself.",
            "",
        ]
    if data["doj_context"]:
        out += _doj_md(data["doj_context"])
    return out


@dataclass(frozen=True, slots=True)
class OriginReport:
    name: str = "origin"

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput:
        data = build_data(result, context)
        return ReportOutput(
            self.name,
            data,
            tuple(build_markdown(data, context.country_lists)),
            RULES,
            _sarif(data),
        )
