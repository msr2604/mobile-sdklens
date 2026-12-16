"""The origin report, on synthetic scan results and the real registry."""

from __future__ import annotations

import dataclasses
import json
import re
from datetime import date
from typing import Any

from report_helpers import context, registry, scan_result
from sdklens.core import NOTE, Confidence, visible
from sdklens.registry.schema import Fact, FactConfidence, FactField, SourceType
from sdklens.reports.common import md
from sdklens.reports.origin import STATUSES, OriginReport, build_data
from sdklens.reports.origin.report import rule_data, typed

DOJ = "doj_28cfr202_601"
FOUR = ("jpush", "chartboost", "yandex_mobile_ads", "google_mobile_ads")
# Labels and loaded words the report must never use about a company or a list.
FORBIDDEN = re.compile(r"adversar|chinese|russian|spyware|controlled|risky|hostile", re.I)


def _sdks(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["sdk_id"]: s for s in data["sdks"]}


def _fact(field: FactField, value: str, **kw: Any) -> Fact:
    base: dict[str, Any] = {
        "statement": "A statement.",
        "source_url": "https://example.com/source",
        "source_type": SourceType.VENDOR_SITE,
        "retrieved": date(2026, 12, 1),
        "confidence": FactConfidence.MEDIUM,
    }
    return Fact(field=field, value=value, **{**base, **kw})


def _with_facts(*facts: Fact, sdk_id: str = "google_mobile_ads") -> Any:
    return dataclasses.replace(registry().sdk(sdk_id), id="example", name="Example SDK",
                               facts=facts, owner_unknown=False, hosting=None)  # fmt: skip


def test_statuses_and_summary() -> None:
    data = build_data(scan_result(FOUR), context())
    sdks = _sdks(data)
    assert sdks["jpush"]["status"] == "listed"
    assert sdks["yandex_mobile_ads"]["status"] == "listed"
    # Pushwoosh: the RU facts are 2022 news (low confidence): shown, never counted.
    assert sdks["chartboost"]["status"] == "parent_unknown"
    assert sdks["chartboost"]["sources_disagree"] is True
    assert sdks["google_mobile_ads"]["status"] == "not_listed"
    assert data["summary"] == {
        "listed": 2,
        "review": 0,
        "not_listed": 1,
        "parent_unknown": 1,
        "owner_unknown": 0,
        "sources_disagree": 1,
        "possible": 0,
        "listed_possible": 0,
        "review_possible": 0,
        "us_lists": 0,
        "owner_outside_us": 3,
        "stakes": 2,
    }
    assert set(STATUSES) <= set(data["summary"])


def test_news_and_low_facts_never_set_the_status() -> None:
    chartboost = _sdks(build_data(scan_result(["chartboost"]), context()))["chartboost"]
    reported = {(r["field"], r["value"]) for r in chartboost["reported"]}
    assert ("parent", "LoopMe Ltd") in reported
    assert all(r["source"]["source_type"] == "news" for r in chartboost["reported"])
    assert chartboost["lists"] == []
    # and a news fact alone, naming a listed country, is never "listed"
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Ltd"),
        _fact(FactField.COUNTRY_INCORPORATION, "US", scope="Example Ltd"),
        _fact(
            FactField.COUNTRY_HQ,
            "CN",
            scope="Example Ltd",
            source_type=SourceType.NEWS,
            confidence=FactConfidence.LOW,
        ),  # fmt: skip
    )
    item = _sdks(build_data(scan_result([sdk]), context()))["example"]
    assert item["status"] == "parent_unknown"
    assert [r["value"] for r in item["reported"]] == ["CN"]


def test_unknown_parent_is_not_shown_as_clean() -> None:
    """C3: Sentry's parent is not disclosed; the status says so, not "not on a list"."""
    sentry = _sdks(build_data(scan_result(["sentry"]), context()))["sentry"]
    assert sentry["status"] == "parent_unknown"
    assert "parent company or its country not recorded" in sentry["status_text"]
    rules = {r["rule"]: r for r in sentry["rules"]}
    assert rules["owner_incorporation"]["status"] == "not_listed"
    assert rules["ultimate_parent_hq"]["status"] == "no_entity"


