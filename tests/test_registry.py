from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from sdklens.registry import (
    RegistryError,
    RegistryNotFoundError,
    content_hash,
    default_root,
    load,
    validate,
)
from sdklens.registry.schema import (
    ControlType,
    FactConfidence,
    FactField,
    HolderType,
    Hosting,
    LeiStatus,
    Platform,
    Registry,
    SourceType,
)
from sdklens.registry.validator import lei_checksum_ok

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
    if expected == "in the future":  # an editing check only: a slow clock must not stop a scan
        assert load(root, TODAY).sdks
        return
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
value = "5493000000000000XX93"
statement = "GLEIF lists this LEI for Example Ads Inc., status LAPSED."
lei_status = "lapsed"
source_url = "https://api.gleif.org/api/v1/lei-records/5493000000000000XX93"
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
        "google_ads_identifier",  # keeps the ad-ID library apart from AdMob
        "google_play_age_signals",  # the platform age-signal API
    }
    for sdk in registry.sdks:
        assert not sdk.owner_unknown, sdk.id
        assert sdk.facts, sdk.id


def test_repo_registry_records_disagreement_control_and_history() -> None:
    registry = load()
    jpush_parents = [f for f in registry.sdk("jpush").facts if f.field is FactField.PARENT]
    assert {f.control_type for f in jpush_parents} == {ControlType.CONTRACTUAL_VIE}
    chartboost = [f for f in registry.sdk("chartboost").facts if f.conflicts_with]
    assert {f.source_type.value for f in chartboost} == {"news", "official_filing"}
    huawei = registry.sdk("huawei_hms_core").facts
    assert any(f.id == "gleif_no_parent" and f.conflicts_with for f in huawei)
    nebius = [f for f in registry.sdk("yandex_mobile_ads").facts if "Nebius" in f.value]
    assert nebius and all(f.historical and f.valid_to == date(2024, 5, 17) for f in nebius)
    lapsed = [f for f in registry.sdk("facebook_sdk").facts if f.lei_status is LeiStatus.LAPSED]
    assert [f.value for f in lapsed] == ["635400IRYI5QC7GUYI75"]


def test_repo_mintegral_chain_follows_the_filings() -> None:
    facts = load().sdk("mintegral").facts
    # Note 32 of the 2025 annual report: controlling parties until 2026, now history
    seamless = [f for f in facts if f.field is FactField.PARENT and f.value.startswith("Seamless")]
    assert len(seamless) == 1 and seamless[0].historical
    assert seamless[0].control_type is ControlType.EQUITY
    duan = [f for f in facts if f.field is FactField.ULTIMATE_PARENT and "DUAN" in f.value]
    assert len(duan) == 1 and duan[0].valid_to == date(2026, 6, 2)
    # no controlling party since June 2026: Mobvista Inc. tops the current chain
    current_top = [f for f in facts if f.field is FactField.ULTIMATE_PARENT and not f.historical]
    assert [f.value for f in current_top] == ["Mobvista Inc. (汇量科技有限公司)"]
    stakes = {f.value for f in facts if f.field is FactField.OWNERSHIP_PERCENT and not f.historical}
    assert stakes == {"20.17% of issued shares", "100%"}
    countries = {
        (f.entity_id, f.value) for f in facts if f.field is FactField.COUNTRY_INCORPORATION
    }
    assert {("549300XQ1BJDBFKDWF24", "VG"), ("guangzhou-mobvista", "CN")} <= countries
    # one company per data-controller fact, each with its own entity and country
    controllers = [f for f in facts if f.field is FactField.DATA_CONTROLLER]
    assert all(";" not in f.value and f.entity_id for f in controllers)
    hq = {
        f.entity_id: f.value for f in facts if f.field is FactField.COUNTRY_HQ and not f.historical
    }
    assert hq["mintegral-international"] == "HK" and hq["mintegral-pte"] == "SG"


def test_repo_regional_operators_follow_one_rule() -> None:
    registry = load()
    csj = [f for f in registry.sdk("pangle").facts if f.entity_id == "ocean-engine-beijing"]
    assert {f.field for f in csj} == {FactField.PUBLISHER, FactField.COUNTRY_INCORPORATION}
    mintegral_cn = [
        f
        for f in registry.sdk("mintegral").facts
        if f.scope == "Natural persons located in the PRC"
    ]
    assert mintegral_cn and {f.field for f in mintegral_cn} == {FactField.DATA_CONTROLLER}


