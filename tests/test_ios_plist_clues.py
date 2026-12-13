"""Configuration clues: Info.plist setup keys, URL schemes, LSApplicationQueriesSchemes and
SKAdNetwork IDs, and privacy-manifest tracking domains.

They show the app is set up for an SDK, not that its code is in it: on their own a finding is
low (possible, set up only), they never raise a finding that code supports, SKAdNetwork IDs
are listed apart as ad networks and never become findings, and every output says "set up
for". The apps here are synthetic; App Store builds are imitated by encrypted binaries."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ios_helpers import info, kids_game, macho, plist, privacy, write_app, write_ipa
from sdklens.cli import main
from sdklens.core import (
    NOTE,
    AppSignals,
    Confidence,
    InputKind,
    ReportContext,
    ScanResult,
    SignalKind,
    match,
)
from sdklens.core.index import build_index
from sdklens.platforms.ios import IosExtractor
from sdklens.platforms.ios.extract import tracking_domains
from sdklens.registry import load, validate
from sdklens.registry.schema import (
    Platform,
    Registry,
    Sdk,
    Setting,
    Signals,
    scheme_problem,
    scheme_regex,
)
from sdklens.reports.common.wording import ad_network_text, set_up_text
from sdklens.reports.kids import KidsReport
from sdklens.reports.scan.render import render_markdown, to_dict

K = SignalKind

CLUES: dict[str, Any] = {
    "FacebookAppID": "1234567890",
    "FacebookClientToken": "0123456789abcdef",
    "GADApplicationIdentifier": "ca-app-pub-0000000000000000~0000000000",
    "CFBundleURLTypes": [
        {"CFBundleURLSchemes": ["fb1234567890", "examplegame"]},
        {"CFBundleURLName": "no schemes here"},
    ],
    "LSApplicationQueriesSchemes": ["fbapi", "FB-Messenger-Share-API", "snapchat", "weixin"],
    "SKAdNetworkItems": [
        {"SKAdNetworkIdentifier": "cstr6suwn9.skadnetwork"},
        {"SKAdNetworkIdentifier": "4DZT52R2T5.skadnetwork"},  # case does not matter
        {"SKAdNetworkIdentifier": "v9wttpbfk9.skadnetwork"},
        {"SKAdNetworkIdentifier": "notanetwork.skadnetwork"},
        {"NotAnIdentifier": "x"},
        "not a dictionary",
    ],
}


def _app(binary: bool = True, encrypted: bool = True, **extra: Any) -> dict[str, bytes]:
    """An App Store-like app: an encrypted executable (no readable class names), no
    frameworks, and an Info.plist set up for Facebook, AdMob and some ad networks."""
    return {
        "Info.plist": plist(info(**CLUES, **extra), binary=binary),
        "Example": macho(classnames=["AppDelegate", "FBSDKSettings"], encrypted=encrypted),
    }


def _extract(path: Path) -> AppSignals:
    kind = InputKind.IOS_APP if path.is_dir() else InputKind.IPA
    return IosExtractor().extract([path], kind)


def _scan(path: Path, registry: Registry | None = None) -> ScanResult:
    return match(_extract(path), registry or load())


@pytest.fixture
def store_ipa(tmp_path: Path) -> Path:
    return write_ipa(tmp_path / "Store.ipa", _app())


# --- extraction ---------------------------------------------------------------------------------


@pytest.mark.parametrize("binary", [True, False], ids=["binary plist", "XML plist"])
def test_extractor_reads_the_clues(tmp_path: Path, binary: bool) -> None:
    app = _extract(write_ipa(tmp_path / "A.ipa", _app(binary=binary)))
    by_kind: dict[SignalKind, list[str]] = {}
    for s in app.signals:
        by_kind.setdefault(s.kind, []).append(s.value)
    assert {"FacebookAppID", "GADApplicationIdentifier", "CFBundleURLTypes"} <= set(
        by_kind[K.PLIST_KEY]
    )
    assert by_kind[K.URL_SCHEME] == ["fb1234567890", "examplegame"]
    assert by_kind[K.QUERY_SCHEME] == ["fbapi", "FB-Messenger-Share-API", "snapchat", "weixin"]
    assert by_kind[K.SKADNETWORK_ID] == [
        "cstr6suwn9.skadnetwork",
        "4DZT52R2T5.skadnetwork",
        "v9wttpbfk9.skadnetwork",
        "notanetwork.skadnetwork",
    ]
    stats = dict(app.stats)
    assert stats["skadnetwork_ids"] == 4 and stats["url_schemes"] == 2
    assert stats["query_schemes"] == 4 and stats["encrypted_binaries"] == 1
    # setup-key values (app ids, client tokens) are never kept as evidence
    assert all(s.detail is None for s in app.signals if s.kind is K.PLIST_KEY)
    assert not any("0123456789abcdef" in (s.detail or "") for s in app.signals)


def test_folder_and_ipa_read_the_same_clues(tmp_path: Path, store_ipa: Path) -> None:
    folder = write_app(tmp_path / "Store.app", _app())
    kinds = (K.PLIST_KEY, K.URL_SCHEME, K.QUERY_SCHEME, K.SKADNETWORK_ID)
    assert [s for s in _extract(folder).signals if s.kind in kinds] == [
        s for s in _extract(store_ipa).signals if s.kind in kinds
    ]


def test_malformed_clue_values_are_skipped(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(
            info(
                CFBundleURLTypes="not a list",
                LSApplicationQueriesSchemes=[1, "", "  ", "x" * 500, "fbapi"],
                SKAdNetworkItems={"SKAdNetworkIdentifier": "cstr6suwn9.skadnetwork"},
            )
        ),
        "Example": macho(),
    }
    app = _extract(write_app(tmp_path / "Bad.app", files))
    assert [s.value for s in app.signals if s.kind is K.QUERY_SCHEME] == ["fbapi"]
    assert not [s for s in app.signals if s.kind in (K.URL_SCHEME, K.SKADNETWORK_ID)]


# --- matching and confidence -------------------------------------------------------------------


def test_encrypted_app_known_only_by_clues_is_set_up_only(store_ipa: Path) -> None:
    result = _scan(store_ipa)
    found = {f.sdk_id: f for f in result.findings}
    # snapchat and weixin are app queries any app may make: the registry leaves them out
    assert set(found) == {"facebook_sdk", "google_mobile_ads"}
    for finding in found.values():
        assert finding.confidence is Confidence.LOW
        assert finding.set_up_only and finding.sources == ()
        assert K.SKADNETWORK_ID not in {s.kind for s in finding.evidence}
    fb_kinds = {s.kind for s in found["facebook_sdk"].evidence}
    assert fb_kinds == {K.PLIST_KEY, K.URL_SCHEME, K.QUERY_SCHEME}
    assert {s.value for s in found["facebook_sdk"].evidence if s.kind is K.QUERY_SCHEME} == {
        "fbapi",
        "FB-Messenger-Share-API",
    }


def test_skadnetwork_ids_are_ad_networks_not_findings(store_ipa: Path) -> None:
    result = _scan(store_ipa)
    networks = {a.sdk_id: a for a in result.ad_networks}
    assert set(networks) == {"facebook_sdk", "google_mobile_ads", "unity_ads"}
    assert "unity_ads" not in {f.sdk_id for f in result.findings}
    # an SDK known only by Info.plist clues is not "found" for this list either
    assert not any(a.found for a in networks.values())
    assert [s.value for s in networks["unity_ads"].evidence] == ["4DZT52R2T5.skadnetwork"]


def test_skadnetwork_only_app_has_no_findings(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(info(SKAdNetworkItems=CLUES["SKAdNetworkItems"])),
        "Example": macho(encrypted=True),
    }
    result = _scan(write_ipa(tmp_path / "Ads.ipa", files))
    assert result.findings == ()
    assert len(result.ad_networks) == 3


def test_clues_never_raise_a_finding_supported_by_code(tmp_path: Path) -> None:
    plain = kids_game()
    plain["Info.plist"] = plist(
        info(CFBundleIdentifier="com.example.kidsgame", CFBundleExecutable="KidsGame")
    )
    clued = kids_game()
    clued["Info.plist"] = plist(
        info(CFBundleIdentifier="com.example.kidsgame", CFBundleExecutable="KidsGame", **CLUES)
    )
    before = {
        f.sdk_id: f for f in _scan(write_ipa(tmp_path / "a.ipa", plain, "KidsGame.app")).findings
    }
    after = _scan(write_ipa(tmp_path / "b.ipa", clued, "KidsGame.app"))
    for finding in after.findings:
        assert finding.confidence is before[finding.sdk_id].confidence
        assert finding.sources == before[finding.sdk_id].sources
        assert not finding.set_up_only
    # code evidence for both networks: the ad-network list says so
    assert {a.sdk_id: a.found for a in after.ad_networks} == {
        "facebook_sdk": True,
        "google_mobile_ads": True,
        "unity_ads": False,
    }


def test_url_scheme_patterns_match_case_folded() -> None:
    sdk = Sdk(
        id="vendor",
        name="Vendor",
        category="auth",
        platforms=(Platform.IOS,),
        signals=Signals(ios_url_schemes=("vd{digits}",), ios_query_schemes=("vendorauth",)),
        settings=(),
        facts=(),
        owner_unknown=True,
    )
    index = build_index(Registry(sdks=(sdk,), countries=(), country_lists=()), "ios")
    assert index.scheme_owner("VD123", query=False) == "vendor"
    assert index.scheme_owner("vd", query=False) is None
    assert index.scheme_owner("vd12a", query=False) is None
    assert index.scheme_owner("vd123", query=True) is None  # a URL scheme, not a query
    assert index.scheme_owner("VendorAuth", query=True) == "vendor"


# --- scheme patterns and the validator ------------------------------------------------------------


@pytest.mark.parametrize(
    "pattern",
    ["fb(\\d+)+", "(a+)+$", "fb.*", "fb[0-9]+", "f{digits}", "fb{digits}x", "FB{digits}",
     "fb{digits}{hex}", "{any}", "1fb", ""],
)  # fmt: skip
def test_unsafe_or_malformed_scheme_patterns_are_rejected(pattern: str) -> None:
    assert scheme_problem(pattern) is not None
    with pytest.raises(ValueError):
        scheme_regex(pattern)


@pytest.mark.parametrize(
    ("pattern", "yes", "no"),
    [
        ("fb{digits}", "fb123", "fbapi"),
        ("qq{hex}", "qq0003640e", "qq00zz"),
        ("line3rdp.{any}", "line3rdp.com.example.app", "line3rdp."),
        ("fbapi", "fbapi", "fbapi2"),
    ],
)
def test_scheme_patterns_are_anchored(pattern: str, yes: str, no: str) -> None:
    regex = scheme_regex(pattern)
    assert regex.match(yes) and not regex.match(no)
    assert not regex.match("x" + yes)


SDK_FILE = """\
id = "{id}"
name = "{id}"
category = "ads"
platforms = ["ios"]
owner_unknown = true

