"""Turns a ScanResult into the versioned JSON document (docs/output-schema.md) or Markdown.

Markdown order: a "Not legal advice; evidence for review" block, an executive summary with
next steps, one compact table of SDKs, then details per SDK (evidence, ownership, settings),
then app-level data (data reach, age signals) once, the rule context only when it is relevant,
how to read confidence, an appendix, and a run footer. Every string that comes from the app or
from a registry folder is escaped (sdklens.reports.common.markdown); the whole document is
made terminal-safe last.
"""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
from collections.abc import Sequence
from typing import Any

from sdklens.core import (
    AdNetworkClue,
    AppIdentity,
    Confidence,
    DataReach,
    Fact,
    FrameworkResult,
    Hosting,
    Ownership,
    PackageRoot,
    ReportOutput,
    RunInfo,
    ScanResult,
    SdkFinding,
    SettingResult,
    Signal,
    counts,
    gleif_exception,
    is_open_source,
    json_safe,
    maker_hint,
    ownership,
    purpose_of,
    signal_counts,
    terminal_safe,
)
from sdklens.reports.common import cell, code, link, md
from sdklens.reports.common.wording import (
    CHECKED,
    CONFIDENCE_EXPLAINED,
    DATA_CREDIT,
    DATA_LICENSE,
    DIFFERS,
    NOT_FOUND,
    NOT_VISIBLE,
    POSSIBLE,
    SET_IN_CODE,
    ad_network_text,
    detection,
    detection_label,
    set_up_text,
    setting_note,
    setting_status,
    setting_text,
    settings_table,
    store_build_text,
)
from sdklens.reports.kids import KidsResult, KidsSummary
from sdklens.reports.origin import OriginResult, OriginSdk
from sdklens.reports.scan.privacy import manifest_dict, manifest_markdown, short, who
from sdklens.reports.scan.source import comparison_dict, source_dict, source_markdown

SCHEMA_VERSION = 6
MARKDOWN_ROOTS = 15  # Markdown lists this many unmatched roots; JSON lists them all
MARKDOWN_EVIDENCE = 3  # evidence items shown per SDK in Markdown
MARKDOWN_PACKAGES = 30  # Markdown lists this many packages per framework; JSON lists them all
MAX_NEXT_STEPS = 8
CORRECTIONS_URL = "https://github.com/msr2604/mobile-sdklens/blob/main/CORRECTIONS.md"
CREDIT_LINE = f'Registry data under {DATA_LICENSE}; credit it as "{DATA_CREDIT}".'
CORRECTION_ISSUE_URL = (
    "https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml"
)
LEGAL_BLOCK = "**Not legal advice; evidence for review.**"


def _signal(signal: Signal) -> dict[str, Any]:
    return {
        "kind": signal.kind.value,
        "value": signal.value,
        "location": signal.location,
        "detail": signal.detail,
    }


def _date(value: object) -> str | None:
    return value.isoformat() if value is not None and hasattr(value, "isoformat") else None


def _fact(f: Fact, owned: Ownership) -> dict[str, Any]:
    entity = owned.entity_of(f)
    return {
        "id": f.id,
        "field": f.field.value,
        "value": f.value,
        "statement": f.statement,
        "scope": f.scope,
        "entity_id": f.entity_id,
        "entity_key": entity.key if entity else None,
        "control_type": f.control_type.value if f.control_type else None,
        "lei_status": f.lei_status.value if f.lei_status else None,
        "valid_from": _date(f.valid_from),
        "valid_to": _date(f.valid_to),
        "valid_to_approx": f.valid_to_approx,
        "as_of": _date(f.as_of),
        "historical": f.historical,
        "counts": counts(f),
        "conflicts_with": list(f.conflicts_with),
        "disputed": f.id in owned.disputed if f.id else bool(f.conflicts_with),
        "note": f.note,
        "source_url": f.source_url,
        "source_type": f.source_type.value,
        "retrieved": f.retrieved.isoformat(),
        "confidence": f.confidence.value,
    }


def _ownership(owned: Ownership) -> dict[str, Any]:
    return {
        "owners": list(owned.owners),
        "ultimate_parents": list(owned.ultimate_parents),
        "countries": list(owned.countries),
        "sources_disagree": owned.sources_disagree,
        "hosting_caveat": owned.hosting_caveat,
        "entities": [
            {
                "key": e.key,
                "entity_id": e.entity_id,
                "name": e.name,
                "roles": list(e.roles),
                "other_roles": list(e.other_roles),
                # Set when this is not a company but GLEIF's reason for naming no parent.
                "gleif_exception": gleif_exception(e.name),
            }
            for e in owned.entities
        ],
        "facts": [_fact(f, owned) for f in owned.facts],
    }


def _finding(item: SdkFinding, app: AppIdentity) -> dict[str, Any]:
    sdk = item.sdk
    return {
        "sdk_id": item.sdk_id,
        "name": sdk.name,
        "category": sdk.category,
        "version": item.version,
        "version_source": item.version_source,
        "confidence": item.confidence.value,
        "detection": detection(item.confidence),
        "set_up_only": item.set_up_only,
        # the name start the app's id shares with the SDK's own packages: maybe the same maker
        "same_name_as_app": maker_hint(app, sdk),
        "independent_sources": list(item.sources),
        "signal_counts": signal_counts(item.evidence),
        "owner_known": not sdk.owner_unknown,
        "ownership": _ownership(ownership(sdk)),
        "hosting": [m.value for m in sdk.hosting.modes] if sdk.hosting else [],
        "evidence": [_signal(s) for s in item.evidence],
    }


def _ad_network(item: AdNetworkClue) -> dict[str, Any]:
    return {
        "sdk_id": item.sdk_id,
        "name": item.sdk.name,
        "category": item.sdk.category,
        "sdk_found": item.found,
        "text": ad_network_text(item.sdk.name, item.found),
        "evidence": [_signal(s) for s in item.evidence],
    }


def _setting(item: SettingResult) -> dict[str, Any]:
    s = item.setting
    status = setting_status(item)
    return {
        "sdk_id": item.sdk_id,
        "name": s.name,
        "where": s.where,
        "key": s.key,
        "status": status,
        "status_text": setting_text(item),
        "purpose": purpose_of(s),
        "value": item.value,
        "documented_value": s.safe_value,
        "default_value": s.default_value,
        "location": item.location,
        "doc_url": s.doc_url,
        "note": setting_note(item),
    }


def _reach(item: DataReach) -> dict[str, Any]:
    return {
        "category": item.category,
        "label": item.label,
        "permissions": [p.name for p in item.permissions],
        "attributed_to": item.attributed_to,
        "sources": list(item.sources),
        "basis": item.basis,
        "declared_types": list(item.declared),
        "declared_in": item.declared_in,
    }