def test_repo_no_ownership_fact_rests_on_a_complaint_against_someone_else() -> None:
    jpush = load().sdk("jpush").facts
    assert not [f for f in jpush if f.source_type is SourceType.GOVERNMENT]
    owners = {f.value: f.source_type for f in jpush if f.field is FactField.OWNER}
    assert owners["Aurora Mobile Limited"] is SourceType.OFFICIAL_FILING


def test_repo_registry_lei_record_facts_have_as_of() -> None:
    for sdk in load().sdks:
        for f in sdk.facts:
            if f.source_type is SourceType.LEI_REGISTRY and "lei-records/" in f.source_url:
                assert f.as_of is not None, (sdk.id, f.field, f.value)


def test_repo_country_lists_are_kept_apart() -> None:
    registry = load()
    doj = registry.country_list("doj_28cfr202_601")
    padfa = registry.country_list("padfa")
    assert set(doj.countries) == {"CN", "HK", "MO", "CU", "IR", "KP", "RU", "VE"}
    assert set(padfa.countries) == {"CN", "RU", "IR", "KP"}
    assert doj.confidence is FactConfidence.HIGH
    # Re-checked 2026-12-02 against 15 U.S.C. 9901(c)(4).
    assert padfa.confidence is FactConfidence.HIGH


# --- registry identity, packaging, cross-SDK rules and the newer optional keys -------------

INFO = """\
version = "2026.12.1"
built = 2026-11-30

[[short_objc_prefix_ok]]
sdk = "example_ads"
prefix = "EXA"
reason = "Vendor classes EXAConfig, EXAEvent."
"""

OTHER_SDK = """\
id = "other_ads"
name = "Other Ads"
category = "ads"
platforms = ["android"]

[signals]
android_packages = ["com.other.ads"]

[[facts]]
field = "publisher"
value = "Other Ads Ltd."
statement = "The LICENSE file reads 'Copyright Other Ads Ltd.'."
source_url = "https://example.com/other/LICENSE"
source_type = "vendor_site"
retrieved = 2026-11-01
confidence = "medium"
"""


def test_registry_info_version_and_hash(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK})
    (root / "registry.toml").write_text('version = "2026.12.1"\nbuilt = 2026-11-30\n')
    registry = load(root, TODAY)
    assert registry.version == "2026.12.1"
    assert registry.built == date(2026, 11, 30)
    assert registry.content_hash.startswith("sha256:") and len(registry.content_hash) == 71
    assert registry.content_hash == content_hash(root)


def test_content_hash_is_stable_and_sees_every_change(tmp_path: Path) -> None:
    root = make_registry(tmp_path / "a", {"example_ads": GOOD_SDK})
    first = content_hash(root)
    # line endings do not matter, so a Windows checkout hashes the same
    sdk = root / "sdks" / "example_ads.toml"
    sdk.write_bytes(sdk.read_bytes().replace(b"\n", b"\r\n"))
    assert content_hash(root) == first
    sdk.write_text(GOOD_SDK.replace("Example Ads Inc.", "Example Ads Ltd."), encoding="utf-8")
    assert content_hash(root) != first


def test_registry_without_info_file_is_unversioned(tmp_path: Path) -> None:
    registry = load(make_registry(tmp_path, {"example_ads": GOOD_SDK}), TODAY)
    assert registry.version == "unversioned" and registry.built is None


def test_registry_built_in_code_has_defaults() -> None:
    registry = Registry(sdks=(), countries=(), country_lists=())
    assert registry.version == "unversioned" and registry.content_hash == ""


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        ('version = "1.0"\n', "must look like YYYY.MM.N"),
        ('version = "2026.12.1"\nbuilt = 2027-01-01\n', "is in the future"),
        ('version = "2026.12.1"\nrelease = 1\n', "unknown key"),
        (
            'version = "2026.12.1"\nbuilt = 2026-11-30\n'
            '[[shared_signal_ok]]\nfield = "android_packages"\nvalue = "x"\nsdks = ["a"]\n'
            'reason = "r"\n',
            "at least two SDK ids",
        ),
        ('[[short_objc_prefix_ok]]\nsdk = "a"\nprefix = "AB"\n', "'reason'"),
    ],
)
def test_bad_info_file_is_an_error(tmp_path: Path, info: str, expected: str) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK})
    (root / "registry.toml").write_text(info)
    found = messages(root)
    assert any(expected in m for m in found), found