def test_rules_give_a_status_each() -> None:
    """The per-rule view: one entry per named rule, with its countries and status."""
    jpush = _sdks(build_data(scan_result(["jpush"]), context()))["jpush"]
    rules = {r["rule"]: r for r in jpush["rules"]}
    assert set(rules) == {
        "owner_incorporation",
        "owner_hq",
        "parent_incorporation",
        "parent_hq",
        "ultimate_parent_incorporation",
        "ultimate_parent_hq",
    }
    assert rules["ultimate_parent_incorporation"]["status"] == "not_listed"  # KY
    assert rules["ultimate_parent_hq"]["status"] == "listed"  # CN
    assert [c["code"] for c in rules["ultimate_parent_hq"]["countries"]] == ["CN"]
    assert jpush["rule_set"] == list(rules)


def test_data_controller_and_publisher_never_set_listed() -> None:
    """A listed country recorded for a company outside the owner chain gives "review": it is
    never "listed", and never hidden behind "not listed"."""
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Ltd"),
        _fact(FactField.COUNTRY_INCORPORATION, "US", scope="Example Ltd"),
        _fact(FactField.DATA_CONTROLLER, "Example China Co., Ltd."),
        _fact(FactField.COUNTRY_INCORPORATION, "CN", scope="Example China Co., Ltd."),
        _fact(FactField.PUBLISHER, "Example Footer Co."),
        _fact(FactField.ULTIMATE_PARENT, "Example Holdings Ltd"),
        _fact(FactField.COUNTRY_HQ, "GB", scope="Example Holdings Ltd"),
    )
    item = _sdks(build_data(scan_result([sdk]), context()))["example"]
    assert item["status"] == "review"
    assert [(r["reason"], r["country"], r["entity"]) for r in item["review"]] == [
        ("outside_owner_chain", "CN", "Example China Co., Ltd.")
    ]
    assert item["lists"] == [DOJ, "padfa"]
    assert all(r["status"] != "listed" for r in item["rules"])
    assert {e["field"] for e in item["other_entities"]} == {"data_controller", "publisher"}
    out = OriginReport().build(scan_result([sdk]), context())
    text = "\n".join(out.markdown)
    assert "- To review: Example China Co., Ltd.: CN (China)" in text
    assert 'a listed country here gives "review", never "on a chosen list"' in text
    assert "Named as data controller: Example China Co., Ltd." in text
    assert [r.rule_id for r in out.results] == ["sdklens/origin/country-list-review"]
    assert all(r.level == NOTE for r in out.results)


def test_a_disputed_country_gives_review_not_listed() -> None:
    """Two sources disagree about the parent's headquarters: neither side sets "listed"."""
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Pte. Ltd."),
        _fact(FactField.COUNTRY_INCORPORATION, "SG", scope="Example Pte. Ltd."),
        _fact(FactField.ULTIMATE_PARENT, "Example Holdings Inc."),
        _fact(FactField.COUNTRY_HQ, "CN", scope="Example Holdings Inc.", id="hq-registry",
              source_type=SourceType.LEI_REGISTRY, confidence=FactConfidence.HIGH),
        _fact(FactField.COUNTRY_HQ, "SG", scope="Example Holdings Inc.", id="hq-filing",
              source_type=SourceType.OFFICIAL_FILING, confidence=FactConfidence.HIGH,
              conflicts_with=("hq-registry",)),
    )  # fmt: skip
    out = OriginReport().build(scan_result([sdk]), context())
    item = _sdks(out.data)["example"]
    assert item["status"] == "review"
    assert [(r["reason"], r["country"]) for r in item["review"]] == [("sources_disagree", "CN")]
    rule = next(r for r in item["rules"] if r["rule"] == "ultimate_parent_hq")
    assert rule["status"] == "review"
    assert [(c["code"], c["disputed"]) for c in rule["countries"]] == [("CN", True), ("SG", True)]
    assert "ultimate parent HQ CN (disputed), SG (disputed)" in "\n".join(out.markdown)
    # The same country from a second, undisputed fact settles it.
    extra = _fact(FactField.COUNTRY_INCORPORATION, "CN", scope="Example Holdings Inc.")
    settled = dataclasses.replace(sdk, facts=(*sdk.facts, extra))
    out = OriginReport().build(scan_result([settled]), context())
    item = _sdks(out.data)["example"]
    assert item["status"] == "listed" and item["review"] == []
    assert "- Set by: ultimate parent's country of incorporation: CN." in "\n".join(out.markdown)


