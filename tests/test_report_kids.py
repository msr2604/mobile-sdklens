"""The kids report, on synthetic scan results and the real registry."""

from __future__ import annotations

import dataclasses
import json
import re
from typing import Any

from report_helpers import context, registry, scan_result, tracking_manifest
from sdklens.core import NOTE, WARNING, AgeSignalCheck, Confidence, SettingStatus
from sdklens.core.wording import setting_note
from sdklens.registry.schema import Setting
from sdklens.reports.kids import KidsReport, build_data


def _sdks(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["sdk_id"]: s for s in data["sdks"]}


def test_lists_ad_analytics_attribution_sdks_only() -> None:
    data = build_data(scan_result(["google_mobile_ads", "firebase_analytics", "jpush"]), context())
    sdks = _sdks(data)
    assert set(sdks) == {"google_mobile_ads", "firebase_analytics"}  # push is not listed
    assert sdks["google_mobile_ads"]["reasons"] == ["registry category: ads"]
    assert sdks["google_mobile_ads"]["confidence"] == "medium"


def test_sdk_with_tracking_privacy_manifest_is_listed() -> None:
    result = scan_result(["jpush"], manifests=[tracking_manifest("jpush")], platform="ios")
    jpush = _sdks(build_data(result, context()))["jpush"]
    assert "NSPrivacyTracking = true" in jpush["reasons"][0]
    assert jpush["privacy_manifests"][0]["tracking"] is True
    assert jpush["privacy_manifests"][0]["tracking_domains"] == ["t.example.com"]


def test_setting_statuses() -> None:
    result = scan_result(
        ["firebase_analytics", "google_mobile_ads"],
        settings={
            "firebase_analytics_collection_enabled": SettingStatus.SAFE,
            "google_analytics_adid_collection_enabled": SettingStatus.NOT_SAFE,
        },
    )
    data = build_data(result, context())
    statuses = {s["key"]: s["status"] for sdk in data["sdks"] for s in sdk["settings"]}
    assert statuses["firebase_analytics_collection_enabled"] == "at_documented_value"
    assert statuses["google_analytics_adid_collection_enabled"] == "differs_from_documented_value"
    assert statuses["setAgeRestrictedTreatment"] == "set_in_code"
    assert "not_found" in statuses.values()
    gma = _sdks(data)["google_mobile_ads"]["settings"][0]
    assert gma["doc_url"].startswith("https://developers.google.com/")
    assert gma["documented_value"] and "safe_value" not in gma
    summary = data["summary"]
    assert summary["differs_from_documented_value"] == 1
    assert summary["checked"] == 2  # one at the documented value, one differing
    assert summary["not_visible"] == summary["set_in_code"] == 2
    assert summary["settings"] == len(statuses)
    texts = " ".join(s["status_text"] for sdk in data["sdks"] for s in sdk["settings"])
    assert not re.search(r"\b(safe|unsafe|safer|violation)\b", texts)


def test_sdk_without_documented_settings_is_unknown_not_zero() -> None:
    """C4: Matomo-style: the registry lists no settings, so the report says so."""
    sdk = dataclasses.replace(registry().sdk("google_mobile_ads"), id="bare", name="Bare Ads",
                              settings=())  # fmt: skip
    out = KidsReport().build(scan_result([sdk]), context())
    assert out.data["summary"]["sdks_without_documented_settings"] == 1
    assert out.data["summary"]["checked"] == 0
    text = "\n".join(out.markdown)
    assert "no documented settings in the registry (unknown, not zero)" in text
    assert "No documented settings in the registry for this SDK." in text


def test_auto_init_is_never_called_safe() -> None:
    """PE-21: a documented auto-init value gets a note that the app may start the SDK in code."""
    result = scan_result(["sentry"], settings={"io.sentry.auto-init": SettingStatus.SAFE})
    notes = [setting_note(s) for s in result.settings if s.setting.key == "io.sentry.auto-init"]
    assert notes and "may still start the SDK in its own code" in str(notes[0])


def test_weak_only_sdk_is_possible() -> None:
    result = scan_result(["google_mobile_ads"], confidence={"google_mobile_ads": Confidence.LOW})
    out = KidsReport().build(result, context())
    assert _sdks(out.data)["google_mobile_ads"]["detection"] == "possible"
    assert out.data["summary"]["sdks_possible"] == 1
    assert "### Google Mobile Ads SDK (AdMob) (possible)" in "\n".join(out.markdown)


