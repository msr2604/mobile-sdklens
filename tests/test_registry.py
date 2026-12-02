from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from sdklens.registry import RegistryError, default_root, load, validate
from sdklens.registry.schema import (
    ControlType,
    FactConfidence,
    FactField,
    LeiStatus,
    Platform,
    SourceType,
)

TODAY = date(2026, 12, 1)

COUNTRIES = """\
[[country]]
code = "CN"
name = "China"

[[country]]
code = "US"
name = "United States"

[[list]]
id = "test_list"
name = "A test list"
countries = ["CN"]
note = "For tests."
citation = "Test 1.1"
source_url = "https://example.gov/list"
source_type = "government"
retrieved = 2026-11-01
confidence = "high"
"""

GOOD_SDK = """\
id = "example_ads"
name = "Example Ads"
category = "ads"
platforms = ["android"]

[signals]
android_packages = ["com.example.ads"]
lockfile_names = ["maven:com.example:ads"]

[[settings]]
name = "Auto logging"
platform = "android"
where = "manifest meta-data in <application>"
key = "com.example.ads.AutoLog"
safe_value = "false"
doc_url = "https://example.com/docs"

[[facts]]
field = "owner"
value = "Example Ads Inc."
statement = "Example Ads is published by Example Ads Inc., per its terms."
source_url = "https://example.com/terms"
source_type = "vendor_site"
retrieved = 2026-11-01
confidence = "medium"

[[facts]]
field = "country_incorporation"
value = "US"
statement = "Example Ads Inc. is incorporated in the US, per its filing."
source_url = "https://example.gov/filing/1"
source_type = "official_filing"
retrieved = 2026-11-01
confidence = "high"
"""


def make_registry(root: Path, sdks: dict[str, str], countries: str = COUNTRIES) -> Path:
    (root / "sdks").mkdir(parents=True)
    (root / "countries.toml").write_text(countries, encoding="utf-8")
    for name, text in sdks.items():
        (root / "sdks" / f"{name}.toml").write_text(text, encoding="utf-8")
    return root


def messages(root: Path) -> list[str]:
    return [issue.message for issue in validate(root, TODAY).errors]