def test_a_listed_parent_without_a_confirmed_owner_gives_review() -> None:
    """Only a low-confidence source names the owner, but a filing gives the parent's country:
    the listed country is shown for review, not dropped as "owner not recorded"."""
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Network Co., Ltd.", confidence=FactConfidence.LOW),
        _fact(FactField.PARENT, "Example Group, Inc.", scope="Example Network Co., Ltd."),
        _fact(FactField.COUNTRY_HQ, "CN", scope="Example Group, Inc."),
    )
    item = _sdks(build_data(scan_result([sdk]), context()))["example"]
    assert item["status"] == "review"
    assert [(r["reason"], r["country"]) for r in item["review"]] == [("owner_not_confirmed", "CN")]
    assert item["lists"] == [DOJ, "padfa"]
    baidu = _sdks(build_data(scan_result(["baidu_push"]), context()))["baidu_push"]
    assert baidu["status"] in ("review", "listed") and baidu["lists"]


def test_lists_are_empty_unless_listed_or_review() -> None:
    reg = registry()
    for item in build_data(scan_result([s.id for s in reg.sdks]), context())["sdks"]:
        assert bool(item["lists"]) == (item["status"] in ("listed", "review")), item["sdk_id"]
        assert bool(item["review"]) == (item["status"] == "review"), item["sdk_id"]


def test_a_gleif_exception_is_not_a_company_in_the_chain() -> None:
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Inc."),
        _fact(FactField.COUNTRY_INCORPORATION, "US", scope="Example Inc."),
        _fact(FactField.ULTIMATE_PARENT, "None reported (GLEIF: NON_CONSOLIDATING)",
              scope="Example Inc.", source_type=SourceType.LEI_REGISTRY),
    )  # fmt: skip
    out = OriginReport().build(scan_result([sdk]), context())
    item = _sdks(out.data)["example"]
    assert item["status"] == "parent_unknown"
    rule = next(r for r in item["rules"] if r["rule"] == "ultimate_parent_hq")
    assert rule["status"] == "no_entity" and rule["entities"] == []
    assert "entities" not in item  # findings[].ownership.entities carries them
    assert [e["gleif_exception"] for e in item["owner_chain"]] == [None, "NON_CONSOLIDATING"]
    assert "GLEIF names none; its reporting exception" in "\n".join(out.markdown)


def test_history_dates_as_of_and_last_seen() -> None:
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Ltd", as_of=date(2025, 6, 30)),
        _fact(FactField.COUNTRY_INCORPORATION, "US", scope="Example Ltd"),
        _fact(FactField.OWNER, "Old Owner B.V.", valid_to=date(2021, 8, 15), valid_to_approx=True),
        _fact(
            FactField.OWNER,
            "Older Owner Inc.",
            valid_from=date(2015, 1, 1),
            valid_to=date(2019, 1, 1),
        ),  # fmt: skip
    )
    out = OriginReport().build(scan_result([sdk]), context())
    item = _sdks(out.data)["example"]
    assert [h["value"] for h in item["historical"]] == ["Old Owner B.V.", "Older Owner Inc."]
    assert all(e["value"] == "Example Ltd" for e in item["owner_chain"])
    text = "\n".join(out.markdown)
    assert "reported as of 2025-06-30" in text
    assert "Old Owner B.V., last seen 2021-08-15" in text
    assert "Older Owner Inc., from 2015-01-01 to 2019-01-01" in text
    assert "until 2019-01-01 to" not in text


def test_jpush_vie_banner_names_the_owner_entity() -> None:
    out = OriginReport().build(scan_result(["jpush"]), context())
    jpush = _sdks(out.data)["jpush"]
    assert jpush["vie"] == [{"parent": "Aurora Mobile Limited", "scope": "Shenzhen Hexun Huagu"}]
    parents = [e for e in jpush["owner_chain"] if e["role"] == "parent"]
    assert parents and all(p["control_type"] == "contractual_vie" for p in parents)
    assert len(parents[0]["sources"]) == 2  # two filings, one entry
    assert [e["role"] for e in jpush["owner_chain"]][0] == "owner"
    by_code = {(c["field"], c["value"]): c for c in jpush["countries"]}
    assert by_code[("country_incorporation", "CN")]["lists"] == [DOJ, "padfa"]
    assert by_code[("country_incorporation", "KY")]["lists"] == []
    assert jpush["lists"] == [DOJ, "padfa"]
    assert any(e["value"] == "76.2% of voting power" for e in jpush["owner_chain"])
    text = "\n".join(out.markdown)
    assert text.count("Control by contracts (VIE) for Shenzhen Hexun Huagu") == 1