def _root(item: PackageRoot) -> dict[str, Any]:
    return {
        "root": item.root,
        "classes": item.classes,
        "packages": item.packages,
        "locations": list(item.locations),
    }


def _framework(item: FrameworkResult) -> dict[str, Any]:
    fw = item.framework
    return {
        "id": fw.id,
        "name": fw.name,
        "version": fw.version,
        "version_source": fw.version_source,
        "details": dict(fw.details),
        "packages": [
            {
                "ecosystem": link_.package.ecosystem,
                "name": link_.package.name,
                "version": link_.package.version,
                "role": link_.package.role,
                "strength": "strong" if link_.package.strong else "weak",
                "sdk_id": link_.sdk_id,
                "native_sdk_found": link_.native,
                "evidence": [_signal(s) for s in link_.package.evidence],
            }
            for link_ in item.links
        ],
    }


# --- summary and next steps (JSON `summary`, Markdown "Summary") ---------------------------


def summary_lines(result: ScanResult, reports: Sequence[ReportOutput]) -> list[str]:
    """A few plain lines for the terminal after a scan: what was found, and what to look at.
    The reports hold the detail; this is only so a finished scan does not end in silence."""
    identity = result.identity
    name = identity.app_id or (identity.files[0] if identity.files else "the input")
    found = [f for f in result.findings if detection(f.confidence) != POSSIBLE]
    possible = len(result.findings) - len(found)
    line = f"{name} ({identity.platform}): {_count(len(found), 'SDK')} found"
    out = []
    if dict(result.stats).get("looks_packed"):
        out.append(
            "Most of this app's code could not be read (it looks packed): results are incomplete"
        )
    out.append(line + (f", {possible} more possible (weak evidence only)" if possible else ""))
    store = store_build_note(result)
    if store is not None:
        out.append(store)
    origin = _origin(reports)
    if origin is not None:
        s = origin.summary
        listed = [x.name for x in origin.sdks if x.status == "listed"]
        line = f"Owner countries: {_count(s.listed, 'SDK')} with a country on a chosen list"
        if listed:
            line += f" ({_names(listed)})" + _weak(s.listed_possible)
        unknown = s.parent_unknown + s.owner_unknown
        out.append(f"{line}; {s.review} to review; {unknown} owner or parent not recorded")
    kids = _kids(reports)
    if kids is not None:
        k = kids.summary
        differ = k.differs_from_documented_value + k.other_settings_differ
        out.append(
            f"Kids: {_count(differ, 'setting')} {'differs' if differ == 1 else 'differ'} from the "
            "more protective value in the vendor's docs, "
            f"{k.not_visible + k.not_found} could not be read from the build"
        )
    if result.unreadable:
        out.append(
            f"Not read: {_count(len(result.unreadable), 'part')}; SDKs only there are missing"
        )
    out.append("Evidence for review, not legal advice. SDKs not in the registry are not named.")
    return out


def _weak(count: int) -> str:
    """` (N of them possible only: ...)` after a count of SDKs, or nothing."""
    if not count:
        return ""
    return f" ({count} of them possible only: weak evidence that the SDK is in the app)"


def _origin(reports: Sequence[ReportOutput]) -> OriginResult | None:
    return next((r.result for r in reports if isinstance(r.result, OriginResult)), None)


def _kids(reports: Sequence[ReportOutput]) -> KidsResult | None:
    return next((r.result for r in reports if isinstance(r.result, KidsResult)), None)


def _names(items: Sequence[str], limit: int = 10) -> str:
    """'A', 'A and B', 'A, B and C'; past `limit` names, '..., J and 2 more (see the SDKs
    table)'. An action item names every SDK it covers when it can."""
    shown = list(items[:limit])
    if len(items) > limit:
        shown.append(f"{len(items) - limit} more (see the SDKs table)")
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _plural(items: Sequence[str], noun: str) -> str:
    return noun if len(items) == 1 else noun + "s"


def store_build_note(result: ScanResult) -> str | None:
    """For an iOS App Store build (any encrypted binary): what the scan cannot see."""
    stats = dict(result.stats)
    encrypted = stats.get("encrypted_binaries", 0)
    return store_build_text(encrypted, stats.get("binaries", encrypted)) if encrypted else None


def coverage_note(result: ScanResult) -> str | None:
    """How much code could not be named: renamed by a shrinker (Android), or encrypted by the
    App Store (iOS). For the summary."""
    store = store_build_note(result)
    if store is not None:
        return store
    stats = dict(result.stats)
    classes, renamed = stats.get("classes", 0), stats.get("renamed_classes", 0)
    if not classes or not renamed:
        return None
    share = round(100 * renamed / classes)
    if share < 10:
        return None
    return (
        f"{share}% of classes ({renamed} of {classes}) are in short or unnamed packages, "
        "usually renamed by a code shrinker: SDKs inside them cannot be named"
    )