def test_good_registry_loads_into_typed_records(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK})
    result = validate(root, TODAY)
    assert result.ok and not result.warnings, result.issues
    registry = load(root, TODAY)
    sdk = registry.sdk("example_ads")
    assert sdk.platforms == (Platform.ANDROID,)
    assert sdk.signals.android_packages == ("com.example.ads",)
    assert sdk.signals.ios_frameworks == ()
    assert sdk.settings[0].platform is Platform.ANDROID
    owner = sdk.facts[0]
    assert owner.field is FactField.OWNER
    assert owner.source_type is SourceType.VENDOR_SITE
    assert owner.confidence is FactConfidence.MEDIUM
    assert owner.retrieved == date(2026, 11, 1)
    assert registry.country_list("test_list").countries == ("CN",)
    assert not sdk.owner_unknown


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda t: t.replace('id = "example_ads"', 'id = "other"'), "must match the file name"),
        (lambda t: t.replace('category = "ads"', 'category = "spyware"'), "'category'"),
        (lambda t: t.replace('platforms = ["android"]', 'platforms = ["windows"]'), "platforms"),
        (lambda t: t.replace('name = "Example Ads"\n', ""), "'name' must be"),
        (
            lambda t: t.replace("https://example.com/terms", "http://example.com/terms"),
            "https URL",
        ),
        (lambda t: t.replace("https://example.com/terms", "not a url"), "https URL"),
        (
            lambda t: t.replace(
                'retrieved = 2026-11-01\nconfidence = "medium"',
                'retrieved = 2027-01-01\nconfidence = "medium"',
            ),
            "in the future",
        ),
        (lambda t: t.replace('source_type = "vendor_site"', 'source_type = "blog"'), "source_type"),
        (lambda t: t.replace('confidence = "medium"', 'confidence = "sure"'), "'confidence'"),
        (lambda t: t.replace('field = "owner"', 'field = "boss"'), "'field'"),
        (lambda t: t.replace('statement = "Example Ads is', 'statemnt = "x'), "'statement'"),
        (lambda t: t.replace('value = "US"', 'value = "ZZ"'), "is not defined"),
        (lambda t: t.replace('field = "owner"', 'field = "parent"'), "needs an owner fact"),
        (lambda t: t.replace("[signals]", "owner_unknown = true\n\n[signals]"), "keep one"),
        (
            lambda t: t.replace('"maven:com.example:ads"', '"gradle:com.example:ads"'),
            "lockfile_names entry",
        ),
        (lambda t: t.replace("android_packages", "android_pakages"), "unknown key"),
        (lambda t: t.replace('doc_url = "https://example.com/docs"', ""), "'doc_url'"),
    ],
)
def test_bad_sdk_file_is_an_error(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    root = make_registry(tmp_path, {"example_ads": change(GOOD_SDK)})
    found = messages(root)
    assert any(expected in m for m in found), found
    with pytest.raises(RegistryError):
        load(root, TODAY)


DISPUTED_FACTS = """
[[facts]]
id = "hq_vendor"
field = "country_hq"
value = "US"
statement = "The vendor's site gives a US address."
scope = "Stated mailing address"
conflicts_with = ["hq_news"]
source_url = "https://example.com/about"
source_type = "vendor_site"
retrieved = 2026-11-01
confidence = "medium"

[[facts]]
id = "hq_news"
field = "country_hq"
value = "CN"
statement = "A news report says the company is run from China."
conflicts_with = ["hq_vendor"]
note = "The vendor denies this."
source_url = "https://news.example.com/story"
source_type = "news"
retrieved = 2026-11-01
confidence = "low"

[[facts]]
field = "parent"
value = "Example Holdings"
statement = "Example Holdings controls Example Ads Inc. by contract, per its filing."
control_type = "contractual_vie"
valid_from = 2019-01-01
valid_to = 2024-07-15
source_url = "https://example.gov/filing/2"
source_type = "official_filing"
retrieved = 2026-11-01
confidence = "high"

[[facts]]
field = "lei"
value = "5493000000000000XX00"
statement = "GLEIF lists this LEI for Example Ads Inc., status LAPSED."
lei_status = "lapsed"
source_url = "https://api.gleif.org/api/v1/lei-records/5493000000000000XX00"
source_type = "lei_registry"
retrieved = 2026-11-01
confidence = "high"
"""

RICH_SDK = GOOD_SDK + DISPUTED_FACTS


def test_optional_fact_keys_load(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": RICH_SDK})
    result = validate(root, TODAY)
    assert result.ok and not result.warnings, result.issues
    facts = load(root, TODAY).sdk("example_ads").facts
    vendor, news, parent, lei = facts[2:]
    assert vendor.id == "hq_vendor" and vendor.conflicts_with == ("hq_news",)
    assert vendor.scope == "Stated mailing address"
    assert news.note == "The vendor denies this."
    assert parent.control_type is ControlType.CONTRACTUAL_VIE
    assert parent.valid_from == date(2019, 1, 1) and parent.valid_to == date(2024, 7, 15)
    assert parent.historical and not vendor.historical
    assert lei.lei_status is LeiStatus.LAPSED
    assert facts[0].id is None and facts[0].conflicts_with == () and facts[0].scope is None


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        # conflicts must name existing fact ids, not the fact itself
        (
            lambda t: t.replace('conflicts_with = ["hq_news"]', 'conflicts_with = ["hq_gone"]'),
            "which is no fact's id",
        ),
        (
            lambda t: t.replace('conflicts_with = ["hq_news"]', 'conflicts_with = ["hq_vendor"]'),
            "names the fact itself",
        ),
        (
            lambda t: t.replace('conflicts_with = ["hq_news"]', "conflicts_with = []"),
            "non-empty list of fact ids",
        ),
        (
            lambda t: t.replace('conflicts_with = ["hq_news"]', 'conflicts_with = "hq_news"'),
            "non-empty list of fact ids",
        ),
        (lambda t: t.replace('id = "hq_news"', 'id = "hq_vendor"'), "used twice"),
        (lambda t: t.replace('id = "hq_news"', 'id = "HQ News"'), "must be lower case"),
        # dates
        (
            lambda t: t.replace("valid_from = 2019-01-01", "valid_from = 2025-01-01"),
            "'valid_to' 2024-07-15 is before 'valid_from' 2025-01-01",
        ),
        (
            lambda t: t.replace("valid_to = 2024-07-15", 'valid_to = "soon"'),
            "'valid_to' must be a date",
        ),
        # control type and LEI status
        (lambda t: t.replace('"contractual_vie"', '"friendship"'), "'control_type'"),
        (
            lambda t: t.replace('scope = "Stated mailing address"', 'control_type = "equity"'),
            "only for parent and ultimate_parent",
        ),
        (lambda t: t.replace('"lapsed"', '"expired"'), "'lei_status'"),
        (
            lambda t: t.replace('note = "The vendor denies this."', 'lei_status = "issued"'),
            "only for lei facts",
        ),
        (lambda t: t.replace('scope = "Stated mailing address"', 'scope = ""'), "'scope'"),
        # the required keys stay required when optional ones are present
        (
            lambda t: t.replace('source_url = "https://news.example.com/story"\n', ""),
            "'source_url'",
        ),
        (
            lambda t: t.replace('retrieved = 2026-11-01\nconfidence = "low"', 'confidence = "low"'),
            "'retrieved' must be a date",
        ),
        (lambda t: t.replace('confidence = "low"', ""), "'confidence'"),
    ],
)
def test_bad_optional_fact_keys_are_errors(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    text = change(RICH_SDK)
    assert text != RICH_SDK
    root = make_registry(tmp_path, {"example_ads": text})
    found = messages(root)
    assert any(expected in m for m in found), found


def test_empty_signals_is_an_error(tmp_path: Path) -> None:
    text = GOOD_SDK.replace('android_packages = ["com.example.ads"]\n', "").replace(
        'lockfile_names = ["maven:com.example:ads"]\n', ""
    )
    assert any("[signals] is empty" in m for m in messages(make_registry(tmp_path, {"a": text})))


def test_duplicate_ids_are_an_error(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK, "copy": GOOD_SDK})
    assert any("is also used by" in m for m in messages(root))