def test_no_vie_banner_when_the_contracts_cover_another_entity() -> None:
    """H-03: Kuaishou's VIE covers 北京一笑, not the ad company that owns the SDK."""
    kuaishou = _sdks(build_data(scan_result(["kuaishou_ads"]), context()))["kuaishou_ads"]
    assert kuaishou["vie"] == []


def test_sources_disagree_only_from_conflicts_with() -> None:
    """M-02: two offices in two places is not a disagreement."""
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example Ltd"),
        _fact(FactField.COUNTRY_HQ, "CN", scope="Example Ltd"),
        _fact(FactField.COUNTRY_HQ, "HK", scope="Example Ltd"),
    )
    item = _sdks(build_data(scan_result([sdk]), context()))["example"]
    assert item["sources_disagree"] is False
    linked = _with_facts(
        _fact(FactField.OWNER, "Example Ltd"),
        _fact(FactField.COUNTRY_HQ, "US", scope="Example Ltd", id="a", conflicts_with=("b",)),
        _fact(FactField.COUNTRY_HQ, "GB", scope="Example Ltd", id="b"),
    )
    assert _sdks(build_data(scan_result([linked]), context()))["example"]["sources_disagree"]


def test_hosting_caveat_for_self_hostable_sdks() -> None:
    out = OriginReport().build(scan_result(["sentry"]), context())
    sentry = _sdks(out.data)["sentry"]
    assert "self_hostable" in sentry["hosting"]["modes"]
    caveat = (
        "This SDK can send data to a server the app maker runs; the owner's country may not "
        "say where data goes."
    )
    assert sentry["hosting"]["caveat"] == caveat
    assert caveat in "\n".join(out.markdown)
    gma = _sdks(build_data(scan_result(["google_mobile_ads"]), context()))["google_mobile_ads"]
    assert gma["hosting"] is None or gma["hosting"]["caveat"] is None


def test_owner_unknown_is_shown() -> None:
    reg = registry()
    unknown = dataclasses.replace(
        reg.sdk("google_mobile_ads"), id="mystery", name="Mystery SDK", facts=(), owner_unknown=True
    )
    out = OriginReport().build(scan_result([unknown]), context())
    assert _sdks(out.data)["mystery"]["status"] == "owner_unknown"
    assert out.data["summary"]["owner_unknown"] == 1
    assert "Owner: not recorded in the registry yet." in "\n".join(out.markdown)
    assert out.results[0].rule_id == "sdklens/origin/owner-not-recorded"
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


def test_hong_kong_is_not_called_off_the_padfa_list() -> None:
    """L-02: PADFA names the PRC and does not name Hong Kong separately."""
    sdk = _with_facts(
        _fact(FactField.OWNER, "Example HK Limited"),
        _fact(FactField.COUNTRY_INCORPORATION, "HK", scope="Example HK Limited"),
    )
    out = OriginReport().build(scan_result([sdk]), context())
    text = "\n".join(out.markdown)
    assert "on the DOJ 28 CFR 202.601 list" in text
    assert "does not name Hong Kong or Macau separately" in text
    assert _sdks(out.data)["example"]["status"] == "listed"  # the DOJ list names Hong Kong
    # With PADFA alone the list's text does not settle Hong Kong: "review", not "not listed".
    item = _sdks(build_data(scan_result([sdk]), context(lists=("padfa",))))["example"]
    assert item["status"] == "review" and item["lists"] == ["padfa"]
    assert [(r["reason"], r["country"]) for r in item["review"]] == [("unnamed_region", "HK")]
    assert "does not name Hong Kong or Macau separately" in item["review"][0]["text"]