def next_steps(
    result: ScanResult, reports: Sequence[ReportOutput], general: bool = True
) -> list[str]:
    """Concrete review steps generated from the findings, most specific first. `general=False`
    leaves out the two steps every report with a finding ends with (traffic test, contracts)."""
    steps: list[str] = []
    if store_build_note(result) is not None:
        steps.append(
            "Scan your own unencrypted build of the app (development, ad hoc or archive): this "
            "App Store build hides SDKs linked into its encrypted code."
        )
    elif result.unreadable:
        steps.append(
            f'Get the parts sdklens could not read ({len(result.unreadable)}; see "Not read") '
            "and scan again: SDKs in them are missing from this report."
        )
    set_up = [f.sdk.name for f in result.findings if f.set_up_only]
    possible = [
        f.sdk.name
        for f in result.findings
        if detection(f.confidence) == POSSIBLE and not f.set_up_only
    ]
    if possible:
        steps.append(
            f"Confirm in the source whether {_names(possible)} is really in the app: only weak "
            "hints were seen."
        )
    if set_up:
        steps.append(
            f"Confirm in the source whether the code of {_names(set_up)} is in the app: the "
            f"app is set up for {'it' if len(set_up) == 1 else 'them'} (a settings file names "
            f"{'it' if len(set_up) == 1 else 'them'}), but no code was seen."
        )
    origin = _origin(reports)
    if origin:
        listed = [s.name for s in origin.sdks if s.status == "listed" and s.detection != POSSIBLE]
        if listed:
            steps.append(
                f"Review the ownership records of {_names(listed)} (which company, which "
                "rule, which source) with counsel, and confirm the vendor's current corporate "
                "structure in its contract."
            )
        unsure = [s.name for s in origin.sdks if s.status == "listed" and s.detection == POSSIBLE]
        if unsure:
            steps.append(
                f"{_names(unsure)}: a country in the ownership records is on a chosen list, "
                "but the scan saw only weak evidence that the SDK is in the app. Confirm it is "
                "there before you review its ownership."
            )
        review = [s.name for s in origin.sdks if s.status == "review"]
        if review:
            steps.append(
                f"Check the listed-country facts recorded for {_names(review)} against current "
                "sources: they are disputed, unconfirmed or about a company outside the owner "
                "chain, so sdklens does not treat them as settled."
            )
        on_us_list = [s.name for s in origin.sdks if s.us_list_links]
        if on_us_list:
            steps.append(
                f"Review the US government list entries shown for {_names(on_us_list)} (which "
                "company, which list, why the registry links them) with counsel."
            )
        disputed = [s.name for s in origin.sdks if s.sources_disagree]
        if disputed:
            steps.append(
                f"Check the disputed ownership facts of {_names(disputed)} against current sources."
            )
        unknown = [s.name for s in origin.sdks if s.status in ("owner_unknown", "parent_unknown")]
        if unknown:
            steps.append(
                f"Ask the {_plural(unknown, 'vendor')} of {_names(unknown)} about the owner or "
                "parent company, which the registry does not record."
            )
    by_status: dict[str, list[str]] = {}
    for s in result.settings:
        status = setting_status(s)
        by_status.setdefault(status, [])
        name = next((f.sdk.name for f in result.findings if f.sdk_id == s.sdk_id), s.sdk_id)
        if name not in by_status[status]:
            by_status[status].append(name)
    differs = by_status.get(DIFFERS, [])
    if differs:
        steps.append(
            f"Check the settings of {_names(differs)} whose value differs from the more "
            "protective value in the vendor's docs, if your app is directed to children or has "
            "child users."
        )
    kids = _kids(reports)
    undocumented = list(kids.undocumented) if kids else []
    if undocumented:
        steps.append(
            f"Check the vendor documentation of {_names(undocumented)} for child-directed, age "
            "or data-collection settings, if your app is directed to children or has child "
            "users: the registry records none for "
            f"{'it' if len(undocumented) == 1 else 'them'} (unknown, not zero)."
        )
    in_code = by_status.get(SET_IN_CODE, []) + by_status.get(NOT_FOUND, [])
    if in_code:
        steps.append(
            f"Confirm in source how the settings of {_names(list(dict.fromkeys(in_code)))} are "
            "made: some are set in code or were not found in the build."
        )
    hosted = [f.sdk.name for f in result.findings if ownership(f.sdk).hosting_caveat]
    if hosted:
        steps.append(
            f"Check which server {_names(hosted)} {'is' if len(hosted) == 1 else 'are'} set up "
            "to send data to: an SDK that can be self-hosted may send data to a server the app "
            "maker runs, so its owner's country may not say where data goes."
        )
    if result.findings and general:
        steps.append(
            "Check data flows with a network traffic test: sdklens sees what the app can "
            "reach, not what it sends."
        )
        steps.append(
            f"Review the vendor contracts and data-processing terms of the {len(result.findings)}"
            " SDK(s) listed."
        )
    return steps[:MAX_NEXT_STEPS]


def summary_dict(result: ScanResult, reports: Sequence[ReportOutput]) -> dict[str, Any]:
    found = result.findings
    origin = _origin(reports)
    kids = _kids(reports)
    return {
        "sdks": len(found),
        "found": sum(detection(f.confidence) != POSSIBLE for f in found),
        "possible": sum(detection(f.confidence) == POSSIBLE for f in found),
        "set_up_only": sum(f.set_up_only for f in found),
        "ad_networks": len(result.ad_networks),
        "by_category": dict(Counter(f.sdk.category for f in found)),
        "by_confidence": dict(Counter(f.confidence.value for f in found)),
        "owner_status": dataclasses.asdict(origin.summary) if origin is not None else None,
        "kids": dataclasses.asdict(kids.summary) if kids is not None else None,
        "unreadable": len(result.unreadable),
        "coverage_note": coverage_note(result),
        "next_steps": next_steps(result, reports),
    }


# --- JSON ----------------------------------------------------------------------------------


def to_dict(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput] = (),
    min_confidence: Confidence = Confidence.LOW,
    hidden: Sequence[str] = (),
) -> dict[str, Any]:
    """The JSON document (SCHEMA_VERSION). docs/output-schema.md describes every field.
    `reports` are the outputs of the reports chosen; `hidden` the SDK ids left out of
    `findings` because their confidence is below `min_confidence`."""
    app = result.identity
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": {
            "name": "sdklens",
            "version": tool_version,
            "registry_sdks": result.registry_size,
            "data_license": DATA_LICENSE,
            "data_credit": DATA_CREDIT,
        },
        "app": {
            "platform": app.platform,
            "id": app.app_id,
            "version_name": app.version_name,
            "version_code": app.version_code,
            "input_kind": app.input_kind.value,
            "files": list(app.files),
            "partial": app.partial,
            "own_namespaces": list(result.own_namespaces),
        },
        "summary": summary_dict(result, reports),
        "findings": [_finding(f, result.identity) for f in result.findings],
        "ad_networks": [_ad_network(a) for a in result.ad_networks],
        "settings": [_setting(s) for s in result.settings],
        "age_signals": [
            {
                "sdk_id": a.sdk_id,
                "name": a.name,
                "found": a.found,
                "kind": a.kind,
                "below_min_confidence": a.below_min_confidence,
                "evidence": [_signal(s) for s in a.evidence],
            }
            for a in result.age_signals
        ],
        "permissions": [{"name": p.name, "max_sdk": p.max_sdk} for p in result.permissions],
        "data_reach": {
            "note": result.data_reach_note,
            "categories": [_reach(r) for r in result.data_reach],
        },
        "queries": [_signal(s) for s in result.queries],
        "privacy_manifests": [manifest_dict(m) for m in result.privacy_manifests],
        "entitlements": [_signal(s) for s in result.entitlements],
        "unmatched": {
            "package_roots": [_root(r) for r in result.unmatched_roots],
            "version_files": [
                {"file": s.value, "location": s.location, "version": s.detail}
                for s in result.unmatched_version_files
            ],
            "native_libraries": [
                {"name": s.value, "location": s.location, "detail": s.detail}
                for s in result.unmatched_native_libs
            ],
            "bundles": [_signal(s) for s in result.unmatched_bundles],
        },
        "unreadable": list(result.unreadable),
        "notes": list(result.notes),
        "stats": dict(result.stats),
        "limits": result.limits,
        "display": {
            "min_confidence": min_confidence.value,
            "hidden_findings": len(hidden),
            "hidden_sdk_ids": list(hidden),
        },
        "reports": {r.name: r.data for r in reports},
        "source": source_dict(result.source),
        "comparison": comparison_dict(result.comparison),
        "frameworks": [_framework(f) for f in result.frameworks],
        "run": run_dict(result.run),
    }


