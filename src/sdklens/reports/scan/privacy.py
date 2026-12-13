"""The privacy-manifest part of the scan output (iOS), as JSON and as Markdown."""

from __future__ import annotations

from typing import Any

from sdklens.core import APP, BUNDLE_PREFIX, DeclaredPrivacy, ScanResult
from sdklens.reports.common import cell, code, md

_PREFIXES = ("NSPrivacyCollectedDataTypePurpose", "NSPrivacyCollectedDataType",
             "NSPrivacyAccessedAPICategory")  # fmt: skip


def short(name: str) -> str:
    """NSPrivacyCollectedDataTypeDeviceID -> DeviceID, for people."""
    for prefix in _PREFIXES:
        if name.startswith(prefix) and len(name) > len(prefix):
            return name[len(prefix) :]
    return name


def manifest_dict(item: DeclaredPrivacy) -> dict[str, Any]:
    m = item.manifest
    return {
        "location": m.location,
        "bundle": m.bundle,
        "attributed_to": item.attributed_to,
        "tracking": m.tracking,
        "tracking_domains": list(m.tracking_domains),
        "collected": [
            {
                "type": c.type,
                "linked": c.linked,
                "tracking": c.tracking,
                "purposes": list(c.purposes),
            }
            for c in m.collected
        ],
        "accessed_apis": [{"type": a.type, "reasons": list(a.reasons)} for a in m.accessed_apis],
        "error": m.error,
    }


def who(result: ScanResult, attributed_to: str) -> str:
    """'the app', an SDK's name, or 'bundle X (not in the registry)'."""
    if attributed_to == APP:
        return "the app"
    if attributed_to.startswith(BUNDLE_PREFIX):
        return f"bundle {attributed_to.removeprefix(BUNDLE_PREFIX)} (not in the registry)"
    for f in result.findings:
        if f.sdk_id == attributed_to:
            return f.sdk.name
    return attributed_to


def _yes_no(value: bool | None) -> str:
    return "not stated" if value is None else ("yes" if value else "no")


def manifest_markdown(result: ScanResult) -> list[str]:
    if not result.privacy_manifests:
        return []
    out = [
        "## Privacy manifests",
        "",
        "What each bundle's PrivacyInfo.xcprivacy declares. A manifest inside an SDK's bundle "
        "is the SDK's own declaration.",
        "",
    ]
    ordered = sorted(result.privacy_manifests, key=lambda d: d.attributed_to == APP)
    for item in ordered:
        m = item.manifest
        if item.attributed_to == APP:
            out += [f"### The app's own: {code(m.location)}", ""]
        else:
            name = who(result, item.attributed_to)
            whose = "bundle's" if item.attributed_to.startswith(BUNDLE_PREFIX) else "SDK's"
            out += [
                f"### {md(name)}: declared by the {whose} privacy manifest",
                "",
                f"- File: {code(m.location)}",
            ]
        if m.error:
            out += [f"- Not readable: {md(m.error)}", ""]
            continue
        out.append(f"- Tracking (NSPrivacyTracking): {_yes_no(m.tracking)}")
        if m.tracking_domains:
            out.append("- Tracking domains: " + ", ".join(code(d) for d in m.tracking_domains))
        if m.accessed_apis:
            apis = "; ".join(
                f"{md(short(a.type))} ({md(', '.join(a.reasons) or 'no reason given')})"
                for a in m.accessed_apis
            )
            out.append(f"- Required-reason APIs: {apis}")
        out.append("")
        if m.collected:
            out += [
                "| Data collected | Linked to the user | Used for tracking | Purposes |",
                "|---|---|---|---|",
            ]
            out += [
                f"| {cell(md(short(c.type)))} | {_yes_no(c.linked)} | {_yes_no(c.tracking)} | "
                f"{cell(md(', '.join(short(p) for p in c.purposes) or '-'))} |"
                for c in m.collected
            ]
            out.append("")
        else:
            out += ["No collected data types declared.", ""]
    return out
