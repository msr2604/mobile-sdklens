"""Turns a ScanResult into the versioned JSON document (docs/output-schema.md) or Markdown."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from typing import Any

from sdklens.core import (
    Confidence,
    DataReach,
    Fact,
    FrameworkResult,
    Ownership,
    PackageRoot,
    ReportOutput,
    RunInfo,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
    Signal,
    ownership,
    signal_counts,
)
from sdklens.reports.scan.privacy import manifest_dict, manifest_markdown, short, who
from sdklens.reports.scan.source import comparison_dict, source_dict, source_markdown

SCHEMA_VERSION = 1
MARKDOWN_ROOTS = 30  # Markdown lists this many unmatched roots; JSON lists them all

STATUS_TEXT = {
    SettingStatus.SAFE: "set to the safer value",
    SettingStatus.NOT_SAFE: "set, not to the safer value",
    SettingStatus.NOT_SET: "not in the manifest (the SDK's default applies)",
    SettingStatus.UNRESOLVED: "set from a resource sdklens does not resolve",
    SettingStatus.NOT_VISIBLE: "not visible in the manifest; set in code",
    SettingStatus.NOT_CHECKED: "not checked yet",
    SettingStatus.IN_SOURCE: "found in the source code (--source)",
}


def _signal(signal: Signal) -> dict[str, Any]:
    return {
        "kind": signal.kind.value,
        "value": signal.value,
        "location": signal.location,
        "detail": signal.detail,
    }


def _ownership(owned: Ownership) -> dict[str, Any]:
    return {
        "owners": list(owned.owners),
        "ultimate_parents": list(owned.ultimate_parents),
        "countries": list(owned.countries),
        "sources_disagree": owned.sources_disagree,
        "facts": [
            {
                "id": f.id,
                "field": f.field.value,
                "value": f.value,
                "statement": f.statement,
                "scope": f.scope,
                "control_type": f.control_type.value if f.control_type else None,
                "lei_status": f.lei_status.value if f.lei_status else None,
                "valid_from": f.valid_from.isoformat() if f.valid_from else None,
                "valid_to": f.valid_to.isoformat() if f.valid_to else None,
                "historical": f.historical,
                "conflicts_with": list(f.conflicts_with),
                "disputed": f.id in owned.disputed if f.id else bool(f.conflicts_with),
                "note": f.note,
                "source_url": f.source_url,
                "source_type": f.source_type.value,
                "retrieved": f.retrieved.isoformat(),
                "confidence": f.confidence.value,
            }
            for f in owned.facts
        ],
    }


def _finding(item: SdkFinding) -> dict[str, Any]:
    sdk = item.sdk
    return {
        "sdk_id": item.sdk_id,
        "name": sdk.name,
        "category": sdk.category,
        "version": item.version,
        "version_source": item.version_source,
        "confidence": item.confidence.value,
        "independent_sources": list(item.sources),
        "signal_counts": signal_counts(item.evidence),
        "owner_known": not sdk.owner_unknown,
        "ownership": _ownership(ownership(sdk)),
        "evidence": [_signal(s) for s in item.evidence],
    }


def _setting(item: SettingResult) -> dict[str, Any]:
    s = item.setting
    return {
        "sdk_id": item.sdk_id,
        "name": s.name,
        "where": s.where,
        "key": s.key,
        "status": item.status.value,
        "value": item.value,
        "safe_value": s.safe_value,
        "location": item.location,
        "doc_url": s.doc_url,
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
                "ecosystem": link.package.ecosystem,
                "name": link.package.name,
                "version": link.package.version,
                "role": link.package.role,
                "strength": "strong" if link.package.strong else "weak",
                "sdk_id": link.sdk_id,
                "native_sdk_found": link.native,
                "evidence": [_signal(s) for s in link.package.evidence],
            }
            for link in item.links
        ],
    }


def to_dict(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput] = (),
    min_confidence: Confidence = Confidence.LOW,
    hidden: Sequence[str] = (),
) -> dict[str, Any]:
    """The JSON document, schema version 1. docs/output-schema.md describes every field.
    `reports` are the outputs of the reports chosen; `hidden` the SDK ids left out of
    `findings` because their confidence is below `min_confidence`."""
    app = result.identity
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": {"name": "sdklens", "version": tool_version, "registry_sdks": result.registry_size},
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
        "findings": [_finding(f) for f in result.findings],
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
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


# --- Markdown -------------------------------------------------------------------------------


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return lines + [""]


def _owner_cell(item: SdkFinding) -> str:
    if item.sdk.owner_unknown:
        return "unknown (not researched yet)"
    owned = ownership(item.sdk)
    text = "; ".join(owned.owners) or "see the facts below"
    return text + (" (sources disagree)" if owned.sources_disagree else "")


def _fact_line(fact: Fact, disputed: frozenset[str]) -> str:
    extras = [
        x
        for x in (
            fact.scope,
            f"control: {fact.control_type.value}" if fact.control_type else None,
            f"LEI status: {fact.lei_status.value}" if fact.lei_status else None,
            f"from {fact.valid_from}" if fact.valid_from else None,
            f"until {fact.valid_to}" if fact.valid_to else None,
        )
        if x
    ]
    line = f"- {fact.field.value}: {fact.value}"
    if extras:
        line += f" ({'; '.join(extras)})"
    line += (
        f" - {fact.statement} Source: {fact.source_url} ({fact.source_type.value}, "
        f"read {fact.retrieved}, confidence {fact.confidence.value})."
    )
    if fact.note:
        line += f" Note: {fact.note}"
    if fact.conflicts_with or (fact.id is not None and fact.id in disputed):
        line += " **Sources disagree on this.**"
    return line


def _ownership_lines(item: SdkFinding) -> list[str]:
    if item.sdk.owner_unknown:
        return ["Owner: unknown (not researched yet).", ""]
    owned = ownership(item.sdk)
    out = [
        "Ownership, as the sources state it:",
        "",
        f"- Owner: {'; '.join(owned.owners) or 'not stated'}",
        f"- Ultimate parent: {'; '.join(owned.ultimate_parents) or 'not stated'}",
        f"- Countries named: {', '.join(owned.countries) or 'none'}",
    ]
    if owned.sources_disagree:
        out.append("- Sources disagree: both sides are listed below.")
    out += ["", "Facts:", ""]
    out += [_fact_line(f, owned.disputed) for f in owned.facts]
    return out + [""]


def render_markdown(
    result: ScanResult,
    tool_version: str,
    reports: Sequence[ReportOutput] = (),
    min_confidence: Confidence = Confidence.LOW,
    hidden: Sequence[str] = (),
) -> str:
    """The scan summary, then each chosen report as its own section."""
    app = result.identity
    out = [f"# sdklens scan: {app.app_id}", ""]
    version = app.version_name or "unknown"
    if app.version_code:
        version += f" ({app.version_code})"
    out += [
        f"- Platform: {app.platform}, version {version}",
        f"- Input: {app.input_kind.value} ({', '.join(app.files)})"
        + (" - partial, see below" if app.partial else ""),
        f"- sdklens {tool_version}, registry of {result.registry_size} SDKs",
        "",
        f"> {result.limits}",
        "",
    ]
    if hidden:
        out += [
            f"{len(hidden)} SDK(s) found with confidence below {min_confidence.value} are not "
            f"shown: {', '.join(f'`{h}`' for h in hidden)}.",
            "",
        ]
    if result.unreadable:
        out += [
            "## Not read: check this first",
            "",
            "Parts of the app sdklens could not read. SDKs that show up only there can be "
            "missing below.",
            "",
        ]
        out += [f"- **{u}**" for u in result.unreadable] + [""]
    out += ["## SDKs found", ""]
    if result.findings:
        out += _table(
            ["SDK", "Category", "Version", "Confidence", "Owner"],
            [
                [
                    f"{f.sdk.name} (`{f.sdk_id}`)",
                    f.sdk.category,
                    f.version or "unknown",
                    f.confidence.value,
                    _owner_cell(f),
                ]
                for f in result.findings
            ],
        )
        for f in result.findings:
            out += [f"### {f.sdk.name}", ""]
            for s in f.evidence:
                detail = f" ({s.detail})" if s.detail else ""
                out.append(f"- {s.kind.value}: `{s.value}` in {s.location}{detail}")
            out.append("")
            out += _ownership_lines(f)
    elif hidden:
        out += [
            f"No SDK at or above `{min_confidence.value}` confidence; {len(hidden)} "
            "lower-confidence SDK(s) hidden (see above).",
            "",
        ]
    else:
        out += ["No SDK from the registry was found.", ""]

    if result.settings:
        out += ["## Settings", ""]
        out += _table(
            ["SDK", "Setting", "Key", "Status", "Value", "Safer value", "Docs"],
            [
                [
                    s.sdk_id,
                    s.setting.name,
                    f"`{s.setting.key}`",
                    STATUS_TEXT[s.status],
                    s.value if s.value is not None else "-",
                    s.setting.safe_value,
                    s.setting.doc_url,
                ]
                for s in result.settings
            ],
        )

    if result.age_signals:
        out += ["## Age signals", ""]
        for a in result.age_signals:
            seen = "; ".join(f"{s.kind.value} `{s.value}` in {s.location}" for s in a.evidence)
            found = f"found ({seen})" if seen else "found" if a.found else "not found"
            out.append(f"- {a.name}: {found}")
        out.append("")

    out += manifest_markdown(result)

    out += ["## Data the app can reach", "", result.data_reach_note, ""]
    if result.data_reach:
        out += _table(
            ["Data", "From", "Attributed to"],
            [
                [
                    r.label,
                    ", ".join(p.name for p in r.permissions)
                    or "declared: " + ", ".join(short(t) for t in r.declared),
                    who(result, r.attributed_to),
                ]
                for r in result.data_reach
            ],
        )
    else:
        out += ["No permission that maps to personal data was found.", ""]

    if result.entitlements:
        out += ["## Entitlements", ""]
        out += [f"- `{s.value}`: {s.detail}" for s in result.entitlements] + [""]

    roots = result.unmatched_roots
    if roots:
        out += [
            "## Other third-party code",
            "",
            "Package roots that are not the app's own and not in the registry. Not findings: "
            "a list to check when growing the registry.",
            "",
        ]
        out += _table(
            ["Root", "Classes", "Packages"],
            [[f"`{r.root}`", r.classes, r.packages] for r in roots[:MARKDOWN_ROOTS]],
        )
        if len(roots) > MARKDOWN_ROOTS:
            out += [f"...and {len(roots) - MARKDOWN_ROOTS} more (see the JSON output).", ""]
    if result.unmatched_version_files:
        out += ["## Other library version files", ""]
        out += [
            f"- `{s.value}`: {s.detail or 'no version'}" for s in result.unmatched_version_files
        ]
        out.append("")

    if result.unmatched_native_libs:
        out += ["## Other native libraries", ""]
        out += [f"- `{s.value}` ({s.detail})" for s in result.unmatched_native_libs]
        out.append("")

    if result.unmatched_bundles:
        out += [
            "## Other frameworks and bundles",
            "",
            "Not the app's own and not in the registry. Not findings: a list to check when "
            "growing the registry.",
            "",
        ]
        out += [
            f"- {s.kind.value}: `{s.value}` in {s.location}"
            + (f" ({s.detail})" if s.detail else "")
            for s in result.unmatched_bundles
        ]
        out.append("")
    out += _framework_markdown(result)
    out += source_markdown(result)
    if result.notes:
        out += ["## Notes", ""] + [f"- {n}" for n in result.notes] + [""]
    for report in reports:
        out += [*report.markdown, ""]
    if result.run is not None:
        run = result.run
        out += [
            "---",
            "",
            f"Run: sdklens {run.sdklens_version}, registry {run.registry_version or '-'} "
            f"({run.registry_content_hash or 'no hash'}), config {run.config_path or 'none'}, "
            f"started {run.started_at}, {run.duration_seconds} s, scan {run.status}.",
        ]
    return "\n".join(out).rstrip("\n") + "\n"


MARKDOWN_PACKAGES = 60  # Markdown lists this many packages per framework; JSON lists them all


def _framework_markdown(result: ScanResult) -> list[str]:
    out: list[str] = []
    for item in result.frameworks:
        fw = item.framework
        out += [f"## Framework: {fw.name}", ""]
        version = fw.version or "not visible"
        if fw.version_source:
            version += f" (from {fw.version_source})"
        out.append(f"- Version: {version}")
        out += [f"- {key.replace('_', ' ')}: {value}" for key, value in fw.details]
        deps = [link for link in item.links if link.package.role == "dependency"]
        others = [link for link in item.links if link.package.role != "dependency"]
        strong = sum(1 for link in deps if link.package.strong)
        out += [
            f"- Packages: {len(deps)} third-party ({strong} named exactly, "
            f"{len(deps) - strong} only in other strings: weak)",
            "",
        ]
        if deps:
            rows: list[list[object]] = []
            for link in deps[:MARKDOWN_PACKAGES]:
                package = link.package
                sdk = "-"
                if link.sdk_id:
                    native = "native SDK found" if link.native else "no native part found"
                    sdk = f"`{link.sdk_id}` ({native})"
                first = package.evidence[0]
                rows.append(
                    [
                        f"`{package.name}`" + (f" {package.version}" if package.version else ""),
                        "strong" if package.strong else "weak",
                        f"{first.kind.value} in {first.location}",
                        sdk,
                    ]
                )
            out += _table(["Package", "Strength", "Evidence", "Registry SDK"], rows)
            if len(deps) > MARKDOWN_PACKAGES:
                out += [f"...and {len(deps) - MARKDOWN_PACKAGES} more (see the JSON output).", ""]
        if others:
            out += [
                "Not third-party: "
                + ", ".join(f"`{link.package.name}` ({link.package.role})" for link in others),
                "",
            ]
    return out