def run_dict(run: RunInfo | None) -> dict[str, Any] | None:
    """The run manifest (sdklens.core.run), or None for a result built in code."""
    if run is None:
        return None
    doc = dataclasses.asdict(run)
    doc["inputs"] = [dataclasses.asdict(i) for i in run.inputs]
    return doc


def render_json(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput] = (),
    min_confidence: Confidence = Confidence.LOW,
    hidden: Sequence[str] = (),
) -> str:
    doc = to_dict(result, tool_version, reports, min_confidence, hidden)
    return json_safe(json.dumps(doc, indent=2, ensure_ascii=False)) + "\n"


# --- Markdown -------------------------------------------------------------------------------


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    """A table of already-escaped cells."""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return lines + [""]


def _detection_text(item: SdkFinding) -> str:
    return f"{detection_label(item.confidence, item.set_up_only)} ({item.confidence.value})"


def _owner_cell(item: SdkFinding) -> str:
    if item.sdk.owner_unknown:
        return "not recorded"
    owned = ownership(item.sdk)
    if not owned.owners:
        return "no counting owner fact"
    # Each owner with its own countries: a country is never shown next to another company.
    by_entity: dict[str, list[str]] = {}
    for r in owned.rules:
        if r.rule.level.value != "owner":
            continue
        for key in r.entities:
            codes = by_entity.setdefault(key, [])
            for fact in r.facts:
                entity = owned.entity_of(fact)
                if entity is not None and entity.key == key and fact.value not in codes:
                    codes.append(fact.value)
    if not by_entity:
        return md(owned.owners[0]) + (
            f" and {len(owned.owners) - 1} more (see details)" if len(owned.owners) > 1 else ""
        )
    parts = []
    for key, codes in list(by_entity.items())[:2]:
        entity = owned.entity(key)
        name = md(entity.name if entity else key)
        parts.append(name + (f" ({', '.join(sorted(codes))})" if codes else ""))
    more = len(by_entity) - 2
    return "; ".join(parts) + (f"; and {more} more (see details)" if more > 0 else "")


def _settings_cell(sdk_id: str, settings: Sequence[dict[str, Any]]) -> str:
    mine = [s for s in settings if s["sdk_id"] == sdk_id]
    if not mine:
        return "none documented in the registry"
    statuses = Counter(s["status"] for s in mine)
    parts = []
    checked = sum(n for st, n in statuses.items() if st in CHECKED)
    if checked:
        parts.append(f"{checked} checked ({statuses[DIFFERS]} differ)")
    if statuses[NOT_FOUND]:
        parts.append(f"{statuses[NOT_FOUND]} not found")
    hidden = sum(n for st, n in statuses.items() if st in NOT_VISIBLE)
    if hidden:
        parts.append(f"{hidden} in code or not visible")
    if statuses["found_in_source"]:
        parts.append(f"{statuses['found_in_source']} found in source")
    return ", ".join(parts)


def _summary_md(
    result: ScanResult,
    reports: Sequence[ReportOutput],
    summary: dict[str, Any],
    hidden: Sequence[str],
    min_confidence: Confidence,
) -> list[str]:
    out = ["## Summary", ""]
    if summary["sdks"]:
        cats = ", ".join(f"{k} {v}" for k, v in sorted(summary["by_category"].items()))
        levels = ", ".join(
            f"{level} {summary['by_confidence'].get(level, 0)}"
            for level in ("high", "medium", "low")
        )
        out.append(
            f"- **SDKs:** {summary['sdks']} from the registry: {summary['found']} found, "
            f"{summary['possible']} possible (weak evidence only"
            + (
                f"; {summary['set_up_only']} of them set up only: a settings file names them, "
                "their code was not seen"
                if summary["set_up_only"]
                else ""
            )
            + f"). By category: {cats}. Detection confidence: {levels}."
        )
    elif hidden:
        out.append(
            f"- **SDKs:** No SDK at or above `{min_confidence.value}` confidence; {len(hidden)} "
            "lower-confidence SDK(s) hidden (see below)."
        )
    else:
        out.append(
            f"- **SDKs:** none of the {result.registry_size} SDKs in the registry was found. SDKs "
            "that are not in the registry, or that a shrinker renamed, are not reported: this is "
            "not a finding that the app has no third-party code."
        )
    if hidden:
        out.append(
            f"- **Hidden:** {len(hidden)} SDK(s) found with confidence below "
            f"{min_confidence.value} are not shown: {', '.join(code(h) for h in hidden)}."
        )
    if result.ad_networks:
        out.append(
            f"- **Ad networks the app is set up for (SKAdNetwork):** {len(result.ad_networks)}"
            " registry ad network(s) whose SKAdNetwork ID the Info.plist lists; not SDK "
            "findings (see below)."
        )
    origin = _origin(reports)
    if origin is not None:
        s = origin.summary
        lists = ", ".join(md(c) for c in origin.country_lists) or "none chosen"
        line = (
            f"- **Owner-chain countries** (rule set: owner, parent and ultimate parent; "
            f"incorporation and headquarters; lists: {lists}): {s.listed} with a country on "
            f"a chosen list{_weak(s.listed_possible)}, {s.review} with a listed country "
            f"elsewhere in the records (to review){_weak(s.review_possible)}, "
            f"{s.not_listed} with no listed country recorded (not a clearance), "
            f"{s.parent_unknown} parent not recorded, {s.owner_unknown} owner not "
            "recorded (the last two are not fully assessed)"
        )
        if s.sources_disagree:
            line += f"; sources disagree for {s.sources_disagree}"
        out.append(line + ".")
        us_lists = ", ".join(md(c) for c in origin.us_lists) or "none chosen"
        out.append(
            f"- **US government lists** (separate from owner countries; lists: {us_lists}): "
            f"{s.us_lists} SDK(s) with a company in their ownership records linked to an entry "
            "on a chosen list."
        )
    else:
        out.append("- **Owner-chain countries:** not checked (the origin report was not chosen).")
    kids = _kids(reports)
    if kids is not None:
        k = kids.summary
        if k.sdks:
            line = (
                f"- **Kids:** {k.sdks} ad, analytics, attribution or tracking SDK(s). "
                f"Settings: {k.checked} checked in the build ({k.at_documented_value} at "
                f"the more protective value per the vendor's docs, "
                f"{k.differs_from_documented_value} differ), "
                f"{k.not_found} not found in the build, {k.not_visible} set in code or not "
                "visible"
            )
            if k.found_in_source:
                line += f", {k.found_in_source} found in the source"
            if k.sdks_without_documented_settings:
                line += (
                    f"; {k.sdks_without_documented_settings} SDK(s) with no documented "
                    "settings in the registry (unknown, not zero)"
                )
            out.append(line + _kids_other(k) + ".")
        else:
            out.append(f"- **Kids:** {_kids_none_found(kids)}{_kids_other(k)}.")
    coverage = coverage_note(result)
    if result.unreadable:
        line = (
            f'- **Unreadable parts:** {len(result.unreadable)} (see "Not read" below); SDKs '
            "only there can be missing."
        )
    else:
        line = "- **Unreadable parts:** none."
    out.append(line + (f" Coverage: {coverage}." if coverage else ""))
    out.append("")
    if summary["next_steps"]:
        out += ["### Next steps", ""]
        out += [f"{i}. {md(step)}" for i, step in enumerate(summary["next_steps"], 1)]
        out.append("")
    return out