def test_missing_registry_folder_says_so(tmp_path: Path) -> None:
    with pytest.raises(RegistryNotFoundError) as info:
        load(tmp_path / "nowhere", TODAY)
    assert "could not find its SDK registry" in str(info.value)
    assert isinstance(info.value, RegistryError)


def test_default_root_is_inside_the_package() -> None:
    root = default_root()
    assert root.parent.name == "registry" and root.parent.parent.name == "sdklens"
    assert (root / "registry.toml").is_file() and (root / "countries.toml").is_file()


def test_same_signal_in_two_sdks_is_an_error(tmp_path: Path) -> None:
    clash = OTHER_SDK.replace('"com.other.ads"', '"com.example.ads"')
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK, "other_ads": clash})
    assert any("is claimed by 2 SDKs" in m for m in messages(root))


def test_signals_are_compared_normalized(tmp_path: Path) -> None:
    clash = OTHER_SDK.replace(
        'android_packages = ["com.other.ads"]', 'lockfile_names = ["MAVEN:com.example:ADS"]'
    ).replace("MAVEN", "maven")
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK, "other_ads": clash})
    assert any("lockfile_names value 'maven:com.example:ads'" in m for m in messages(root))


def test_pod_subspecs_count_as_their_pod(tmp_path: Path) -> None:
    one = GOOD_SDK.replace('"maven:com.example:ads"', '"pod:Example/Ads"')
    other = OTHER_SDK.replace(
        'android_packages = ["com.other.ads"]', 'lockfile_names = ["pod:Example/Other"]'
    )
    root = make_registry(tmp_path, {"example_ads": one, "other_ads": other})
    assert any("pod:example" in m and "claimed by 2" in m for m in messages(root))


def test_shared_signal_allowed_with_a_reason(tmp_path: Path) -> None:
    clash = OTHER_SDK.replace('"com.other.ads"', '"com.example.ads"')
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK, "other_ads": clash})
    (root / "registry.toml").write_text(
        'version = "2026.12.1"\nbuilt = 2026-11-30\n'
        '[[shared_signal_ok]]\nfield = "android_packages"\nvalue = "com.example.ads"\n'
        'sdks = ["example_ads", "other_ads"]\nreason = "Both ship the same library."\n'
    )
    result = validate(root, TODAY)
    assert result.ok, result.issues


def test_unused_shared_signal_allowance_is_a_warning(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK, "other_ads": OTHER_SDK})
    (root / "registry.toml").write_text(
        'version = "2026.12.1"\nbuilt = 2026-11-30\n'
        '[[shared_signal_ok]]\nfield = "android_packages"\nvalue = "com.gone"\n'
        'sdks = ["example_ads", "other_ads"]\nreason = "Old."\n'
    )
    result = validate(root, TODAY)
    assert result.ok and any("is not shared" in w.message for w in result.warnings)


@pytest.mark.parametrize(
    "name",
    [
        "maven:com.example",  # no artifact: no index can match it
        "maven:com.example:ads:1.0",
        "maven:example:*",  # a wildcard needs a dotted group
        "maven::ads",
        "pod:Example Ads",
        "npm:Example-Ads",
        "pub:Example_Ads",
        "spm:owner/example-ads",
        "pod:Example*",
    ],
)
def test_lockfile_names_no_index_can_match_are_errors(tmp_path: Path, name: str) -> None:
    text = GOOD_SDK.replace('"maven:com.example:ads"', f'"{name}"')
    root = make_registry(tmp_path, {"example_ads": text})
    assert any("lockfile_names entry" in m for m in messages(root)), messages(root)


@pytest.mark.parametrize(
    "name",
    ["maven:vivo:vpush", "maven:com.example:*", "npm:@example/ads", "pod:Example/Ads", "spm:ads"],
)
def test_good_lockfile_names_pass(tmp_path: Path, name: str) -> None:
    text = GOOD_SDK.replace('"maven:com.example:ads"', f'"{name}"')
    assert validate(make_registry(tmp_path, {"example_ads": text}), TODAY).ok


