"""The origin report, on synthetic scan results and the real registry."""

from __future__ import annotations

import dataclasses
import json
import re
from typing import Any

from report_helpers import context, registry, scan_result
from sdklens.core import NOTE, WARNING, Confidence, visible
from sdklens.reports.origin import STATUSES, OriginReport, build_data
from sdklens.reports.origin.report import rule_data

DOJ = "doj_28cfr202_601"
FOUR = ("jpush", "pushwoosh", "yandex_mobile_ads", "google_mobile_ads")
# Labels and loaded words the report must never use about a company or a list.
FORBIDDEN = re.compile(r"adversar|chinese|russian|spyware|controlled|risky|hostile", re.I)


def _sdks(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["sdk_id"]: s for s in data["sdks"]}


def test_statuses_and_summary() -> None:
    data = build_data(scan_result(FOUR), context())
    sdks = _sdks(data)
    assert sdks["jpush"]["status"] == "listed"
    assert sdks["yandex_mobile_ads"]["status"] == "listed"
    assert sdks["pushwoosh"]["status"] == "sources_disagree"
    assert sdks["google_mobile_ads"]["status"] == "not_listed"
    assert data["summary"] == {
        "listed": 2,
        "not_listed": 1,
        "owner_unknown": 0,
        "sources_disagree": 1,
    }
    assert set(data["summary"]) == set(STATUSES)


def test_jpush_contractual_control_and_country_lists() -> None:
    jpush = _sdks(build_data(scan_result(["jpush"]), context()))["jpush"]
    assert jpush["contractual_control"] is True
    parents = [e for e in jpush["owner_chain"] if e["role"] == "parent"]
    assert parents and all(p["control_type"] == "contractual_vie" for p in parents)
    assert len(parents[0]["sources"]) == 2  # two filings, one entry
    assert [e["role"] for e in jpush["owner_chain"]][0] == "owner"
    by_code = {(c["field"], c["code"]): c for c in jpush["countries"]}
    cn = by_code[("country_incorporation", "CN")]
    assert [ref["id"] for ref in cn["lists"]] == [DOJ, "padfa"]
    assert cn["lists"][0]["label"] == "DOJ 28 CFR 202.601 list"
    assert cn["lists"][0]["source_url"].startswith("https://www.ecfr.gov/")
    assert by_code[("country_incorporation", "KY")]["lists"] == []
    assert jpush["lists"] == [DOJ, "padfa"]
    assert any(e["value"] == "76.2% of voting power" for e in jpush["owner_chain"])


def test_pushwoosh_sources_disagree_is_prominent() -> None:
    out = OriginReport().build(scan_result(["pushwoosh"]), context())
    pushwoosh = _sdks(out.data)["pushwoosh"]
    assert pushwoosh["sources_disagree"] is True
    disputed = {c["code"] for c in pushwoosh["countries"] if c["disputed"]}
    assert disputed == {"US", "RU"}
    text = "\n".join(out.markdown)
    summary_end = text.index("### Pushwoosh")
    assert "**Sources disagree** for: Pushwoosh SDK" in text[:summary_end]
    assert "sdklens does not pick one" in text


def test_yandex_history_kept_apart_from_current_chain() -> None:
    yandex = _sdks(build_data(scan_result(["yandex_mobile_ads"]), context()))["yandex_mobile_ads"]
    current = [e["value"] for e in yandex["owner_chain"]]
    assert not any("Nebius" in v for v in current)
    history = [h for h in yandex["historical"] if "Nebius" in h["value"]]
    assert history and history[0]["valid_to"] == "2024-07-15"
    assert {c["code"] for c in yandex["countries"]} == {"RU"}


def test_owner_unknown_is_shown() -> None:
    reg = registry()
    unknown = dataclasses.replace(
        reg.sdk("google_mobile_ads"), id="mystery", name="Mystery SDK", facts=(), owner_unknown=True
    )
    out = OriginReport().build(scan_result([unknown]), context())
    assert _sdks(out.data)["mystery"]["status"] == "owner_unknown"
    assert out.data["summary"]["owner_unknown"] == 1
    assert "**Owner unknown**" in "\n".join(out.markdown)
    assert out.results[0].rule_id == "sdklens/origin/owner-unknown"
    assert out.results[0].level == NOTE