def _kids_other(summary: KidsSummary) -> str:
    """The other registry SDKs the kids report lists (push, crash, login and so on)."""
    other = summary.other_sdks
    if not other:
        return ""
    text = f"; {other} other SDK(s) from the registry: check what they collect"
    checked = summary.other_settings_checked
    if checked:
        # Without this the line reads "0 differ" above a table that shows a setting that differs.
        text += (
            f" (their settings are not in the counts above: {checked} checked, "
            f"{summary.other_settings_differ} differ)"
        )
    return text


def _kids_none_found(kids: KidsResult) -> str:
    """The Kids line when the report lists no SDK (as in sdklens.reports.kids): with
    --min-confidence, hidden SDKs may be ad or analytics SDKs, so it never says "none found"."""
    hidden = kids.hidden_below_min_confidence
    if hidden:
        return (
            "no ad, analytics, attribution or tracking SDK at or above "
            f"{code(kids.min_confidence)} confidence; {hidden} SDK(s) hidden below the "
            "chosen confidence (they may include such SDKs)"
        )
    return "no ad, analytics, attribution or tracking SDK from the registry found"


def _sdk_table(
    result: ScanResult, reports: Sequence[ReportOutput], settings: Sequence[dict[str, Any]]
) -> list[str]:
    origin = _origin(reports)
    header = ["SDK", "Category", "Detection", "Owner (owner's countries)"]
    if origin:
        header.append("Owner-chain country status")
    header.append("Settings")
    rows = []
    for f in result.findings:
        row = [
            f"{md(f.sdk.name)} ({code(f.sdk_id)})",
            md(f.sdk.category),
            _detection_text(f),
            _owner_cell(f),
        ]
        if origin:
            o = origin.sdk(f.sdk_id)
            row.append(md(o.status_short) if o else "-")
        row.append(_settings_cell(f.sdk_id, settings))
        rows.append(row)
    return ["## SDKs", "", *_table(header, rows)]


def _evidence_md(item: SdkFinding) -> list[str]:
    sources = ", ".join(item.sources) or "none"
    version = (
        f"{md(item.version)}"
        + (f" (from {code(item.version_source)})" if item.version_source else "")  # fmt: skip
        if item.version
        else "not visible in the build"
    )
    out = [
        f"- Detection: **{detection(item.confidence)}**, confidence {item.confidence.value} "
        f"(independent sources: {md(sources)}). Version: {version}.",
    ]
    if item.set_up_only:
        out.append(f"- Set up only: {md(set_up_text(item.sdk.name))}.")
    shown = []
    for s in item.evidence[:MARKDOWN_EVIDENCE]:
        detail = f" ({md(s.detail)})" if s.detail else ""
        shown.append(f"{md(s.kind.value)} {code(s.value)} in {code(s.location)}{detail}")
    more = len(item.evidence) - MARKDOWN_EVIDENCE
    line = "- Evidence: " + "; ".join(shown)
    if more > 0:
        line += f"; and {more} more (see the JSON)"
    return [*out, line + "."]


def _basic_ownership_md(item: SdkFinding) -> list[str]:
    """Owner lines when the origin report was not chosen."""
    if item.sdk.owner_unknown:
        return ["- Owner: not recorded in the registry yet."]
    owned = ownership(item.sdk)
    out = [f"- Owner: {'; '.join(md(o) for o in owned.owners) or 'no counting owner fact'}."]
    if owned.ultimate_parents:
        out.append(f"- Ultimate parent: {'; '.join(md(o) for o in owned.ultimate_parents)}.")
    if owned.sources_disagree:
        out.append("- **Sources disagree** about its ownership records (see the JSON).")
    return out


def _details_md(
    result: ScanResult,
    reports: Sequence[ReportOutput],
    settings: Sequence[dict[str, Any]],
) -> list[str]:
    out = ["## Details", ""]
    for f in result.findings:
        out += [f"### {md(f.sdk.name)} ({code(f.sdk_id)})", ""]
        out += _evidence_md(f)
        lines = [line for r in reports for line in r.sdk_lines.get(f.sdk_id, ())]
        out += lines or _basic_ownership_md(f)
        mine = [s for s in settings if s["sdk_id"] == f.sdk_id]
        if mine:
            out += ["", *settings_table(mine)]
        else:
            out.append("- Settings: no documented settings in the registry for this SDK.")
        out.append("")
    return out


def _ad_networks_md(result: ScanResult) -> list[str]:
    """Ad networks whose SKAdNetwork ID the Info.plist lists: apart from the SDKs, because apps
    list them for ad networks they reach only through a mediation partner."""
    if not result.ad_networks:
        return []
    out = [
        "## Ad networks the app is set up for (SKAdNetwork)",
        "",
        "The app's Info.plist lists these ad networks' SKAdNetwork IDs, so the app is set up "
        "for their ad attribution. Apps often list IDs for every network a mediation partner "
        "may buy ads from, so this does not show that a network's SDK is in the app. These "
        "are not SDK findings.",
        "",
    ]
    set_up = {f.sdk_id for f in result.findings if f.set_up_only}

    def state(a: AdNetworkClue) -> str:
        if a.found:
            return "yes (by other evidence)"
        if a.sdk_id in set_up:
            return "set up only (Info.plist): its code was not seen"
        return "no: its SDK may not be in the app"

    rows = [
        [
            f"{md(a.sdk.name)} ({code(a.sdk_id)})",
            ", ".join(code(s.value) for s in a.evidence),
            state(a),
        ]
        for a in result.ad_networks
    ]
    return out + _table(["Ad network", "SKAdNetwork ID", "SDK also found"], rows)