def test_short_objc_prefix_is_a_warning_unless_allowed(tmp_path: Path) -> None:
    text = GOOD_SDK.replace("[signals]", '[signals]\nios_objc_prefixes = ["EXA"]')
    root = make_registry(tmp_path, {"example_ads": text})
    result = validate(root, TODAY)
    assert result.ok and any("shorter than 4" in w.message for w in result.warnings)
    (root / "registry.toml").write_text(INFO)
    result = validate(root, TODAY)
    assert result.ok and not result.warnings, result.issues


def test_unused_short_prefix_allowance_is_a_warning(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK})
    (root / "registry.toml").write_text(INFO)
    assert any("is not in use" in w.message for w in validate(root, TODAY).warnings)


def test_generic_framework_name_needs_bundle_ids(tmp_path: Path) -> None:
    text = GOOD_SDK.replace("[signals]", '[signals]\nios_frameworks = ["Segment"]')
    result = validate(make_registry(tmp_path / "a", {"example_ads": text}), TODAY)
    assert result.ok and any("common word" in w.message for w in result.warnings)
    text = text.replace("[signals]", '[signals]\nios_bundle_ids = ["com.example."]')
    result = validate(make_registry(tmp_path / "b", {"example_ads": text}), TODAY)
    assert result.ok and not result.warnings, result.issues
    assert load(tmp_path / "b", TODAY).sdk("example_ads").signals.ios_bundle_ids == (
        "com.example.",
    )


def test_bad_bundle_id_is_an_error(tmp_path: Path) -> None:
    text = GOOD_SDK.replace("[signals]", '[signals]\nios_bundle_ids = ["Segment"]')
    assert any("reverse-DNS" in m for m in messages(make_registry(tmp_path, {"a": text})))


HOSTING = """
[hosting]
modes = ["self_hostable", "vendor_cloud"]
statement = "Runs on the vendor's cloud or the app maker's server."
source_url = "https://example.com/self-host"
retrieved = 2026-11-01
"""


def test_hosting_loads(tmp_path: Path) -> None:
    text = GOOD_SDK.replace("[signals]", HOSTING + "\n[signals]")
    hosting = load(make_registry(tmp_path, {"example_ads": text}), TODAY).sdk("example_ads")
    assert hosting.hosting is not None
    assert hosting.hosting.modes == (Hosting.SELF_HOSTABLE, Hosting.VENDOR_CLOUD)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda t: t.replace('"vendor_cloud"]', '"moon"]'), "'modes'"),
        (lambda t: t.replace('modes = ["self_hostable", "vendor_cloud"]', "modes = []"), "'modes'"),
        (lambda t: t.replace("https://example.com/self-host", "nope"), "https URL"),
        (lambda t: t.replace('statement = "Runs', 'said = "Runs'), "unknown key"),
    ],
)
def test_bad_hosting_is_an_error(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    text = GOOD_SDK.replace("[signals]", change(HOSTING) + "\n[signals]")
    found = messages(make_registry(tmp_path, {"example_ads": text}))
    assert any(expected in m for m in found), found


def test_publisher_counts_as_owner_record_but_not_as_ownership(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"other_ads": OTHER_SDK})
    assert validate(root, TODAY).ok
    fact = load(root, TODAY).sdk("other_ads").facts[0]
    assert fact.field is FactField.PUBLISHER and not fact.ownership
    controller = GOOD_SDK.replace('field = "owner"', 'field = "data_controller"')
    assert any(
        "needs an owner fact" in m
        for m in messages(make_registry(tmp_path / "c", {"c": controller}))
    )


PROVENANCE = """\
as_of = 2025-12-31
entity_id = "example-ads"
reviewed_by = ["A. Reviewer", "B. Reviewer"]
reviewed = 2026-11-15
"""