def test_unreadable_toml_is_an_error(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK + "\nbroken = [\n"})
    assert any("cannot read" in m for m in messages(root))


def test_old_fact_is_a_warning_not_an_error(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK.replace("2026-11-01", "2025-06-01")})
    result = validate(root, TODAY)
    assert result.ok
    assert any("over 12 months" in w.message for w in result.warnings)


def test_owner_unknown_needs_no_facts(tmp_path: Path) -> None:
    text = GOOD_SDK.split("[[facts]]")[0].replace("[signals]", "owner_unknown = true\n\n[signals]")
    assert validate(make_registry(tmp_path, {"example_ads": text}), TODAY).ok


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda t: t.replace('countries = ["CN"]', 'countries = ["XX"]'), "not defined"),
        (lambda t: t.replace('countries = ["CN"]', "countries = []"), "non-empty list"),
        (lambda t: t.replace('code = "US"', 'code = "usa"'), "two capital letters"),
        (lambda t: t.replace('code = "US"', 'code = "CN"'), "listed twice"),
        (lambda t: t.replace("https://example.gov/list", "ftp://example.gov"), "https URL"),
        (lambda t: t.replace('citation = "Test 1.1"\n', ""), "'citation'"),
    ],
)
def test_bad_countries_file_is_an_error(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK}, countries=change(COUNTRIES))
    found = messages(root)
    assert any(expected in m for m in found), found


def test_missing_files_are_errors(tmp_path: Path) -> None:
    found = messages(tmp_path)
    assert any(m == "missing" for m in found)
    assert any(m == "no SDK files" for m in found)


# The real registry in this repo.


def test_repo_registry_is_valid() -> None:
    result = validate(default_root())
    assert result.ok, [str(i) for i in result.errors]


def test_repo_registry_seed() -> None:
    registry = load()
    ids = {sdk.id for sdk in registry.sdks}
    assert ids >= {  # the seed; later SDK files add to it
        "firebase_analytics",
        "google_mobile_ads",
        "facebook_sdk",
        "appsflyer",
        "unity_ads",
        "jpush",
        "umeng",
        "pushwoosh",
        "yandex_mobile_ads",
        "huawei_hms_core",
        "google_ads_identifier",  # phase 1: keeps the ad-ID library apart from AdMob
        "google_play_age_signals",  # phase 1: the platform age-signal API
    }
    not_researched = {"google_ads_identifier", "google_play_age_signals"}
    for sdk in registry.sdks:
        assert sdk.owner_unknown == (sdk.id in not_researched), sdk.id
        assert bool(sdk.facts) != sdk.owner_unknown, sdk.id


def test_repo_registry_records_disagreement_control_and_history() -> None:
    registry = load()
    jpush_parents = [f for f in registry.sdk("jpush").facts if f.field is FactField.PARENT]
    assert {f.control_type for f in jpush_parents} == {ControlType.CONTRACTUAL_VIE}
    pushwoosh = [f for f in registry.sdk("pushwoosh").facts if f.conflicts_with]
    assert {f.value for f in pushwoosh} == {"US", "RU"}
    huawei = registry.sdk("huawei_hms_core").facts
    assert any(f.id == "gleif_no_parent" and f.conflicts_with for f in huawei)
    nebius = [f for f in registry.sdk("yandex_mobile_ads").facts if "Nebius" in f.value]
    assert nebius and all(f.historical and f.valid_to == date(2024, 7, 15) for f in nebius)
    lapsed = [f for f in registry.sdk("facebook_sdk").facts if f.lei_status is LeiStatus.LAPSED]
    assert [f.value for f in lapsed] == ["635400IRYI5QC7GUYI75"]


def test_repo_country_lists_are_kept_apart() -> None:
    registry = load()
    doj = registry.country_list("doj_28cfr202_601")
    padfa = registry.country_list("padfa")
    assert set(doj.countries) == {"CN", "HK", "MO", "CU", "IR", "KP", "RU", "VE"}
    assert set(padfa.countries) == {"CN", "RU", "IR", "KP"}
    assert doj.confidence is FactConfidence.HIGH
    assert padfa.confidence is FactConfidence.MEDIUM