def _app_level_md(result: ScanResult) -> list[str]:
    out = ["## What the app can reach", "", md(result.data_reach_note), ""]
    if result.data_reach:
        out += _table(
            ["Data", "From", "Attributed to"],
            [
                [
                    md(r.label),
                    md(
                        ", ".join(p.name for p in r.permissions)
                        or "declared: " + ", ".join(short(t) for t in r.declared)
                    ),
                    md(who(result, r.attributed_to)),
                ]
                for r in result.data_reach
            ],
        )
    else:
        out += ["No permission that maps to personal data was found.", ""]
    if result.age_signals:
        parts = []
        for a in result.age_signals:
            state = "found" if a.found else "not found"
            seen = "; ".join(f"{md(s.kind.value)} {code(s.value)}" for s in a.evidence)
            if seen:
                state += f" ({seen})"
            if a.below_min_confidence:
                state = "below --min-confidence"
            parts.append(f"{md(a.name)}: {state}")
        out += [
            f"- Age-signal APIs: {'; '.join(parts)}. Found means the library or entitlement is "
            "present, not that the app uses the signal or meets any law; not found is not a "
            "violation.",
            "",
        ]
    if result.entitlements:
        out.append(
            "- Entitlements: "
            + "; ".join(f"{code(s.value)}: {md(s.detail or '')}" for s in result.entitlements)
        )
        out.append("")
    return out + manifest_markdown(result)


def _appendix_md(result: ScanResult) -> list[str]:
    out: list[str] = []
    roots = result.unmatched_roots
    leads = []
    if roots:
        shown = ", ".join(f"{code(r.root)} ({r.classes} classes)" for r in roots[:MARKDOWN_ROOTS])
        extra = f", and {len(roots) - MARKDOWN_ROOTS} more" if len(roots) > MARKDOWN_ROOTS else ""
        leads.append(f"- Package roots: {shown}{extra}.")
    if result.unmatched_version_files:
        leads.append(
            "- Version files: "
            + ", ".join(
                f"{code(s.value)} {md(s.detail or '')}".strip()
                for s in result.unmatched_version_files[:MARKDOWN_ROOTS]
            )
            + (
                " (more in the JSON)"
                if len(result.unmatched_version_files) > MARKDOWN_ROOTS
                else ""
            )  # fmt: skip
            + "."
        )
    if result.unmatched_native_libs:
        leads.append(
            "- Native libraries: "
            + ", ".join(code(s.value) for s in result.unmatched_native_libs[:MARKDOWN_ROOTS])
            + "."
        )
    if result.unmatched_bundles:
        leads.append(
            "- Frameworks and bundles: "
            + ", ".join(code(s.value) for s in result.unmatched_bundles[:MARKDOWN_ROOTS])
            + "."
        )
    if leads:
        out += [
            "### Third-party code not in the registry",
            "",
            "Not identified yet, so not findings; some may still matter for privacy (review).",
            "",
            *leads,
            "",
        ]
    out += _framework_markdown(result)
    if result.notes:
        out += ["### Notes", ""] + [f"- {md(n)}" for n in result.notes] + [""]
    return ["## Appendix", "", *out] if out else []


def _footer(result: ScanResult, tool_version: str) -> list[str]:
    run = result.run
    if run is None:
        return [
            "---",
            "",
            f"sdklens {md(tool_version)}; registry of {result.registry_size} SDKs. {CREDIT_LINE}",
            "",
            f"To report a wrong or outdated fact: {link(CORRECTIONS_URL, 'CORRECTIONS.md')}, or "
            f"open a {link(CORRECTION_ISSUE_URL, 'registry correction issue')}.",
        ]
    digest = (run.registry_content_hash or "").removeprefix("sha256:")[:12] or "no hash"
    checked = [
        f"{md(i.name)} (sha256 {md(i.sha256)})" if i.sha256 else md(i.name) for i in run.inputs
    ]
    return [
        "---",
        "",
        *([f"Checked: {', '.join(checked)}.", ""] if checked else []),
        f"sdklens {md(run.sdklens_version)}; registry {md(run.registry_version or 'unversioned')}"
        f" (sha256 {md(digest)}, {run.registry_sdks} SDKs); scanned {md(run.started_at)} in "
        f"{run.duration_seconds} s; scan {md(run.status)}. Facts reflect their sources as of the "
        "dates shown; a source last checked more than 12 months before the scan is marked. "
        "sdklens is not affiliated with or endorsed by any SDK vendor or government; names are "
        f"used only to identify the SDKs. {CREDIT_LINE}",
        "",
        f"To report a wrong or outdated fact: {link(CORRECTIONS_URL, 'CORRECTIONS.md')}, or open "
        f"a {link(CORRECTION_ISSUE_URL, 'registry correction issue')}.",
    ]


DOCS_URL = "https://github.com/msr2604/mobile-sdklens/blob/main/docs"
# A dot per owner-chain status. Blue, not green: "no listed country recorded" is not a pass.
_DOT = {
    "listed": "🔴",
    "review": "🟠",
    "parent_unknown": "🟡",
    "owner_unknown": "🟡",
    "not_listed": "🔵",
}
_IN_SHORT = (
    (("listed",), "A country in the owner's or a parent's records is on a chosen list"),
    (("review",), "A listed country appears elsewhere in the records: review"),
    (("parent_unknown", "owner_unknown"), "Not fully assessed (owner or parent not recorded)"),
    (("not_listed",), "No listed country recorded (not a clearance)"),
)


def _count(number: int, noun: str) -> str:
    """`1 SDK`, `3 SDKs`."""
    return f"{number} {noun}" + ("" if number == 1 else "s")


SHORT_LEGAL = (
    "**Not legal advice; evidence for review.** A scan reads the finished app without running "
    "it. It shows which SDKs from the registry are in the app, not what data is sent. SDKs "
    "that are not in the registry are not named."
)


UNNAMED_SHOWN = 10  # package names not in the registry, largest first, in the short report
UNNAMED_MIN_CLASSES = 50  # smaller packages are mostly single open-source helpers


def _unnamed_code(result: ScanResult) -> list[str]:
    """How much code has no name, and the largest packages that are not in the registry."""
    stats = dict(result.stats)
    classes, renamed = stats.get("classes", 0), stats.get("renamed_classes", 0)
    out = []
    if classes and renamed * 10 >= classes and not stats.get("looks_packed"):
        out.append(
            f"- 🌫️ **{100 * renamed // classes}% of the code has no readable names** (a code "
            "shrinker renamed it). SDKs in that part cannot be seen."
        )
    big = [
        r
        for r in result.unmatched_roots
        if r.classes >= UNNAMED_MIN_CLASSES and not is_open_source(r.root)
    ]
    if big:
        shown = ", ".join(f"{code(r.root)} ({r.classes:,})" for r in big[:UNNAMED_SHOWN])
        more = len(big) - UNNAMED_SHOWN
        out.append(
            f"- 🧩 **Largest code packages the registry does not know** (classes): {shown}"
            + (f", and {more} more" if more > 0 else "")
            + ". Nothing in this report is about them."
        )
    return out