def test_server_side_setting() -> None:
    sdk = registry().sdk("google_mobile_ads")
    server = Setting(
        name="Child treatment in the ad console",
        platform=sdk.settings[0].platform,
        where="server: AdMob console",
        key="console_flag",
        safe_value="on",
        doc_url="https://example.com/docs",
    )
    result = scan_result(
        [dataclasses.replace(sdk, settings=(server,))],
        settings={"console_flag": SettingStatus.NOT_CHECKED},
    )
    setting = _sdks(build_data(result, context()))["google_mobile_ads"]["settings"][0]
    assert setting["status"] == "server_side"
    assert "server-side" in setting["status_text"]


def test_age_apis_and_kid_data_reach() -> None:
    result = scan_result(
        ["google_mobile_ads"],
        permissions=[
            "android.permission.ACCESS_FINE_LOCATION",
            "android.permission.CAMERA",
            "android.permission.READ_CALENDAR",
            "com.google.android.gms.permission.AD_ID",
        ],
        age=[AgeSignalCheck("google_play_age_signals", "Google Play Age Signals API", True)],
    )
    data = build_data(result, context())
    assert data["age_signals"] == [
        {
            "sdk_id": "google_play_age_signals",
            "name": "Google Play Age Signals API",
            "found": True,
            "kind": "sdk",
            "below_min_confidence": False,
        }
    ]
    reach = [r["category"] for r in data["data_reach"]]
    assert reach == ["location_precise", "camera", "advertising_id"]  # not calendar


def test_context_and_citations() -> None:
    out = KidsReport().build(scan_result(["google_mobile_ads"]), context())
    assert "does not decide whether your app is directed to children" in out.data["scope_note"]
    rules = {r["id"]: r for r in out.data["rules"]}
    assert rules["coppa_applicability"]["citation"] == "16 CFR 312.3"
    assert "actual knowledge" in rules["coppa_applicability"]["text"]
    consent = rules["coppa_separate_consent"]
    assert consent["citation"].startswith("16 CFR 312.5(a)(2)")
    assert "compliance required by 2026-04-22" in consent["text"]
    assert "effective 2025-06-23" in consent["text"]
    assert "targeted advertising" not in json.dumps(out.data)  # not in the rule's text
    assert rules["coppa_internal_operations"]["citation"] == "16 CFR 312.5(c)(7)"
    assert all(r["source_url"].startswith("https://www.ecfr.gov/") for r in rules.values())
    assert all(r["retrieved"] == "2026-12-02" for r in rules.values())
    text = "\n".join(out.markdown)
    assert text.startswith("## Kids report")
    assert "separate verifiable parental consent" in text
    assert "child-safety" not in text.lower()


def test_rule_context_only_when_an_sdk_is_listed() -> None:
    out = KidsReport().build(scan_result(["sentry"]), context())
    assert out.data["sdks"] == []
    text = "\n".join(out.markdown)
    assert "COPPA context is not shown" in text
    assert "312.5" not in text


def test_sarif_unsafe_and_missing_settings() -> None:
    result = scan_result(
        ["firebase_analytics"],
        settings={"google_analytics_adid_collection_enabled": SettingStatus.NOT_SAFE},
    )
    out = KidsReport().build(result, context())
    by_rule: dict[str, list[str]] = {}
    for r in out.results:
        by_rule.setdefault(r.rule_id, []).append(r.level)
    assert by_rule["sdklens/kids/setting-differs"] == [WARNING]
    assert set(by_rule["sdklens/kids/setting-not-found"]) == {NOTE}
    assert set(by_rule) == {"sdklens/kids/setting-differs", "sdklens/kids/setting-not-found"}
    assert all(r.level in (NOTE, WARNING) for r in out.results)
    assert all("not legal advice" in r.message for r in out.results)
    assert not any(re.search(r"\b(un)?safe\b", r.message) for r in out.results)


def test_hidden_count() -> None:
    data = build_data(scan_result([]), context(hidden=["unity_ads"]))
    assert data["hidden_below_min_confidence"] == 1
    assert data["sdks"] == []