def test_ownership_tests_state_both_percentages_and_the_carve_outs() -> None:
    data = build_data(scan_result(["jpush"]), context())
    tests = {t["list"]: t for t in data["ownership_tests"]}
    assert {k: t["percent"] for k, t in tests.items()} == {DOJ: 50, "padfa": 20}
    assert (
        "202.256" in tests[DOJ]["text"]
        and "U.S. person, not a covered person" in (tests[DOJ]["text"])
    )
    assert "data brokers" in tests["padfa"]["text"]
    assert "9901(c)(3)(B)" in tests["padfa"]["text"]
    assert "Consult counsel" in data["determination_note"]
    padfa = next(c for c in data["country_lists"] if c["id"] == "padfa")
    assert padfa["citation"].startswith("15 U.S.C. 9901(c)(4)")
    assert "does not by itself regulate using an SDK" in padfa["note"]


def test_doj_section_only_when_an_sdk_is_on_the_doj_list() -> None:
    plain = build_data(scan_result(["google_mobile_ads"]), context())
    assert plain["doj_context"] is None
    assert plain["doj_not_shown"] and "not shown" in plain["doj_not_shown"]
    text = "\n".join(OriginReport().build(scan_result(["google_mobile_ads"]), context()).markdown)
    assert '"Bulk" means more than' not in text
    assert plain["ownership_tests"]  # in the JSON; in Markdown only when an SDK is listed
    assert "covered person includes" not in text


def test_doj_context_thresholds_are_the_rule_definition_of_bulk() -> None:
    result = scan_result(["jpush"], permissions=["android.permission.ACCESS_FINE_LOCATION"])
    out = OriginReport().build(result, context())
    doj = out.data["doj_context"]
    assert doj["sdks"] == ["jpush"]
    cats = {c["id"]: c for c in doj["categories"]}
    thresholds = {t["id"]: t["more_than"] for t in rule_data()["threshold"]}
    assert {k: c["more_than"] for k, c in cats.items()} == thresholds
    assert thresholds["precise_geolocation"] == 1000 and thresholds["health"] == 10000
    assert thresholds["covered_personal_identifiers"] == 100000
    assert cats["precise_geolocation"]["counted"] == "U.S. devices"
    assert cats["precise_geolocation"]["app_can_reach"] is True
    assert cats["health"]["app_can_reach"] is False
    assert "aggregated across covered data transactions" in doj["counting"]
    assert "the same foreign person or covered person" in doj["counting"]
    assert "cannot see transactions, counterparties or volumes" in doj["cannot_know"]
    assert "Consult counsel" in doj["cannot_know"]
    assert "IP address" in cats["covered_personal_identifiers"]["note"]
    assert {o["id"] for o in doj["other"]} == {"combined", "government_related", "omic",
                                                "transactions"}  # fmt: skip
    text = "\n".join(out.markdown)
    assert '"Bulk" means more than' in text
    assert "applies if" not in text.lower()
    assert "not seen" not in text


def test_no_shipped_recheck_notes_or_verdicts() -> None:
    """H-05: notes like "not re-read, re-check" stay out of every output."""
    out = OriginReport().build(scan_result(FOUR), context())
    text = "\n".join(out.markdown) + json.dumps(out.data, ensure_ascii=False)
    own = re.sub(r"https://\S+", "", text)
    for sdk_id in FOUR:
        for fact in registry().sdk(sdk_id).facts:
            for quoted in (fact.value, fact.scope, fact.note, fact.statement):
                if quoted:
                    own = own.replace(quoted, "")
    assert "re-check it" not in own and "not re-read" not in own
    assert not re.search(r"\b(unsafe|violation|safe)\b", own, re.I)