def test_provenance_keys_load(tmp_path: Path) -> None:
    text = GOOD_SDK.replace('confidence = "medium"', PROVENANCE + 'confidence = "medium"')
    fact = load(make_registry(tmp_path, {"example_ads": text}), TODAY).sdk("example_ads").facts[0]
    assert fact.as_of == date(2025, 12, 31) and fact.entity_id == "example-ads"
    assert fact.reviewed_by == ("A. Reviewer", "B. Reviewer")
    assert fact.reviewed == date(2026, 11, 15)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda t: t.replace("as_of = 2025-12-31", "as_of = 2026-11-02"), "is after 'retrieved'"),
        (lambda t: t.replace('"example-ads"', '"Example Ads!"'), "'entity_id'"),
        (lambda t: t.replace('["A. Reviewer", "B. Reviewer"]', "[]"), "'reviewed_by'"),
        (lambda t: t.replace('"B. Reviewer"', '"A. Reviewer"'), "'reviewed_by'"),
        (lambda t: t.replace("reviewed = 2026-11-15", "reviewed = 2027-01-01"), "in the future"),
        (lambda t: t.replace("reviewed = 2026-11-15\n", ""), "go together"),
    ],
)
def test_bad_provenance_keys_are_errors(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    text = GOOD_SDK.replace('confidence = "medium"', change(PROVENANCE) + 'confidence = "medium"')
    found = messages(make_registry(tmp_path, {"example_ads": text}))
    assert any(expected in m for m in found), found


def test_lei_entity_id_must_be_the_lei(tmp_path: Path) -> None:
    text = RICH_SDK.replace(
        'lei_status = "lapsed"', 'lei_status = "lapsed"\nentity_id = "5493000000000000YY81"'
    )
    assert any(
        "must be the LEI itself" in m for m in messages(make_registry(tmp_path, {"e": text}))
    )


def test_lei_status_on_a_fact_read_from_an_lei_record(tmp_path: Path) -> None:
    fact = """
[[facts]]
field = "country_hq"
value = "CN"
statement = "GLEIF gives a headquarters address in China."
lei_status = "lapsed"
as_of = 2022-03-01
source_url = "https://api.gleif.org/api/v1/lei-records/5493000000000000XX93"
source_type = "lei_registry"
retrieved = 2026-11-01
confidence = "high"
"""
    result = validate(make_registry(tmp_path, {"example_ads": GOOD_SDK + fact}), TODAY)
    assert result.ok, result.issues
    assert any("over 12 months ago; rate it medium" in w.message for w in result.warnings)
    medium = GOOD_SDK + fact.replace('confidence = "high"', 'confidence = "medium"')
    assert not validate(make_registry(tmp_path / "m", {"example_ads": medium}), TODAY).warnings


def test_valid_to_approx(tmp_path: Path) -> None:
    text = RICH_SDK.replace(
        "valid_to = 2024-07-15", "valid_to = 2024-07-15\nvalid_to_approx = true"
    )
    parent = load(make_registry(tmp_path, {"example_ads": text}), TODAY).sdk("example_ads").facts[4]
    assert parent.valid_to_approx and parent.historical
    bad = GOOD_SDK.replace('confidence = "medium"', 'valid_to_approx = true\nconfidence = "medium"')
    assert any("needs 'valid_to'" in m for m in messages(make_registry(tmp_path / "b", {"b": bad})))


def test_repo_registry_has_identity_and_hosting() -> None:
    registry = load()
    assert registry.version != "unversioned" and registry.content_hash.startswith("sha256:")
    matomo = registry.sdk("matomo").hosting
    assert matomo is not None and matomo.modes == (Hosting.SELF_HOSTABLE, Hosting.VENDOR_CLOUD)
    signals = registry.sdk("firebase_analytics").signals
    assert not any(
        p.startswith("com.google.android.gms.measurement") for p in signals.android_packages
    )
    assert "cn.jiguang" not in registry.sdk("jpush").signals.android_packages


# --- rules against cheap mistakes and tampering ------------------------------------------------


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        # A vendor page (or any site called one) cannot carry a high-confidence fact.
        (
            lambda t: t.replace('confidence = "medium"', 'confidence = "high"'),
            "confidence 'high' needs a source_type",
        ),
        (
            lambda t: t.replace('source_type = "vendor_site"', 'source_type = "news"'),
            "a 'news' source can only give confidence 'low'",
        ),
        (
            lambda t: t.replace('source_type = "vendor_site"', 'source_type = "other"'),
            "a 'other' source can only give confidence 'low'",
        ),
        (
            lambda t: t.replace('source_type = "official_filing"', 'source_type = "lei_registry"'),
            "must cite the GLEIF record",
        ),
        (
            lambda t: t.replace('["com.example.ads"]', '["com"]'),
            "is a single segment",
        ),
    ],
)  # fmt: skip
def test_source_and_signal_rules(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    found = messages(make_registry(tmp_path, {"example_ads": change(GOOD_SDK)}))
    assert any(expected in m for m in found), found


def test_lei_check_digits(tmp_path: Path) -> None:
    assert lei_checksum_ok("5493006MHB84DD0ZWV18")  # Alphabet Inc., from GLEIF
    assert not lei_checksum_ok("5493006MHB84DD0ZWV19")
    lei = """
[[facts]]
field = "lei"
value = "5493006MHB84DD0ZWV19"
statement = "GLEIF lists this LEI for Example Ads Inc."
source_url = "https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV19"
source_type = "lei_registry"
retrieved = 2026-11-01
confidence = "high"
"""
    found = messages(make_registry(tmp_path / "a", {"example_ads": GOOD_SDK + lei}))
    assert any("value '5493006MHB84DD0ZWV19' is not a valid LEI" in m for m in found), found
    tagged = GOOD_SDK.replace(
        'confidence = "medium"', 'entity_id = "5493006MHB84DD0ZWV19"\nconfidence = "medium"'
    )
    found = messages(make_registry(tmp_path / "b", {"example_ads": tagged}))
    assert any("entity_id '5493006MHB84DD0ZWV19' is not a valid LEI" in m for m in found), found
    good = (GOOD_SDK + lei).replace("ZWV19", "ZWV18")
    assert messages(make_registry(tmp_path / "c", {"example_ads": good})) == []


def _company_sdk(sdk_id: str, country_facts: str) -> str:
    return f"""\
id = "{sdk_id}"
name = "{sdk_id}"
category = "ads"
platforms = ["android"]

[signals]
android_packages = ["com.example.{sdk_id}"]

[[facts]]
field = "owner"
value = "Example Holdings Inc."
entity_id = "example-holdings"
statement = "The terms name Example Holdings Inc."
source_url = "https://example.com/terms"
source_type = "vendor_site"
retrieved = 2026-11-01
confidence = "medium"
{country_facts}"""


def _country(field: str, code: str, extra: str = "") -> str:
    return f"""
[[facts]]
field = "{field}"
value = "{code}"
entity_id = "example-holdings"
statement = "A filing gives this country for Example Holdings Inc."
source_url = "https://example.gov/filing/1"
source_type = "official_filing"
retrieved = 2026-11-01
confidence = "high"
{extra}"""


def test_one_company_has_the_same_countries_in_every_file(tmp_path: Path) -> None:
    us = _country("country_incorporation", "US")
    same = {"one": _company_sdk("one", us), "two": _company_sdk("two", us)}
    assert messages(make_registry(tmp_path / "same", same)) == []
    # A country missing in one file, or flipped in one file, is an error naming both files.
    for name, other in (("missing", ""), ("flipped", _country("country_incorporation", "CN"))):
        sdks = {"one": _company_sdk("one", us), "two": _company_sdk("two", other)}
        result = validate(make_registry(tmp_path / name, sdks), TODAY)
        errors = [str(i) for i in result.errors]
        assert len(errors) == 1 and "different country facts" in errors[0], errors
        assert "sdks/one.toml, sdks/two.toml" in errors[0]
    # History and low-confidence facts do not count, as in the reports.
    old = _country("country_hq", "CN", "valid_to = 2020-01-01")
    sdks = {"one": _company_sdk("one", us), "two": _company_sdk("two", us + old)}
    assert messages(make_registry(tmp_path / "history", sdks)) == []


def test_a_clock_behind_the_registry_does_not_stop_a_scan() -> None:
    # Loading for a scan on a computer whose date is before the registry's own dates works;
    # `sdklens registry validate` still reports those dates as errors.
    from sdklens.registry.loader import default_root, load
    from sdklens.registry.validator import validate

    early = date(2020, 1, 1)
    assert load(today=early).sdks
    assert not validate(default_root(), early).ok
    assert validate(default_root(), early, future_dates=False).ok


STAKE_FACT = """
[[facts]]
field = "parent"
value = "Example Holdings Ltd."
statement = "Example Holdings Ltd. owns Example Ads Inc., per its filing."
entity_id = "example-holdings"
source_url = "https://example.gov/filing/2"
source_type = "official_filing"
retrieved = 2026-11-01
confidence = "high"

[[facts]]
field = "ownership_percent"
value = "25.5% of shares, 60% of votes"
statement = "Mr. Example holds 25.5% of the shares and 60% of the votes, per the filing."
scope = "Mr. Example, in Example Holdings Ltd."
holder = "Mr. Example"
holder_type = "person"
held = "Example Holdings Ltd."
held_id = "example-holdings"
equity_percent = 25.5
votes_percent = 60
source_url = "https://example.gov/filing/2"
source_type = "official_filing"
retrieved = 2026-11-01
confidence = "high"
"""


def test_stake_keys_load(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK + STAKE_FACT})
    assert validate(root, TODAY).ok, messages(root)
    stake = load(root, TODAY).sdk("example_ads").facts[-1]
    assert (stake.holder, stake.held, stake.held_id) == (
        "Mr. Example",
        "Example Holdings Ltd.",
        "example-holdings",
    )
    assert stake.holder_type is HolderType.PERSON
    assert (stake.equity_percent, stake.votes_percent) == (25.5, 60.0)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda t: t.replace('holder = "Mr. Example"\n', ""), "needs 'holder'"),
        (lambda t: t.replace('held = "Example Holdings Ltd."\n', ""), "needs 'held'"),
        (lambda t: t.replace('holder_type = "person"', 'holder_type = "trust"'), "'holder_type'"),
        (
            lambda t: t.replace("equity_percent = 25.5\nvotes_percent = 60\n", ""),
            "needs 'equity_percent' or 'votes_percent'",
        ),
        (lambda t: t.replace("equity_percent = 25.5", "equity_percent = 125"), "at most 100"),
        (lambda t: t.replace("equity_percent = 25.5", "equity_percent = 30"), "does not appear"),
        (lambda t: t.replace('held_id = "example-holdings"', 'held_id = "nobody"'), "held_id"),
        (
            lambda t: t.replace(
                'confidence = "high"\n\n[[facts]]\nfield = "ownership_percent"',
                'confidence = "high"\nholder = "X"\n\n[[facts]]\nfield = "ownership_percent"',
            ),
            "only for ownership_percent facts",
        ),
    ],
)
def test_bad_stake_keys_are_errors(
    tmp_path: Path, change: Callable[[str], str], expected: str
) -> None:
    text = change(GOOD_SDK + STAKE_FACT)
    assert text != GOOD_SDK + STAKE_FACT
    root = make_registry(tmp_path, {"example_ads": text})
    found = messages(root)
    assert any(expected in m for m in found), found