[signals]
{signals}
"""


def _registry(tmp_path: Path, **sdks: str) -> Path:
    (tmp_path / "sdks").mkdir()
    (tmp_path / "countries.toml").write_text('[[country]]\ncode = "US"\nname = "US"\n')
    for sdk_id, signals in sdks.items():
        (tmp_path / "sdks" / f"{sdk_id}.toml").write_text(
            SDK_FILE.format(id=sdk_id, signals=signals)
        )
    return tmp_path


def _errors(root: Path) -> list[str]:
    return [i.message for i in validate(root, date(2026, 12, 2)).errors]


# --- privacy-manifest tracking domains ----------------------------------------------------------


def test_tracking_domains_are_normalised() -> None:
    raw = [
        "https://Consent.Adjust.com/",
        "att-attr.appsflyersdk.com.",
        "a.example.com\nb.example.com",
        "host.example.com:443/path",
        "",
        "not a domain",
        "localhost",
        "consent.adjust.com",
    ]
    assert tracking_domains(raw) == [
        "consent.adjust.com",
        "att-attr.appsflyersdk.com",
        "a.example.com",
        "b.example.com",
        "host.example.com",
    ]


def test_tracking_domain_owner_is_the_longest_listed_parent() -> None:
    sdks = (
        _ios_clue_sdk("vendor", ios_tracking_domains=("vendor.com",)),
        _ios_clue_sdk("other", ios_tracking_domains=("eu.vendor.com",)),
    )
    index = build_index(Registry(sdks=sdks, countries=(), country_lists=()), Platform.IOS)
    assert index.tracking_domain_owner("a.b.vendor.com") == "vendor"
    assert index.tracking_domain_owner("vendor.com") == "vendor"
    assert index.tracking_domain_owner("x.eu.vendor.com") == "other"
    assert index.tracking_domain_owner("vendor.com.evil.net") is None
    assert index.tracking_domain_owner("notvendor.com") is None


def test_tracking_domain_in_an_unknown_bundle_is_set_up_only(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(info()),
        "Example": macho(classnames=["AppDelegate"], encrypted=True),
        "Vendored_Thing.bundle/PrivacyInfo.xcprivacy": privacy(
            tracking=True, domains=["https://consent.adjust.com", "unknown.example.org"]
        ),
    }
    result = _scan(write_ipa(tmp_path / "x.ipa", files))
    (finding,) = result.findings
    assert finding.sdk_id == "adjust"
    assert finding.confidence is Confidence.LOW
    assert finding.set_up_only
    assert [(s.kind, s.value) for s in finding.evidence] == [
        (K.TRACKING_DOMAIN, "consent.adjust.com")
    ]


def test_tracking_domain_never_raises_a_code_finding(tmp_path: Path) -> None:
    def scan_with(domains: list[str]) -> ScanResult:
        files = kids_game()
        files["Extra.bundle/PrivacyInfo.xcprivacy"] = privacy(domains=domains)
        return _scan(write_ipa(tmp_path / f"{len(domains)}.ipa", files, "KidsGame.app"))

    before = {f.sdk_id: f for f in scan_with([]).findings}
    after = scan_with(["ep1.facebook.com"])
    assert "facebook_sdk" in before
    for finding in after.findings:
        assert finding.confidence is before[finding.sdk_id].confidence
        assert finding.sources == before[finding.sdk_id].sources


def test_validator_checks_clue_formats(tmp_path: Path) -> None:
    root = _registry(
        tmp_path,
        one=(
            'skadnetwork_ids = ["CSTR6SUWN9.skadnetwork", "bad"]\n'
            'ios_plist_keys = ["Good_Key", "has space"]\n'
            'ios_url_schemes = ["fb(\\\\d+)+"]\n'
            'ios_query_schemes = ["ok{digits}", "x{digits}"]\n'
            'ios_tracking_domains = ["vendor.com", "https://x.com", "*.y.com", "Upper.com", "z"]\n'
        ),
    )
    errors = _errors(root)
    assert sum("ios_tracking_domains entry" in e for e in errors) == 4
    assert sum("skadnetwork_ids entry" in e for e in errors) == 2
    assert any("ios_plist_keys entry 'has space'" in e for e in errors)
    assert any("ios_url_schemes entry" in e and "regular expressions" in e for e in errors)
    assert any("'x{digits}' needs at least 2 literal" in e for e in errors)
    assert not any("'ok{digits}'" in e for e in errors)


def test_one_skadnetwork_id_for_two_sdks_is_an_error_unless_allowed(tmp_path: Path) -> None:
    root = _registry(
        tmp_path,
        net_a='skadnetwork_ids = ["abcdef1234.skadnetwork"]',
        net_b='skadnetwork_ids = ["abcdef1234.skadnetwork"]',
    )
    assert any("is claimed by 2 SDKs" in e for e in _errors(root))
    (root / "registry.toml").write_text(
        'version = "2026.12.1"\nbuilt = 2026-11-30\n'
        '[[shared_signal_ok]]\nfield = "skadnetwork_ids"\nvalue = "abcdef1234.skadnetwork"\n'
        'sdks = ["net_a", "net_b"]\nreason = "One network, acquired; both brands use its ID."\n'
    )
    assert not any("claimed by" in e for e in _errors(root))


def test_overlapping_scheme_patterns_are_an_error(tmp_path: Path) -> None:
    root = _registry(
        tmp_path,
        net_a='ios_url_schemes = ["fb{digits}"]',
        net_b='ios_url_schemes = ["fb123"]',
        net_c='ios_url_schemes = ["fbx{digits}"]',  # fbx1 is not fb<digits>: no overlap
    )
    errors = _errors(root)
    assert any("ios_url_schemes value 'fb{digits}'" in e and "net_a, net_b" in e for e in errors)
    assert not any("net_c" in e for e in errors)


def test_repo_registry_clues_are_valid_and_unique() -> None:
    registry = load()
    ids = [i for s in registry.sdks for i in s.signals.skadnetwork_ids]
    assert len(ids) == len(set(ids)) >= 15
    with_clues = [
        s.id
        for s in registry.sdks
        if s.signals.ios_plist_keys or s.signals.ios_url_schemes or s.signals.ios_query_schemes
    ]
    assert len(with_clues) >= 14
    assert all(Platform.IOS in s.platforms for s in registry.sdks if s.id in with_clues)


# --- wording in every output --------------------------------------------------------------------


def test_json_marks_set_up_only_and_lists_ad_networks(store_ipa: Path) -> None:
    doc = to_dict(_scan(store_ipa), "test")
    assert doc["schema_version"] == 6
    fb = next(f for f in doc["findings"] if f["sdk_id"] == "facebook_sdk")
    assert fb["set_up_only"] is True and fb["detection"] == "possible"
    assert fb["confidence"] == "low" and fb["independent_sources"] == []
    assert {e["kind"] for e in fb["evidence"]} == {"plist_key", "url_scheme", "query_scheme"}
    unity = next(a for a in doc["ad_networks"] if a["sdk_id"] == "unity_ads")
    assert unity["sdk_found"] is False
    assert unity["evidence"][0]["kind"] == "skadnetwork_id"
    assert "often added for ad mediation partners" in unity["text"]
    assert "its SDK may not be in the app" in unity["text"]
    assert doc["summary"]["set_up_only"] == 2 and doc["summary"]["ad_networks"] == 3


def test_markdown_says_set_up_for(store_ipa: Path) -> None:
    text = render_markdown(_scan(store_ipa), "test")
    assert "possible, set up only (low)" in text
    assert "The app is set up for Facebook SDK and Audience Network" in text
    assert "## Ad networks the app is set up for (SKAdNetwork)" in text
    assert "| Unity Ads" in text or "Unity" in text.split("## Ad networks")[1]
    assert "Confirm in the source whether the code of" in text
    assert "2 of them set up only" in text


def test_wording_helpers_never_claim_code() -> None:
    assert "its code was not seen" in set_up_text("X")
    assert "set up for X" in set_up_text("X")
    assert "may not be in the app" in ad_network_text("X", found=False)
    assert "found by other evidence" in ad_network_text("X", found=True)


def test_cli_reports_label_set_up_only(store_ipa: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(store_ipa), "--format", "markdown", "--full"]) == 0
    text = capsys.readouterr().out
    assert "- Set up only: The app is set up for Facebook SDK and Audience Network" in text
    assert main(["scan", str(store_ipa)]) == 0
    doc = json.loads(capsys.readouterr().out)
    origin = {s["sdk_id"]: s for s in doc["reports"]["origin"]["sdks"]}
    kids = {s["sdk_id"]: s for s in doc["reports"]["kids"]["sdks"]}
    assert origin["facebook_sdk"]["set_up_only"] is True
    assert kids["google_mobile_ads"]["set_up_only"] is True
    assert doc["reports"]["kids"]["summary"]["sdks_set_up_only"] == 2


def test_listed_owner_known_only_by_clues_is_counted_apart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A URL scheme for QQ login says the app is set up for the SDK, not that its code is in the
    # app. The owner's status is still "listed", so the counts say how many rest on that.
    files = {
        "Info.plist": plist(info(CFBundleURLTypes=[{"CFBundleURLSchemes": ["tencent1105957434"]}])),
        "Example": macho(classnames=["AppDelegate"], encrypted=True),
    }
    path = write_ipa(tmp_path / "Clue.ipa", files)
    assert main(["scan", str(path)]) == 0
    doc = json.loads(capsys.readouterr().out)
    origin = doc["reports"]["origin"]
    qq = next(s for s in origin["sdks"] if s["sdk_id"] == "qq_sdk")
    assert (qq["status"], qq["detection"], qq["set_up_only"]) == ("listed", "possible", True)
    assert origin["summary"]["listed"] == 1 and origin["summary"]["listed_possible"] == 1
    assert main(["scan", str(path), "--format", "markdown", "--full"]) == 0
    text = capsys.readouterr().out
    assert "1 with a country on a chosen list (1 of them possible only" in text
    assert "Confirm it is there before you review its ownership" in text
    assert "Review the ownership records of" not in text


def test_kids_sarif_is_a_note_for_a_set_up_only_sdk(tmp_path: Path) -> None:
    sdk = Sdk(
        id="vendor_ads",
        name="Vendor Ads",
        category="ads",
        platforms=(Platform.IOS,),
        signals=Signals(ios_plist_keys=("VendorAdsAppID",), ios_frameworks=("VendorAds",)),
        settings=(
            Setting(
                "Child-directed flag",
                Platform.IOS,
                "Info.plist key",
                "VendorAdsChildDirected",
                "true",
                "https://example.com/docs/coppa",
                purpose="child_directed",
            ),
        ),
        facts=(),
        owner_unknown=True,
    )
    registry = Registry(sdks=(sdk,), countries=(), country_lists=())
    files = {
        "Info.plist": plist(info(VendorAdsAppID="123", VendorAdsChildDirected=False)),
        "Example": macho(encrypted=True),
    }
    result = _scan(write_ipa(tmp_path / "V.ipa", files), registry)
    (finding,) = result.findings
    assert finding.set_up_only
    out = KidsReport().build(result, ReportContext("test"))
    (sarif,) = out.results
    assert sarif.level == NOTE and sarif.properties["set_up_only"] is True
    assert "set up only: the app is set up for it" in sarif.message
    # the same SDK found by its framework gives a warning, as before
    files["Frameworks/VendorAds.framework/VendorAds"] = macho()
    coded = _scan(write_ipa(tmp_path / "W.ipa", files), registry)
    assert not coded.findings[0].set_up_only
    (sarif,) = KidsReport().build(coded, ReportContext("test")).results
    assert sarif.level != NOTE


def _ios_clue_sdk(sdk_id: str, **signals: Any) -> Sdk:
    return Sdk(
        id=sdk_id,
        name=sdk_id,
        category="analytics",
        platforms=(Platform.IOS,),
        signals=Signals(**signals),
        settings=(),
        facts=(),
        owner_unknown=True,
    )
