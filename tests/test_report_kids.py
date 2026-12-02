"""The kids report, on synthetic scan results and the real registry."""

from __future__ import annotations

import dataclasses
from typing import Any

from report_helpers import context, registry, scan_result, tracking_manifest
from sdklens.core import NOTE, WARNING, AgeSignalCheck, SettingStatus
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
    assert statuses["firebase_analytics_collection_enabled"] == "found_safe"
    assert statuses["google_analytics_adid_collection_enabled"] == "found_unsafe"
    assert statuses["setAgeRestrictedTreatment"] == "set_in_code"
    assert "not_found" in statuses.values()
    gma = _sdks(data)["google_mobile_ads"]["settings"][0]
    assert gma["doc_url"].startswith("https://developers.google.com/")
    assert data["summary"]["found_unsafe"] == 1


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
            "id": "google_play_age_signals",
            "name": "Google Play Age Signals API",
            "found": True,
            "kind": "sdk",
        }
    ]
    reach = [r["category"] for r in data["data_reach"]]
    assert reach == ["location_precise", "camera", "advertising_id"]  # not calendar


def test_context_and_citations() -> None:
    out = KidsReport().build(scan_result(["google_mobile_ads"]), context())
    assert "does not decide whether your app is directed to children" in out.data["scope_note"]
    urls = [r["source_url"] for r in out.data["rules"]]
    assert any(
        u.startswith("https://www.ftc.gov/news-events/news/press-releases/2025/01/") for u in urls
    )
    assert all(r["retrieved"] == "2026-12-01" for r in out.data["rules"])
    text = "\n".join(out.markdown)
    assert text.startswith("## Kids report")
    assert "separate verifiable parental consent" in text


def test_sarif_unsafe_and_missing_settings() -> None:
    result = scan_result(
        ["firebase_analytics"],
        settings={"google_analytics_adid_collection_enabled": SettingStatus.NOT_SAFE},
    )
    out = KidsReport().build(result, context())
    by_rule: dict[str, list[str]] = {}
    for r in out.results:
        by_rule.setdefault(r.rule_id, []).append(r.level)
    assert by_rule["sdklens/kids/unsafe-setting"] == [WARNING]
    assert set(by_rule["sdklens/kids/missing-setting"]) == {NOTE}
    assert by_rule["sdklens/kids/third-party-sdk"] == [NOTE]
    assert all(r.level in (NOTE, WARNING) for r in out.results)


def test_hidden_count() -> None:
    data = build_data(scan_result([]), context(hidden=["unity_ads"]))
    assert data["hidden_below_min_confidence"] == 1
    assert data["sdks"] == []