def test_only_the_chosen_lists_apply() -> None:
    data = build_data(scan_result(FOUR), context(lists=["padfa"]))
    assert [c["id"] for c in data["country_lists"]] == ["padfa"]
    assert [t["list"] for t in data["ownership_tests"]] == ["padfa"]
    assert data["doj_context"] is None  # the DOJ thresholds go with the DOJ list
    assert _sdks(data)["jpush"]["lists"] == ["padfa"]
    none = build_data(scan_result(FOUR), context(lists=[]))
    assert none["summary"]["listed"] == 0
    assert _sdks(none)["jpush"]["status"] == "not_listed"


def test_ownership_tests_state_both_percentages_from_the_data_file() -> None:
    data = build_data(scan_result(["google_mobile_ads"]), context())
    percents = {t["list"]: t["percent"] for t in data["ownership_tests"]}
    assert percents == {DOJ: 50, "padfa": 20}
    assert all(t["source_url"].startswith("https://") for t in data["ownership_tests"])


def test_doj_context_lists_reachable_categories_and_thresholds() -> None:
    result = scan_result(
        ["google_mobile_ads"],
        permissions=["android.permission.ACCESS_FINE_LOCATION"],
    )
    doj = build_data(result, context())["doj_context"]
    cats = {c["id"]: c for c in doj["categories"]}
    thresholds = {t["id"]: t["more_than"] for t in rule_data()["threshold"]}
    assert {k: c["more_than"] for k, c in cats.items()} == thresholds
    assert thresholds["precise_geolocation"] == 1000 and thresholds["health"] == 10000
    assert thresholds["covered_personal_identifiers"] == 100000
    assert cats["precise_geolocation"]["app_can_reach"] is True
    assert "more than 1,000 US devices" in cats["precise_geolocation"]["applies_if"]
    assert "preceding 12 months" in cats["precise_geolocation"]["applies_if"]
    assert cats["health"]["app_can_reach"] is False
    assert doj["source_url"].endswith("section-202.205")
    assert "never says whether a threshold is met" in doj["note"]
    assert {o["id"] for o in doj["other"]} == {"omic", "government_related"}


def test_wording_has_no_labels() -> None:
    """The report's own words. Registry text (values, scopes, notes) and links are quoted
    data with their sources, so they are taken out before the check."""
    out = OriginReport().build(scan_result(FOUR), context())
    text = "\n".join(out.markdown) + json.dumps(out.data, ensure_ascii=False)
    own = re.sub(r"https://\S+", "", text)
    for sdk_id in FOUR:
        for fact in registry().sdk(sdk_id).facts:
            for quoted in (fact.value, fact.scope, fact.note):
                if quoted:
                    own = own.replace(quoted, "")
    assert not FORBIDDEN.search(own), FORBIDDEN.findall(own)
    assert "not legal advice" in out.data["limits"]
    assert "is on the DOJ 28 CFR 202.601 list (28 CFR 202.601; https://" in text
    assert "retrieved 2026-12-01" in text


def test_min_confidence_hides_and_counts() -> None:
    full = scan_result(FOUR, confidence={"google_mobile_ads": Confidence.HIGH})
    shown, hidden = visible(full, Confidence.HIGH)
    assert [f.sdk_id for f in shown.findings] == ["google_mobile_ads"]
    assert set(hidden) == {"jpush", "pushwoosh", "yandex_mobile_ads"}
    data = build_data(shown, context(min_confidence=Confidence.HIGH, hidden=hidden))
    assert data["hidden_below_min_confidence"] == 3
    assert [s["sdk_id"] for s in data["sdks"]] == ["google_mobile_ads"]


def test_sarif_results_one_per_sdk() -> None:
    out = OriginReport().build(scan_result(FOUR), context())
    by_sdk = {r.properties["sdk_id"]: r for r in out.results}
    assert set(by_sdk) == set(FOUR)
    assert by_sdk["jpush"].rule_id == "sdklens/origin/listed-country"
    assert by_sdk["jpush"].level == WARNING
    assert by_sdk["pushwoosh"].rule_id == "sdklens/origin/sources-disagree"
    assert by_sdk["google_mobile_ads"].level == NOTE
    assert {r.rule_id for r in out.results} <= {rule.id for rule in out.rules}