def _in_short_md(result: ScanResult, reports: Sequence[ReportOutput]) -> list[str]:
    """The first screen: what was found, by name, in plain lines."""
    found = [f for f in result.findings if detection(f.confidence) != POSSIBLE]
    possible = len(result.findings) - len(found)
    line = f"- **{_count(len(found), 'SDK')}** from other companies found"
    out = ["## In short", ""]
    if dict(result.stats).get("looks_packed"):
        out.append(
            "- 🔐 **Most of this app's code could not be read: it looks packed (encrypted).** "
            "The list below is incomplete. SDKs marked possible are named in the app's "
            "settings, and their code may be in the hidden part."
        )
    out.append(
        line + (f", {possible} more possible (weak evidence only)" if possible else "") + "."
    )
    store = store_build_note(result)
    if store is not None:
        head, _, rest = store.partition(": ")
        out.append(f"- 🔒 **{head}.** {md(rest[0].upper() + rest[1:])}.")
    origin = _origin(reports)
    if origin is not None:
        unsure: list[str] = []
        local: list[str] = []
        on_device = {
            f.sdk_id
            for f in result.findings
            if f.sdk.hosting and tuple(f.sdk.hosting.modes) == (Hosting.ON_DEVICE,)
        }
        for statuses, label in _IN_SHORT:
            names = []
            for s in origin.sdks:
                if s.status in statuses:
                    extra = ", ".join(s.listed_codes)
                    name = md(s.name) + (f" ({md(extra)})" if extra else "")
                    if s.detection == POSSIBLE and statuses[0] in ("listed", "review"):
                        unsure.append(name)  # never a red or orange line without code seen
                    elif s.sdk_id in on_device and statuses[0] in ("listed", "review"):
                        local.append(name)
                    else:
                        weak = " (possible only)" if s.detection == POSSIBLE else ""
                        names.append(name + weak)
            if names:
                out.append(f"- {_DOT[statuses[0]]} **{label}:** {_names(names, 8)}.")
        if local:
            out.append(
                "- 📱 **On-device library, with a listed country in the records:** "
                f"{_names(local, 8)}. Its docs describe it as keeping data on the phone."
            )
        if unsure:
            out.append(
                "- ⚪ **Possible only, with a listed country in the records:** "
                f"{_names(unsure, 8)}. Their code was not clearly seen in the app."
            )
        stakes = [md(s.name) for s in origin.sdks if s.stakes and s.detection != POSSIBLE]
        if stakes:
            out.append(f"- 📊 **Recorded ownership stake to check:** {_names(stakes, 8)}.")
        us_lists = [
            md(s.name) + (" (possible only)" if s.detection == POSSIBLE else "")
            for s in origin.sdks
            if s.us_list_links
        ]
        if us_lists:
            out.append(
                f"- 🏛️ **A company in its records is linked to a US government list entry:** "
                f"{_names(us_lists, 8)}."
            )
    kids = _kids(reports)
    if kids is not None and (kids.summary.sdks or kids.summary.other_sdks):
        k = kids.summary
        differ = k.differs_from_documented_value + k.other_settings_differ
        out.append(
            f"- 🧒 **Kids:** {_count(k.sdks, 'ad, analytics or attribution SDK')}. "
            f"{_count(differ, 'setting')} {'differs' if differ == 1 else 'differ'} from the "
            "more protective value in the vendor's docs; "
            f"{k.not_visible + k.not_found} could not be read from the build."
        )
    if result.ad_networks:
        out.append(
            f"- 📣 The app lists the SKAdNetwork IDs of "
            f"{_count(len(result.ad_networks), 'ad network')} in the registry. That is setup, "
            "not an SDK finding."
        )
    same = [f.sdk.name for f in result.findings if maker_hint(result.identity, f.sdk)]
    if same:
        out.append(
            f"- 🏠 **Maybe the app maker's own code:** {_names([md(n) for n in same], 8)}. The "
            "app's id and these SDKs' packages start with the same name."
        )
    out += _unnamed_code(result)
    if result.unreadable:
        out.append(
            f"- ⚠️ **{_count(len(result.unreadable), 'part')} could not be read.** SDKs only "
            "there are "
            'missing (see "Not read").'
        )
    out += [
        "",
        "This is evidence to review, not a legal answer. "
        f"{link(DOCS_URL + '/read-a-report.md', 'How to read this report')}.",
        "",
    ]
    return out


def _needs_card(
    f: SdkFinding, origin_sdk: OriginSdk | None, mine: Sequence[dict[str, Any]]
) -> bool:
    """An SDK gets a card in the short report when something about it needs a look."""
    if detection(f.confidence) == POSSIBLE or any(s["status"] == DIFFERS for s in mine):
        return True
    if origin_sdk is None:
        return False
    return bool(
        origin_sdk.status in ("listed", "review")
        or origin_sdk.stakes
        or origin_sdk.us_list_links
        or origin_sdk.sources_disagree
    )


def _card_md(f: SdkFinding, o: OriginSdk | None, mine: Sequence[dict[str, Any]]) -> list[str]:
    """One SDK in a few lines: how sure, who owns it, why it is flagged, which settings differ."""
    out = [f"### {md(f.sdk.name)}", ""]
    if f.set_up_only:
        out.append(f"- {md(set_up_text(f.sdk.name))}.")
    else:
        out.append(f"- {detection(f.confidence).capitalize()}, confidence {f.confidence.value}.")
    if o is not None and o.owner_known:
        chain = [f"{role.replace('_', ' ')} {md(name)}" for role, name in o.owner_chain]
        if chain:
            out.append(f"- Ownership records: {'; '.join(dict.fromkeys(chain)).rstrip('.')}.")
        out.append(f"- Status: **{o.status_text}**.")
        for r in o.review:
            who = f"{md(r.entity)}: " if r.entity else ""
            out.append(f"  - To review: {who}{md(r.name)} ({md(r.country)}); {r.text}.")
        for stake in o.stakes:
            scope = f" ({md(stake.scope)})" if stake.scope else ""
            out.append(f"- Recorded stake to check: {md(stake.value)}{scope}.")
        if o.us_list_links:
            out.append(
                f"- {_count(o.us_list_links, 'link')} to a US government list entry: see the "
                "full report."
            )
        if o.sources_disagree:
            out.append("- **Sources disagree** about its ownership records; both sides are kept.")
    elif o is not None:
        out.append("- Owner: not recorded in the registry yet.")
    for s in mine:
        if s["status"] == DIFFERS:
            out.append(
                f"- Setting {code(s['key'])} is {code(s['value'])}; the more protective value in "
                f"the vendor's docs is {code(s['documented_value'])}."
            )
    return [*out, ""]