def test_wording_has_no_labels() -> None:
    """The report's own words. Registry text (values, scopes, notes) and links are quoted
    data with their sources, so they are taken out before the check."""
    out = OriginReport().build(scan_result(FOUR), context())
    text = "\n".join(out.markdown) + json.dumps(out.data, ensure_ascii=False)
    own = re.sub(r"https://\S+", "", text)
    quoted = {
        form
        for sdk_id in FOUR
        for fact in registry().sdk(sdk_id).facts
        for text_ in (fact.value, fact.scope, fact.note, fact.statement)
        if text_
        # as printed in Markdown and in JSON
        for form in (text_, md(text_), json.dumps(text_, ensure_ascii=False)[1:-1])
    }
    for form in sorted(quoted, key=len, reverse=True):  # a value can be inside a statement
        own = own.replace(form, "")
    own = own.replace("controlled by a foreign adversary", "")  # PADFA's defined term, quoted
    own = own.replace("foreign adversary countries", "").replace("foreign-adversary-control", "")
    own = own.replace("Chinese Military-Industrial Complex Companies List", "")  # OFAC's list name
    for party in registry().party_lists:  # a list's own official name, as published
        own = own.replace(party.name, "").replace("'Chinese military companies' operating", "")
    assert not FORBIDDEN.search(own), FORBIDDEN.findall(own)
    assert "Not legal advice" in out.data["limits"]
    assert "**on the DOJ 28 CFR 202.601 list and PADFA list**" in text
    assert "read 2026-12-01" in text


def test_min_confidence_hides_and_counts() -> None:
    full = scan_result(FOUR, confidence={"google_mobile_ads": Confidence.HIGH})
    shown, hidden = visible(full, Confidence.HIGH)
    assert [f.sdk_id for f in shown.findings] == ["google_mobile_ads"]
    assert set(hidden) == {"jpush", "chartboost", "yandex_mobile_ads"}
    data = build_data(shown, context(min_confidence=Confidence.HIGH, hidden=hidden))
    assert data["hidden_below_min_confidence"] == 3
    assert [s["sdk_id"] for s in data["sdks"]] == ["google_mobile_ads"]


def test_weak_only_match_is_possible() -> None:
    """PE-22: a LOW (weak-only) finding is "possible", never "found"."""
    data = build_data(scan_result(["jpush"], confidence={"jpush": Confidence.LOW}), context())
    assert _sdks(data)["jpush"]["detection"] == "possible"
    assert data["summary"]["possible"] == 1


def test_sarif_only_for_what_needs_review() -> None:
    out = OriginReport().build(scan_result(FOUR), context())
    by_sdk: dict[str, list[str]] = {}
    for r in out.results:
        by_sdk.setdefault(str(r.properties["sdk_id"]), []).append(r.rule_id)
    assert by_sdk == {
        "jpush": ["sdklens/origin/country-list-match"],
        "chartboost": ["sdklens/origin/sources-disagree"],
        "yandex_mobile_ads": ["sdklens/origin/country-list-match"],
    }
    assert all(r.level == NOTE for r in out.results)
    assert {r.rule_id for r in out.results} <= {rule.id for rule in out.rules}
    assert all("not legal advice" in r.message for r in out.results)


def test_every_country_fact_prints_its_own_source() -> None:
    """F-01: a country fact that sets the status is shown with its own source, not the owner
    fact's; where sources disagree, the vendor's own statement is shown too."""
    out = OriginReport().build(
        scan_result(["pangle", "bigo_ads", "flurry", "tencent_gdt"]), context()
    )
    text = "\n".join(out.markdown)
    for sdk in out.data["sdks"]:
        for c in sdk["countries"]:
            assert c["source"]["url"] in text, (sdk["sdk_id"], c["id"])
    for fact_id in ("bytedance_hq_gleif", "bytedance_hq_court"):  # both sides of a disagreement
        fact = next(f for f in registry().sdk("pangle").facts if f.id == fact_id)
        assert fact.source_url in text and md(fact.statement) in text


def test_old_sources_are_marked_and_reports_point_to_corrections() -> None:
    old = dataclasses.replace(context(), today=date(2099, 1, 1))
    text = "\n".join(OriginReport().build(scan_result(["flurry"]), old).markdown)
    assert "last checked more than 12 months before this scan" in text
    out = OriginReport().build(scan_result(["flurry"]), context())
    assert "last checked more than 12 months" not in "\n".join(out.markdown)
    assert out.data["corrections_url"].endswith("CORRECTIONS.md")  # the scan footer links it


