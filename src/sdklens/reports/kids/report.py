"""The kids report: ad, analytics, attribution and tracking SDKs found, their settings for
child-directed treatment, what their own iOS privacy manifests declare about tracking, and
the rule text it cites.

It lists third parties and checks settings. It does not decide whether an app is directed to
children or whether a rule applies, and it says so. Settings are described as found at the
value the registry documents for child-directed use, differing from it, not found in the
build, or set in code: never as "safe" or "unsafe". An SDK with no settings in the registry is
"no documented settings", never zero issues.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

from sdklens.core import (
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
)
from sdklens.core.text import link, md
from sdklens.core.wording import (
    CHECKED,
    DIFFERS,
    FOUND_IN_SOURCE,
    NOT_FOUND,
    NOT_VISIBLE,
    SETTING_STATUSES,
    SETTING_TEXT,
    detection,
    setting_note,
    setting_status,
    settings_table,
)

HELP_URI = "https://github.com/msr2604/mobile-sdklens/blob/main/docs/output-schema.md#sarif"
RULE_DIFFERS = SarifRule(
    "sdklens/kids/setting-differs",
    "KidsSettingNotAtDocumentedValue",
    "A setting the SDK's documentation describes for child-directed use was found with a value "
    "other than the documented one. Evidence for review, not legal advice.",
    HELP_URI,
)
RULE_NOT_FOUND = SarifRule(
    "sdklens/kids/setting-not-found",
    "KidsSettingNotFound",
    "A setting the SDK's documentation describes for child-directed use was not found in the "
    "build, so the SDK's default applies. Evidence for review, not legal advice.",
    HELP_URI,
)
RULES = (RULE_DIFFERS, RULE_NOT_FOUND)


@cache
def kids_data() -> dict[str, Any]:
    text = resources.files("sdklens.reports.kids").joinpath("data/coppa.toml")
    return tomllib.loads(text.read_text("utf-8"))


def _setting(item: SettingResult) -> dict[str, Any]:
    s = item.setting
    status = setting_status(item)
    return {
        "name": s.name,
        "key": s.key,
        "where": s.where,
        "status": status,
        "status_text": SETTING_TEXT[status],
        "value": item.value,
        "documented_value": s.safe_value,
        "location": item.location,
        "doc_url": s.doc_url,
        "note": setting_note(item),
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
    settings = [_setting(s) for s in result.settings if s.sdk_id == item.sdk_id]
    return {
        "sdk_id": item.sdk_id,
        "name": item.sdk.name,
        "category": item.sdk.category,
        "confidence": item.confidence.value,
        "detection": detection(item.confidence),
        "reasons": reasons,
        "documented_settings": bool(settings),
        "settings": settings,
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
            "sdks_possible": sum(s["detection"] == "possible" for s in sdks),
            "sdks_without_documented_settings": sum(not s["documented_settings"] for s in sdks),
            "settings": len(statuses),
            "checked": sum(s in CHECKED for s in statuses),
            "not_visible": sum(s in NOT_VISIBLE for s in statuses),
            **{status: statuses.count(status) for status in SETTING_STATUSES},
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
        "rules_not_shown": None if sdks else data["not_shown"],
    }


def _sarif(data: dict[str, Any]) -> tuple[SarifResult, ...]:
    """A result per setting that differs from its documented value (warning) or was not found
    in the build (note). Listing an SDK is not a result on its own."""
    out = []
    for sdk in data["sdks"]:
        props = {"sdk_id": sdk["sdk_id"], "confidence": sdk["confidence"]}
        for s in sdk["settings"]:
            if s["status"] == DIFFERS:
                rule, level = RULE_DIFFERS.id, WARNING
            elif s["status"] == NOT_FOUND:
                rule, level = RULE_NOT_FOUND.id, NOTE
            else:
                continue
            out.append(
                SarifResult(
                    rule,
                    level,
                    f"{sdk['name']}: {s['name']} ({s['key']}): {s['status_text']}. Documented "
                    f"value for child-directed use: {s['documented_value']}. Docs: "
                    f"{s['doc_url']}. Evidence for review, not legal advice.",
                    {**props, "setting": s["key"], "status": s["status"]},
                )
            )
    return tuple(out)


def summary_line(data: dict[str, Any]) -> str:
    """One line for the scan's executive summary."""
    s = data["summary"]
    if not s["sdks"]:
        return "no ad, analytics, attribution or tracking SDK from the registry found"
    parts = [
        f"{s['sdks']} ad, analytics, attribution or tracking SDK(s)",
        f"settings: {s['checked']} checked in the build ({s['at_documented_value']} at the "
        f"documented child-directed value, {s[DIFFERS]} differ), {s[NOT_FOUND]} not found in "
        f"the build, {s['not_visible']} set in code or elsewhere (not visible)",
    ]
    if s[FOUND_IN_SOURCE]:
        parts.append(f"{s[FOUND_IN_SOURCE]} found in the source")
    if s["sdks_without_documented_settings"]:
        parts.append(
            f"{s['sdks_without_documented_settings']} SDK(s) with no documented settings in "
            "the registry (unknown, not zero)"
        )
    return "; ".join(parts)


def context_markdown(data: dict[str, Any]) -> list[str]:
    """The rule text, only when the report lists an SDK."""
    out = ["## Children's data: rule context", ""]
    if not data["sdks"]:
        return [*out, str(data["rules_not_shown"]), ""]
    out += [f"{data['scope_note']}", ""]
    out += [f"- {r['text']} ({r['citation']}, {link(r['source_url'])})" for r in data["rules"]]
    return [*out, ""]


def build_markdown(data: dict[str, Any]) -> list[str]:
    """The whole report on its own: used when it is rendered without the scan summary."""
    out = ["## Kids report: third parties and child-directed settings", ""]
    out += [f"- {summary_line(data)}.", ""]
    for sdk in data["sdks"]:
        out += [f"### {md(sdk['name'])} ({md(sdk['detection'])})", ""]
        if sdk["settings"]:
            out += [*settings_table(sdk["settings"]), ""]
        else:
            out += ["No documented settings in the registry for this SDK.", ""]
    return out + context_markdown(data)


@dataclass(frozen=True, slots=True)
class KidsReport:
    name: str = "kids"

    def build(self, result: ScanResult, context: ReportContext) -> ReportOutput:
        data = build_data(result, context)
        return ReportOutput(self.name, data, tuple(build_markdown(data)), RULES, _sarif(data))
