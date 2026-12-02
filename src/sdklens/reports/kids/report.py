"""The kids report: ad, analytics, attribution and tracking SDKs found, their child-safe
settings, the platform age-signal APIs, what their own iOS privacy manifests declare about
tracking, and the data the app can reach that matters for children.

It helps list third parties and check settings. It does not decide whether an app is directed
to children, and it says so.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

from sdklens.core import (
    APP,
    LIMITS,
    NOTE,
    WARNING,
    ReportContext,
    ReportOutput,
    SarifResult,
    SarifRule,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
)

FOUND_SAFE = "found_safe"
FOUND_UNSAFE = "found_unsafe"
NOT_FOUND = "not_found"
SET_IN_CODE = "set_in_code"
SERVER_SIDE = "server_side"
UNRESOLVED = "unresolved"
NOT_CHECKED = "not_checked"
FOUND_IN_SOURCE = "found_in_source"

STATUS_TEXT = {
    FOUND_SAFE: "found, with the safer value",
    FOUND_UNSAFE: "found, with a value that is not the safer one",
    NOT_FOUND: "not found in the build (the SDK's default applies)",
    SET_IN_CODE: "set in code: not visible in a built app (see the docs link)",
    SERVER_SIDE: "a server-side setting: not visible in the app",
    UNRESOLVED: "set from a resource sdklens does not resolve yet",
    NOT_CHECKED: "not checked yet",
    FOUND_IN_SOURCE: "found in the source code (--source); the value is shown when it is a literal",
}

RULES = (
    SarifRule(
        "sdklens/kids/unsafe-setting",
        "KidsUnsafeSetting",
        "A child-safety setting of an SDK is set to a value that is not the safer one.",
    ),
    SarifRule(
        "sdklens/kids/missing-setting",
        "KidsMissingSetting",
        "A child-safety setting of an SDK was not found in the build, so the SDK's default "
        "applies.",
    ),
    SarifRule(
        "sdklens/kids/third-party-sdk",
        "KidsThirdPartySdk",
        "An ad, analytics, attribution or tracking SDK is in the app.",
    ),
)


@cache
def kids_data() -> dict[str, Any]:
    text = resources.files("sdklens.reports.kids").joinpath("data/coppa.toml")
    return tomllib.loads(text.read_text("utf-8"))


def setting_status(item: SettingResult) -> str:
    status = item.status
    if status is SettingStatus.SAFE:
        return FOUND_SAFE
    if status is SettingStatus.NOT_SAFE:
        return FOUND_UNSAFE
    if status is SettingStatus.NOT_SET:
        return NOT_FOUND
    if status is SettingStatus.NOT_VISIBLE:
        return SET_IN_CODE
    if status is SettingStatus.IN_SOURCE:
        return FOUND_IN_SOURCE
    if status is SettingStatus.UNRESOLVED:
        return UNRESOLVED
    if item.setting.where.lower().startswith("server"):
        return SERVER_SIDE
    return NOT_CHECKED


def _setting(item: SettingResult) -> dict[str, Any]:
    s = item.setting
    status = setting_status(item)
    return {
        "name": s.name,
        "key": s.key,
        "where": s.where,
        "status": status,
        "status_text": STATUS_TEXT[status],
        "value": item.value,
        "safe_value": s.safe_value,
        "location": item.location,
        "doc_url": s.doc_url,
    }


def _sdk(item: SdkFinding, result: ScanResult, categories: list[str]) -> dict[str, Any] | None:
    manifests = [d.manifest for d in result.privacy_manifests if d.attributed_to == item.sdk_id]
    reasons = []
    if item.sdk.category in categories:
        reasons.append(f"registry category: {item.sdk.category}")
    if any(m.tracking for m in manifests):
        reasons.append("its privacy manifest says NSPrivacyTracking = true")
    if not reasons:
        return None
    return {
        "sdk_id": item.sdk_id,
        "name": item.sdk.name,
        "category": item.sdk.category,
        "confidence": item.confidence.value,
        "reasons": reasons,
        "settings": [_setting(s) for s in result.settings if s.sdk_id == item.sdk_id],
        "privacy_manifests": [
            {
                "location": m.location,
                "tracking": m.tracking,
                "tracking_domains": list(m.tracking_domains),
                "error": m.error,
            }
            for m in manifests
        ],
    }


def build_data(result: ScanResult, context: ReportContext) -> dict[str, Any]:
    data = kids_data()
    sdks = [
        s
        for s in (_sdk(item, result, data["categories"]) for item in result.findings)
        if s is not None
    ]
    statuses = [setting["status"] for s in sdks for setting in s["settings"]]
    return {
        "scope_note": data["scope_note"],
        "limits": LIMITS,
        "min_confidence": context.min_confidence.value,
        "hidden_below_min_confidence": len(context.hidden_findings),
        "summary": {
            "sdks": len(sdks),
            **{status: statuses.count(status) for status in STATUS_TEXT},
        },
        "sdks": sdks,
        "age_signals": [
            {"id": a.sdk_id, "name": a.name, "found": a.found, "kind": a.kind}
            for a in result.age_signals
        ],
        "data_reach": [
            {
                "category": r.category,
                "label": r.label,
                "attributed_to": r.attributed_to,
                "basis": r.basis,
            }
            for r in result.data_reach
            if r.category in data["reach"]
        ],
        "rules": [
            {
                "id": r["id"],
                "text": r["text"],
                "citation": r["citation"],
                "source_url": r["source_url"],
                "retrieved": r["retrieved"].isoformat(),
            }
            for r in data["rule"]
        ],
    }


def _sarif(data: dict[str, Any]) -> tuple[SarifResult, ...]:
    out = []
    for sdk in data["sdks"]:
        props = {"sdk_id": sdk["sdk_id"], "confidence": sdk["confidence"]}
        out.append(
            SarifResult(
                RULES[2].id,
                NOTE,
                f"{sdk['name']} is in the app ({'; '.join(sdk['reasons'])}).",
                props,
            )
        )
        for s in sdk["settings"]:
            if s["status"] == FOUND_UNSAFE:
                rule, level = RULES[0].id, WARNING
            elif s["status"] == NOT_FOUND:
                rule, level = RULES[1].id, NOTE
            else:
                continue
            out.append(
                SarifResult(
                    rule,
                    level,
                    f"{sdk['name']}: {s['name']} (`{s['key']}`) is {s['status_text']}. "
                    f"Safer value: {s['safe_value']}. Docs: {s['doc_url']}",
                    {**props, "setting": s["key"], "status": s["status"]},
                )
            )
    return tuple(out)


def _who(attributed_to: str) -> str:
    return "the whole app" if attributed_to == APP else attributed_to


def _yes_no(value: bool | None) -> str:
    return "not stated" if value is None else ("yes" if value else "no")


def build_markdown(data: dict[str, Any]) -> list[str]:
    out = [
        "## Kids report: third parties and child-safety settings",
        "",
        f"> {data['scope_note']} Evidence for review, not legal advice.",
        "",
    ]
    out += [f"- {r['text']} ({r['citation']}, {r['source_url']})" for r in data["rules"]]
    out.append("")
    summary = data["summary"]
    out += [
        f"Ad, analytics, attribution and tracking SDKs found: {summary['sdks']}. Settings: "
        f"{summary[FOUND_UNSAFE]} not at the safer value, {summary[NOT_FOUND]} not found in "
        f"the build, {summary[SET_IN_CODE]} set in code (not visible in a built app)"
        + (
            f", {summary[FOUND_IN_SOURCE]} found in the source code."
            if summary[FOUND_IN_SOURCE]
            else "."
        ),
        "",
    ]
    hidden = data["hidden_below_min_confidence"]
    if hidden:
        out += [
            f"{hidden} SDK(s) found with confidence below {data['min_confidence']} are not shown.",
            "",
        ]
    if not data["sdks"]:
        out += ["No ad, analytics, attribution or tracking SDK from the registry was found.", ""]
    for sdk in data["sdks"]:
        out += [
            f"### {sdk['name']} (`{sdk['sdk_id']}`)",
            "",
            f"- Why listed: {'; '.join(sdk['reasons'])}",
            f"- Detection confidence: {sdk['confidence']}",
        ]
        for m in sdk["privacy_manifests"]:
            domains = ", ".join(f"`{d}`" for d in m["tracking_domains"]) or "none"
            out.append(
                f"- Privacy manifest `{m['location']}`: tracking "
                f"(NSPrivacyTracking) {_yes_no(m['tracking'])}; tracking domains: {domains}"
            )
        out.append("")
        if sdk["settings"]:
            out += [
                "| Setting | Key | Status | Value | Safer value | Docs |",
                "|---|---|---|---|---|---|",
            ]
            out += [
                f"| {s['name']} | `{s['key']}` | {s['status_text']} | "
                f"{s['value'] if s['value'] is not None else '-'} | {s['safe_value']} | "
                f"{s['doc_url']} |"
                for s in sdk["settings"]
            ]
        else:
            out.append("The registry lists no child-safety settings for this SDK yet.")
        out.append("")
    out += ["### Age-signal APIs", ""]
    if data["age_signals"]:
        out += [
            f"- {a['name']}: {'found' if a['found'] else 'not found'}" for a in data["age_signals"]
        ]
    else:
        out.append("- No age-signal API applies to this platform in the registry.")
    out += ["", "### Data the app can reach that matters for children", ""]
    if data["data_reach"]:
        out += [
            f"- {r['label']} (from: {r['basis']}; attributed to: {_who(r['attributed_to'])})"
            for r in data["data_reach"]
        ]
    else:
        out.append("- None of location, contacts, camera, microphone or advertising ID.")
    out += [
        "",
        "Can reach, not sends: this shows what the app's permissions and declarations allow.",
        "",
    ]
    return out


@dataclass(frozen=True, slots=True)
class KidsReport:
    name: str = "kids"

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput:
        data = build_data(result, context)
        return ReportOutput(self.name, data, tuple(build_markdown(data)), RULES, _sarif(data))