def test_one_company_has_the_same_stakes_in_every_file(tmp_path: Path) -> None:
    other = (
        GOOD_SDK.replace('"example_ads"', '"example_push"')
        .replace("com.example.ads", "com.example.push")
        .replace("maven:com.example:ads", "maven:com.example:push")
    )
    parent_only = STAKE_FACT.split('\n[[facts]]\nfield = "ownership_percent"')[0]
    root = make_registry(
        tmp_path, {"example_ads": GOOD_SDK + STAKE_FACT, "example_push": other + parent_only}
    )
    assert any("different ownership_percent facts" in m for m in messages(root))


def test_one_owner_has_the_same_parents_in_every_file(tmp_path: Path) -> None:
    good = GOOD_SDK.replace(
        'value = "Example Ads Inc."\n', 'value = "Example Ads Inc."\nentity_id = "example-ads"\n', 1
    )
    other = (
        good.replace('"example_ads"', '"example_push"')
        .replace("com.example.ads", "com.example.push")
        .replace("maven:com.example:ads", "maven:com.example:push")
    )
    parent_only = STAKE_FACT.split('\n[[facts]]\nfield = "ownership_percent"')[0]
    root = make_registry(tmp_path, {"example_ads": good + parent_only, "example_push": other})
    assert any("different parents in different SDK files" in m for m in messages(root))