def _short_body(
    result: ScanResult, reports: Sequence[ReportOutput], settings: Sequence[dict[str, Any]]
) -> list[str]:
    """After the table in the short report: cards for the SDKs that need a look, what the app
    can reach, the questions that fit, and where the rest is."""
    origin = _origin(reports)
    out: list[str] = []
    cards = 0
    for f in result.findings:
        mine = [s for s in settings if s["sdk_id"] == f.sdk_id]
        o = origin.sdk(f.sdk_id) if origin else None
        if _needs_card(f, o, mine):
            if not cards:
                out += ["## SDKs to look at", ""]
            out += _card_md(f, o, mine)
            cards += 1
    rest = len(result.findings) - cards
    if cards and rest:
        out += [f"The other {_count(rest, 'SDK')} in the table need no extra look here.", ""]
    out += _app_level_md(result)
    out += source_markdown(result)
    if origin and origin.questions:
        out += [
            "## Questions to ask",
            "",
            "For your counsel and your vendors. They follow from what the scan found; they are "
            "not findings, and sdklens does not answer them.",
            "",
        ]
        out += [
            f"- **{', '.join(md(n) for n in q.names)}:** {q.text} ({md(q.citation)})"
            for q in origin.questions
        ]
        out.append("")
    more = [
        "Every fact with its source and date, the evidence for each SDK, and the rule text "
        "(country lists, ownership tests, DOJ thresholds, US government lists, COPPA): run "
        "the scan with `--full`, or read the JSON.",
        f"{link(DOCS_URL + '/why.md', 'The rules in plain words')} · "
        f"{link(DOCS_URL + '/limits.md', 'What a scan cannot see')}",
    ]
    if result.unmatched_roots:
        more.insert(
            1,
            f"{_count(len(result.unmatched_roots), 'third-party code package')} in the app "
            "are not in the registry, so nothing here is about them. The full report lists them.",
        )
    return [*out, "## More", "", *[f"- {line}" for line in more], ""]


def render_markdown(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput] = (),
    min_confidence: Confidence = Confidence.LOW,
    hidden: Sequence[str] = (),
    full: bool = True,
) -> str:
    """The report for people. `full=False` is the short report: what was found, by name, the
    SDKs that need a look and the questions that fit; the rule text and every fact's source stay
    in the full report and the JSON. The JSON is the stable interface."""
    app = result.identity
    version = app.version_name or "not stated"
    if app.version_code:
        version += f" ({app.version_code})"
    limits = result.limits.replace("This is evidence for review, not legal advice.", "").strip()
    out = [
        f"# sdklens scan: {md(app.app_id or ', '.join(app.files) or 'source')}",
        "",
        f"> {LEGAL_BLOCK} {md(limits)}" if full else f"> {SHORT_LEGAL}",
        "",
        f"- App: {md(app.platform)}, version {md(version)}; input {md(app.input_kind.value)} "
        f"({', '.join(code(f) for f in app.files)})" + (", partial" if app.partial else ""),
        "",
    ]
    summary = summary_dict(result, reports)
    out += _in_short_md(result, reports)
    if full:
        out += _summary_md(result, reports, summary, hidden, min_confidence)
    else:
        steps = next_steps(result, reports, general=False)
        if hidden:
            steps.insert(
                0,
                f"{len(hidden)} SDK(s) found with a confidence below {min_confidence.value} are "
                f"not shown: {', '.join(code(h) for h in hidden)}.",
            )
        if steps:
            out += ["## What to do next", ""]
            out += [f"{i}. {md(step)}" for i, step in enumerate(steps, 1)] + [""]
    if result.unreadable:
        out += ["## Not read", "", "Parts of the app sdklens could not read:", ""]
        out += [f"- {md(u)}" for u in result.unreadable] + [""]
    settings = [_setting(s) for s in result.settings]
    if result.findings:
        out += _sdk_table(result, reports, settings)
    if not full:
        out += _short_body(result, reports, settings)
        out += _footer(result, tool_version)
        return terminal_safe("\n".join(out).rstrip("\n") + "\n")
    if result.findings:
        out += _details_md(result, reports, settings)
    out += _ad_networks_md(result)
    out += _app_level_md(result)
    out += source_markdown(result)
    for report in reports:
        out += list(report.context) if report.context is not None else [*report.markdown, ""]
    out += ["## How to read this report", ""]
    out += [f"- {line}" for line in CONFIDENCE_EXPLAINED]
    out += [
        "- Can reach, not sends: data reach comes from permissions and declarations, not from "
        "watching the app run.",
        "",
    ]
    out += _appendix_md(result)
    out += _footer(result, tool_version)
    return terminal_safe("\n".join(out).rstrip("\n") + "\n")


def _framework_markdown(result: ScanResult) -> list[str]:
    out: list[str] = []
    for item in result.frameworks:
        fw = item.framework
        out += [f"### Framework: {md(fw.name)}", ""]
        version = md(fw.version) if fw.version else "not visible"
        if fw.version_source:
            version += f" (from {code(fw.version_source)})"
        out.append(f"- Version: {version}")
        out += [f"- {md(key.replace('_', ' '))}: {md(value)}" for key, value in fw.details]
        deps = [x for x in item.links if x.package.role == "dependency"]
        others = [x for x in item.links if x.package.role != "dependency"]
        strong = sum(1 for x in deps if x.package.strong)
        out += [
            f"- Packages: {len(deps)} third-party ({strong} named exactly, "
            f"{len(deps) - strong} only in other strings: weak)",
            "",
        ]
        if deps:
            rows: list[list[str]] = []
            for x in deps[:MARKDOWN_PACKAGES]:
                package = x.package
                sdk = "-"
                if x.sdk_id:
                    native = "native SDK found" if x.native else "no native part found"
                    sdk = f"{code(x.sdk_id)} ({native})"
                first = package.evidence[0]
                rows.append(
                    [
                        code(package.name) + (f" {md(package.version)}" if package.version else ""),
                        "strong" if package.strong else "weak",
                        f"{md(first.kind.value)} in {code(first.location)}",
                        sdk,
                    ]
                )
            out += _table(["Package", "Strength", "Evidence", "Registry SDK"], rows)
            if len(deps) > MARKDOWN_PACKAGES:
                out += [f"...and {len(deps) - MARKDOWN_PACKAGES} more (see the JSON output).", ""]
        if others:
            out += [
                "Not third-party: "
                + ", ".join(f"{code(x.package.name)} ({md(x.package.role)})" for x in others),
                "",
            ]
    return out