def test_recorded_stakes_and_questions_follow_the_findings() -> None:
    # Mintegral: Seamless (BVI) holds 20.17% of Mobvista Inc., and Guangzhou Mobvista (CN)
    # owns all of Seamless. The stake reaches PADFA's 20 percent test, held through a majority-
    # owned company by a company in a PADFA country: a "review" reason, never "listed".
    data = build_data(
        scan_result(("mintegral", "appsflyer", "alipay_sdk", "agora", "gameanalytics")), context()
    )
    sdks = _sdks(data)
    (stake,) = sdks["mintegral"]["stakes"]
    assert (stake["holder"], stake["equity_percent"], stake["held"]) == (
        "Seamless Technology Limited",
        20.17,
        "Mobvista Inc.",
    )
    assert stake["countries"] == ["VG"] and stake["at_or_above"] == ["padfa"]
    assert [(t["equity_percent"], t["countries"]) for t in stake["through"]] == [(100, ["CN"])]
    assert [(h["list"], h["country"]) for h in stake["listed_holder"]] == [("padfa", "CN")]
    assert sdks["mintegral"]["status"] == "review"
    reasons = {(r["reason"], r["country"]) for r in sdks["mintegral"]["review"]}
    assert ("stake", "CN") in reasons
    guangzhou = [r for r in sdks["mintegral"]["review"] if "Guangzhou" in (r["entity"] or "")]
    assert [r["reason"] for r in guangzhou] == ["stake"]  # explained once, by the stake
    # GameAnalytics has the same top company, so the same stake and the same answer
    assert sdks["gameanalytics"]["status"] == "review"
    assert sdks["gameanalytics"]["stakes"][0]["listed_holder"] == stake["listed_holder"]
    # Agora: a person with 27% of the shares and 86.2% of the votes. The share reaches PADFA's
    # figure, but no country is recorded for a person; the votes are a question of control.
    (agora,) = sdks["agora"]["stakes"]
    assert agora["at_or_above"] == ["padfa"] and agora["listed_holder"] == []
    assert agora["majority_votes"] is True and agora["holder_type"] == "person"
    assert sdks["appsflyer"]["stakes"] == [] and sdks["appsflyer"]["owner_outside_us"] is True
    asked = {q["when"]: q["sdks"] for q in data["questions"]}
    assert "mintegral" in asked["stake"] and "mintegral" in asked["listed"]
    # an ad or attribution SDK whose owner is outside the US: the 202.302 question
    assert {"mintegral", "appsflyer"} <= set(asked["foreign_owner"])
    assert asked["payments"] == ["alipay_sdk"] and asked["vendor"] == ["agora"]
    text = "\n".join(OriginReport().build(scan_result(("mintegral", "agora")), context()).markdown)
    assert (
        "Recorded stake: Seamless Technology Limited (recorded in VG) holds 20.17% of the " in text
    )
    assert "owns 100% of that holder" in text and "a country on that list" in text
    assert "where this person lives is not recorded" in text and "15 U.S.C. 9901(c)(2)(C)" in text
    assert "### Questions to ask" in text and "they are not findings" in text
    assert "does not add stakes up" in text


def test_no_listed_country_still_says_the_doj_rule_can_apply() -> None:
    data = build_data(scan_result(("appsflyer", "google_mobile_ads")), context())
    assert data["doj_context"] is None
    assert "not a finding that the DOJ rule does not apply" in data["doj_not_shown"]
    assert "202.302" in data["doj_not_shown"]
    assert [q["when"] for q in data["questions"]] == ["foreign_owner"]
    # with only the PADFA list chosen, no DOJ question is asked
    padfa_only = build_data(scan_result(("appsflyer",)), context(lists=("padfa",)))
    assert padfa_only["questions"] == []


def test_padfa_text_gives_the_data_broker_definition() -> None:
    (padfa,) = [t for t in rule_data()["ownership_test"] if t["list"] == "padfa"]
    assert "did not collect directly from those individuals" in padfa["text"]
    assert "9901(c)(3)(A)" in padfa["text"]


def test_typed_result_carries_the_structured_stake() -> None:
    found = typed(build_data(scan_result(("mintegral",)), context()))
    (sdk,) = [s for s in found.sdks if s.sdk_id == "mintegral"]
    (stake,) = sdk.stakes
    assert (stake.holder, stake.held, stake.equity_percent) == (
        "Seamless Technology Limited",
        "Mobvista Inc.",
        20.17,
    )
    assert stake.at_or_above == ("padfa",) and stake.listed_countries == ("CN",)
