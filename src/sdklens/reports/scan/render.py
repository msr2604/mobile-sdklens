"""Turns a ScanResult into the versioned JSON document (docs/output-schema.md) or Markdown."""

from __future__ import annotations

import json
from typing import Any

from sdklens.core import (
    DataReach,
    PackageRoot,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
    Signal,
)

SCHEMA_VERSION = 1
MARKDOWN_ROOTS = 30  # Markdown lists this many unmatched roots; JSON lists them all

STATUS_TEXT = {
    SettingStatus.SAFE: "set to the safer value",
    SettingStatus.NOT_SAFE: "set, not to the safer value",
    SettingStatus.NOT_SET: "not in the manifest (the SDK's default applies)",
    SettingStatus.UNRESOLVED: "set from a resource sdklens does not resolve",
    SettingStatus.NOT_VISIBLE: "not visible in the manifest; set in code",
    SettingStatus.NOT_CHECKED: "not checked yet",
}


def _signal(signal: Signal) -> dict[str, Any]:
    return {
        "kind": signal.kind.value,
        "value": signal.value,
        "location": signal.location,
        "detail": signal.detail,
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
        "owner_known": not sdk.owner_unknown,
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
    }


def _root(item: PackageRoot) -> dict[str, Any]:
    return {
        "root": item.root,
        "classes": item.classes,
        "packages": item.packages,
        "locations": list(item.locations),
    }


def to_dict(result: ScanResult, tool_version: str) -> dict[str, Any]:
    """The JSON document, schema version 1. docs/output-schema.md describes every field."""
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
            {"sdk_id": a.sdk_id, "name": a.name, "found": a.found} for a in result.age_signals
        ],
        "permissions": [{"name": p.name, "max_sdk": p.max_sdk} for p in result.permissions],
        "data_reach": {
            "note": result.data_reach_note,
            "categories": [_reach(r) for r in result.data_reach],
        },
        "queries": [_signal(s) for s in result.queries],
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
        },
        "unreadable": list(result.unreadable),
        "notes": list(result.notes),
        "stats": dict(result.stats),
        "limits": result.limits,
    }


def render_json(result: ScanResult, tool_version: str) -> str:
    return json.dumps(to_dict(result, tool_version), indent=2, ensure_ascii=False) + "\n"


# --- Markdown -------------------------------------------------------------------------------


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return lines + [""]


def render_markdown(result: ScanResult, tool_version: str) -> str:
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
        "## SDKs found",
        "",
    ]
    if result.findings:
        out += _table(
            ["SDK", "Category", "Version", "Confidence", "Owner"],
            [
                [
                    f"{f.sdk.name} (`{f.sdk_id}`)",
                    f.sdk.category,
                    f.version or "unknown",
                    f.confidence.value,
                    "unknown (not researched yet)" if f.sdk.owner_unknown else "see registry",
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
            out.append(f"- {a.name}: {'found' if a.found else 'not found'}")
        out.append("")

    out += ["## Data the app can reach", "", result.data_reach_note, ""]
    if result.data_reach:
        out += _table(
            ["Data", "Permissions"],
            [[r.label, ", ".join(p.name for p in r.permissions)] for r in result.data_reach],
        )
    else:
        out += ["No permission that maps to personal data was found.", ""]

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

    if result.unreadable:
        out += ["## Not read", ""] + [f"- {u}" for u in result.unreadable] + [""]
    if result.notes:
        out += ["## Notes", ""] + [f"- {n}" for n in result.notes] + [""]
    return "\n".join(out).rstrip("\n") + "\n"
