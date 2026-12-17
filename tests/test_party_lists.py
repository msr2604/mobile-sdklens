"""US government lists that name companies (Commerce Entity List, FCC Covered List, OFAC):
the data file and its validator, the reviewed-link lookup (never name matching), the origin
report's Markdown, JSON and SARIF, and the --us-lists / us_lists selection."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from report_helpers import context, registry, scan_result
from sdklens.cli import main
from sdklens.core import ownership, party_list_matches
from sdklens.registry import default_root, load, validate
from sdklens.registry.schema import (
    Fact,
    FactConfidence,
    FactField,
    LinkBasis,
    ListAuthority,
    PartyList,
    PartyListEntry,
    PartyListLink,
    Platform,
    Sdk,
    Signals,
    SourceType,
)
from sdklens.reports.origin import OriginReport, build_data
from sdklens.reports.origin.report import RULE_US_LIST, US_LISTS_NOTE
from test_registry import COUNTRIES, GOOD_SDK, TODAY, make_registry

# --- the shipped data ----------------------------------------------------------------------


def test_repo_lists_are_the_five_us_lists() -> None:
    reg = registry()
    assert [p.id for p in reg.party_lists] == [
        "bis_entity_list",
        "fcc_covered_list",
        "ofac_sdn",
        "ofac_non_sdn",
        "dod_1260h",
    ]
    assert reg.party_list("bis_entity_list").legal_basis == "15 CFR Part 744, Supplement No. 4"
    assert "47 CFR 1.50002" in reg.party_list("fcc_covered_list").legal_basis
    assert reg.party_list("ofac_sdn").legal_basis == "31 CFR Chapter V"
    # kept apart from the country lists
    assert not {p.id for p in reg.party_lists} & {c.id for c in reg.country_lists}


def test_repo_every_link_has_sources_a_statement_and_known_companies() -> None:
    reg = registry()
    used = {f.entity_id for s in reg.sdks for f in s.facts if f.entity_id}
    assert reg.party_list_links
    for link in reg.party_list_links:
        assert link.statement.strip() and len(link.statement) > 60, link.entry
        assert link.source_urls and all(u.startswith("https://") for u in link.source_urls)
        assert set(link.entity_ids) <= used, link.entity_ids
    linked = {link.entry for link in reg.party_list_links}
    assert linked == {e.id for e in reg.party_list_entries}  # only linked entries are kept


def test_repo_entries_cite_their_publication() -> None:
    reg = registry()
    for entry in reg.party_list_entries:
        authority = reg.party_list(entry.lists[0]).authority
        if authority is ListAuthority.OFAC:
            assert entry.record_id and entry.programs, entry.id
        else:
            assert entry.citations, entry.id
            for c in entry.citations:
                assert re.fullmatch(r"\d+ FR \d+", c.cite)
                assert c.document and c.url.startswith("https://www.federalregister.gov/")


def test_repo_known_links() -> None:
    reg = registry()
    by_entry = {link.entry: link for link in reg.party_list_links}
    assert by_entry["ofac_tbank"].entity_ids == ("2534000KL0PLD6KG7T76",)
    assert by_entry["ofac_tbank"].basis is LinkBasis.IDENTIFIER
    entries = {e.id: e for e in reg.party_list_entries}
    assert entries["bis_iflytek"].citations[0].cite == "84 FR 54002"
    assert entries["bis_iflytek"].citations[0].document == "2019-22210"
    for entry in ("dod_hikvision", "dod_cetc"):  # same name as their OFAC entries
        assert by_entry[entry].basis is LinkBasis.SAME_NAME_AS_LINKED_ENTRY
    # Megvii and YooMoney are deliberately not linked (see the data file and docs/faq.md).
    names = " ".join(e.listed_name for e in reg.party_list_entries).casefold()
    assert "megvii" not in names and "yoomoney" not in names


# --- validator -----------------------------------------------------------------------------

SDK_WITH_ID = GOOD_SDK.replace(
    'value = "Example Ads Inc."\n', 'value = "Example Ads Inc."\nentity_id = "example-ads-inc"\n'
)

GOOD_LISTS = """\
[[list]]
id = "bis_entity_list"
name = "Entity List"
short_name = "Commerce Entity List"
authority = "bis"
legal_basis = "15 CFR Part 744, Supplement No. 4"
about = "A test list."
source_url = "https://www.ecfr.gov/x"
source_type = "government"
retrieved = 2026-11-01
as_of = 2026-10-30

[[list]]
id = "ofac_sdn"
name = "SDN List"
short_name = "OFAC SDN List"
authority = "ofac"
legal_basis = "31 CFR Chapter V"
about = "A test list."
source_url = "https://sanctionssearch.ofac.treas.gov/"
source_type = "government"
retrieved = 2026-11-01

[[entry]]
id = "bis_example"
lists = ["bis_entity_list"]
listed_name = "Example Ads Inc."
addresses = ["1 Example Road, Example City"]
source_url = "https://www.ecfr.gov/x"
retrieved = 2026-11-01

[[entry.citation]]
kind = "federal_register"
cite = "84 FR 22961"
date = 2019-05-21
document = "2019-10616"
url = "https://www.federalregister.gov/documents/2019/05/21/2019-10616/x"

[[entry]]
id = "ofac_example"
lists = ["ofac_sdn"]
listed_name = "EXAMPLE ADS INC"
identifiers = ["Registration Number 1 (Exampleland)"]
record_id = "12345"
programs = ["RUSSIA-EO14024"]
listed_on = 2022-04-06
source_url = "https://sanctionssearch.ofac.treas.gov/Details.aspx?id=12345"
retrieved = 2026-11-01

[[link]]
entry = "bis_example"
entity_ids = ["example-ads-inc"]
basis = "name_and_address"
statement = "Same name and the same street address as the company's terms give."
source_urls = ["https://example.com/terms"]
retrieved = 2026-11-01

[[link]]
entry = "ofac_example"
entity_ids = ["example-ads-inc"]
basis = "identifier"
statement = "The record gives registration number 1; the company's filing gives the same."
source_urls = ["https://example.gov/filing/1"]
retrieved = 2026-11-01
"""


def _lists_registry(root: Path, lists: str) -> Path:
    make_registry(root, {"example_ads": SDK_WITH_ID})
    (root / "us_lists.toml").write_text(lists, encoding="utf-8")
    return root


def _errors(root: Path) -> list[str]:
    return [i.message for i in validate(root, TODAY).errors]


def test_good_lists_file_loads(tmp_path: Path) -> None:
    root = _lists_registry(tmp_path, GOOD_LISTS)
    assert _errors(root) == []
    reg = load(root, TODAY)
    assert [p.id for p in reg.party_lists] == ["bis_entity_list", "ofac_sdn"]
    entry = reg.party_list_entries[0]
    assert entry.citations[0].published == date(2019, 5, 21)
    assert entry.addresses == ("1 Example Road, Example City",)
    assert reg.party_list_entries[1].programs == ("RUSSIA-EO14024",)
    assert reg.party_list_links[1].basis is LinkBasis.IDENTIFIER


def test_registry_without_lists_file_has_none(tmp_path: Path) -> None:
    root = make_registry(tmp_path, {"example_ads": GOOD_SDK})
    reg = load(root, TODAY)
    assert reg.party_lists == () and reg.party_list_links == ()


def test_lists_file_counts_in_the_content_hash(tmp_path: Path) -> None:
    from sdklens.registry import content_hash

    root = _lists_registry(tmp_path, GOOD_LISTS)
    before = content_hash(root)
    (root / "us_lists.toml").write_text(GOOD_LISTS.replace("A test list.", "Changed."))
    assert content_hash(root) != before


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        # a link must name a company the registry records
        ('entity_ids = ["example-ads-inc"]\nbasis = "identifier"',
         'entity_ids = ["someone-else"]\nbasis = "identifier"', "not used by any SDK fact"),
        # no link without its own reasons and sources
        ('statement = "Same name and the same street address as the company\'s terms give."\n',
         "", "'statement' must be a non-empty string"),
        ('source_urls = ["https://example.com/terms"]', "source_urls = []", "'source_urls'"),
        ('source_urls = ["https://example.com/terms"]', 'source_urls = ["http://example.com"]',
         "must be an https URL"),
        ('basis = "identifier"', 'basis = "similar_name"', "'basis' is 'similar_name'"),
        ('entry = "ofac_example"', 'entry = "nobody"', "entry 'nobody' is not defined"),
        # a link's basis needs the entry to publish what it compares
        ('identifiers = ["Registration Number 1 (Exampleland)"]\n', "",
         "basis 'identifier' compares the entry's identifiers"),
        ('addresses = ["1 Example Road, Example City"]\n', "",
         "basis 'name_and_address' compares the entry's addresses"),
        # a same-name link needs another entry with that name, linked by an identifier
        ('entity_ids = ["example-ads-inc"]\nbasis = "identifier"',
         'entity_ids = ["example-ads-inc"]\nbasis = "same_name_as_linked_entry"',
         "needs another entry with the same listed name"),
        # citations
        ('cite = "84 FR 22961"', 'cite = "84 Fed. Reg. 22961"', "must look like '84 FR 22961'"),
        ('document = "2019-10616"', 'document = "doc 5"', "must be an FR doc number"),
        ('url = "https://www.federalregister.gov/documents/2019/05/21/2019-10616/x"',
         'url = "https://example.com/rule"', "must link to federalregister.gov"),
        ('date = 2019-05-21', 'date = 2027-01-01', "is after 'retrieved'"),
        # OFAC entries need their record and programme tags
        ('programs = ["RUSSIA-EO14024"]\n', "", "needs 'programs'"),
        ('programs = ["RUSSIA-EO14024"]', 'programs = ["russia"]', "must be upper case"),
        ('record_id = "12345"', 'record_id = "abc"', "OFAC's record number"),
        ('listed_on = 2022-04-06', 'listed_on = 2027-04-06', "'listed_on' 2027-04-06 is after"),
        # entries and lists
        ('lists = ["ofac_sdn"]', 'lists = ["ofac_sdm"]', "list 'ofac_sdm' is not defined"),
        ('lists = ["ofac_sdn"]', 'lists = ["ofac_sdn", "bis_entity_list"]',
         "names lists of different publishers"),
        ('authority = "bis"', 'authority = "doj"', "'authority' is 'doj'"),
        ('as_of = 2026-10-30', 'as_of = 2026-11-30', "'as_of' 2026-11-30 is after"),
        ('listed_name = "EXAMPLE ADS INC"\n', 'listed_name = "EXAMPLE ADS INC"\ncolour = 1\n',
         "unknown key 'colour'"),
    ],
)  # fmt: skip
def test_bad_lists_file_is_an_error(tmp_path: Path, old: str, new: str, expected: str) -> None:
    assert old in GOOD_LISTS, old
    root = _lists_registry(tmp_path, GOOD_LISTS.replace(old, new, 1))
    errors = _errors(root)
    assert any(expected in e for e in errors), errors


def test_entry_without_a_link_is_an_error(tmp_path: Path) -> None:
    cut = GOOD_LISTS.index('[[link]]\nentry = "ofac_example"')
    root = _lists_registry(tmp_path, GOOD_LISTS[:cut])
    assert any("ofac_example: no [[link]] points at it" in e for e in _errors(root))


def test_bis_entry_needs_a_federal_register_citation(tmp_path: Path) -> None:
    start = GOOD_LISTS.index("[[entry.citation]]")
    end = GOOD_LISTS.index('[[entry]]\nid = "ofac_example"')
    root = _lists_registry(tmp_path, GOOD_LISTS[:start] + GOOD_LISTS[end:])
    assert any("needs a federal_register citation" in e for e in _errors(root))


def test_fcc_citation_format(tmp_path: Path) -> None:
    fcc = GOOD_LISTS.replace('authority = "bis"', 'authority = "fcc"').replace(
        'kind = "federal_register"\ncite = "84 FR 22961"\ndate = 2019-05-21\n'
        'document = "2019-10616"\n'
        'url = "https://www.federalregister.gov/documents/2019/05/21/2019-10616/x"',
        'kind = "fcc_public_notice"\ncite = "DA 26-870"\ndate = 2026-08-20\n'
        'url = "https://docs.fcc.gov/public/attachments/DA-26-870A1.pdf"',
    )
    assert _errors(_lists_registry(tmp_path / "a", fcc)) == []
    bad = fcc.replace('cite = "DA 26-870"', 'cite = "Public Notice 870"')
    assert any(
        "must look like 'DA 26-870'" in e for e in _errors(_lists_registry(tmp_path / "b", bad))
    )


def test_old_list_data_is_a_warning(tmp_path: Path) -> None:
    root = _lists_registry(tmp_path, GOOD_LISTS)
    result = validate(root, date(2028, 1, 1))
    assert result.ok or all("us_lists" not in i.file for i in result.errors)
    stale = [i for i in result.warnings if i.file == "us_lists.toml"]
    assert any("over 12 months ago" in i.message for i in stale)
    assert any(i.message.startswith("link[0]") for i in stale)


# --- matching: reviewed links only ---------------------------------------------------------

LISTS = (
    PartyList(
        "bis_entity_list", "Entity List", "Commerce Entity List", ListAuthority.BIS,
        "15 CFR Part 744, Supplement No. 4", "About.", "https://www.ecfr.gov/x",
        SourceType.GOVERNMENT, date(2026, 11, 1),
    ),
    PartyList(
        "ofac_sdn", "SDN List", "OFAC SDN List", ListAuthority.OFAC, "31 CFR Chapter V",
        "About.", "https://sanctionssearch.ofac.treas.gov/", SourceType.GOVERNMENT,
        date(2026, 11, 1),
    ),
)  # fmt: skip
ENTRY = PartyListEntry(
    "ofac_parent",
    ("ofac_sdn",),
    "PARENT CO",
    "https://sanctionssearch.ofac.treas.gov/Details.aspx?id=1",
    date(2026, 11, 1),
    record_id="1",
    programs=("RUSSIA-EO14024",),
)
LINK = PartyListLink(
    "ofac_parent",
    ("parent-co",),
    LinkBasis.IDENTIFIER,
    "The record gives registration 1; the parent's filing gives the same.",
    ("https://example.gov/filing",),
    date(2026, 11, 1),
)


def _fact(field: FactField, value: str, entity_id: str | None = None, **kw: object) -> Fact:
    base: dict[str, object] = {
        "field": field,
        "value": value,
        "statement": f"{value} per a filing.",
        "source_url": "https://example.gov/filing",
        "source_type": SourceType.OFFICIAL_FILING,
        "retrieved": date(2026, 11, 1),
        "confidence": FactConfidence.HIGH,
        "entity_id": entity_id,
    }
    base.update(kw)
    return Fact(**base)  # type: ignore[arg-type]


def _sdk(*facts: Fact) -> Sdk:
    return Sdk("x", "X SDK", "ads", (Platform.ANDROID,), Signals(android_packages=("x.y",)),
               (), facts, False)  # fmt: skip


def _matches(sdk: Sdk, chosen: tuple[PartyList, ...] = LISTS) -> list[str]:
    found = party_list_matches(ownership(sdk), chosen, (ENTRY,), (LINK,))
    return [f"{m.role}:{m.entity_id}:{','.join(m.lists)}" for m in found]


def test_link_matches_the_company_by_entity_id() -> None:
    sdk = _sdk(
        _fact(FactField.OWNER, "Child LLC", "child-llc"),
        _fact(FactField.PARENT, "Parent Co", "parent-co"),
    )
    assert _matches(sdk) == ["parent:parent-co:ofac_sdn"]


def test_same_name_without_the_linked_entity_id_never_matches() -> None:
    """No fuzzy or exact name matching: only the entity_id a link names counts."""
    for eid in (None, "other-parent-co"):
        sdk = _sdk(
            _fact(FactField.OWNER, "PARENT CO", eid), _fact(FactField.PARENT, "Parent Co", eid)
        )
        assert _matches(sdk) == []


def test_only_counting_roles_count() -> None:
    news = _fact(FactField.PARENT, "Parent Co", "parent-co", source_type=SourceType.NEWS)
    low = _fact(FactField.PARENT, "Parent Co", "parent-co", confidence=FactConfidence.LOW)
    old = _fact(FactField.PARENT, "Parent Co", "parent-co", valid_to=date(2020, 1, 1))
    for fact in (news, low, old):
        assert _matches(_sdk(_fact(FactField.OWNER, "Child", "child"), fact)) == []
    # mentioned only in a country fact's scope: no role in this SDK
    country = _fact(FactField.COUNTRY_INCORPORATION, "RU", "parent-co", scope="Parent Co")
    assert _matches(_sdk(_fact(FactField.OWNER, "Child", "child"), country)) == []


def test_publisher_and_data_controller_count() -> None:
    sdk = _sdk(_fact(FactField.PUBLISHER, "Parent Co", "parent-co"))
    assert _matches(sdk) == ["publisher:parent-co:ofac_sdn"]
    sdk = _sdk(_fact(FactField.OWNER, "A", "a"), _fact(FactField.DATA_CONTROLLER, "P", "parent-co"))
    assert _matches(sdk) == ["data_controller:parent-co:ofac_sdn"]


def test_only_chosen_lists_count() -> None:
    sdk = _sdk(_fact(FactField.OWNER, "Parent Co", "parent-co"))
    assert _matches(sdk, (LISTS[0],)) == []
    assert _matches(sdk, ()) == []


# --- the origin report -----------------------------------------------------------------------

SDKS = ("huawei_push", "tbank_sdk", "sber_id", "yookassa", "iflytek_msc", "google_mobile_ads")


def _by_id(data: dict[str, Any]) -> dict[str, Any]:
    return {s["sdk_id"]: s for s in data["sdks"]}


def test_report_json_lists_and_matches() -> None:
    data = build_data(scan_result(SDKS), context())
    sdks = _by_id(data)
    assert [c["id"] for c in data["us_lists"]] == [p.id for p in registry().party_lists]
    assert data["us_lists_note"] == US_LISTS_NOTE
    assert data["summary"]["us_lists"] == 5
    assert sdks["google_mobile_ads"]["us_lists"] == []
    tbank = sdks["tbank_sdk"]["us_lists"][0]
    assert tbank["role"] == "publisher" and tbank["lists"] == ["ofac_sdn"]
    assert tbank["entry"]["record_id"] == "44259"
    assert tbank["link"]["basis"] == "identifier" and tbank["link"]["statement"]
    huawei = sdks["huawei_push"]["us_lists"]
    assert [(m["role"], m["entry"]["id"]) for m in huawei] == [
        ("owner", "bis_huawei_software_technologies"),
        ("parent", "ofac_huawei_investment_holding"),
        ("parent", "dod_huawei_investment_holding"),
    ]
    assert huawei[0]["text"] == (
        "The owner, Huawei Software Technologies Co., Ltd., for Chinese-mainland accounts, "
        "appears on the Commerce Entity List as 'Huawei Software Technologies Co., Ltd.' "
        "(84 FR 22961, 2019-05-21)."
    )
    assert sdks["yookassa"]["us_lists"][0]["text"].startswith(
        "The owner's parent, ПАО Сбербанк (Sberbank of Russia PJSC), as parent of Yandex.Money"
    )


def test_role_scope_and_sources_are_shown() -> None:
    """A role given only for a region (or, for a parent, for one company) is said so, with
    the source and date the role rests on."""
    made = _sdk(
        _fact(FactField.OWNER, "Child Co", "child-co"),
        _fact(
            FactField.PARENT, "ПАО Сбербанк (Sberbank of Russia PJSC)", "549300WE6TAF5EEWQS81",
            scope="Child Co", source_url="https://www.sec.gov/filing", as_of=date(2020, 3, 31),
        ),
    )  # fmt: skip
    data = build_data(scan_result(("huawei_hms_core", made, "sber_id")), context())
    sdks = _by_id(data)
    owner = sdks["huawei_hms_core"]["us_lists"][0]
    assert owner["role_scope"] == "Chinese-mainland accounts"
    assert owner["text"].startswith(
        "The owner, Huawei Software Technologies Co., Ltd., for Chinese-mainland accounts, "
        "appears on the Commerce Entity List"
    )
    assert owner["role_sources"][0]["source_url"].startswith("https://developer.huawei.com/")
    parent = sdks["x"]["us_lists"][0]
    assert parent["text"].startswith(
        "The owner's parent, ПАО Сбербанк (Sberbank of Russia PJSC), as parent of Child Co, "
        "appears on the OFAC SDN List and the OFAC non-SDN Consolidated Sanctions List as "
        "'PUBLIC JOINT STOCK COMPANY SBERBANK OF RUSSIA' (OFAC record 17018;"
    )
    assert parent["role_sources"][0]["as_of"] == "2020-03-31"
    sber = sdks["sber_id"]["us_lists"][0]
    assert sber["role_scope"] is None
    assert sber["text"].startswith("The owner, ПАО Сбербанк (Sberbank of Russia PJSC), appears")
    later = replace(context(), today=date(2026, 12, 2))
    text = "\n".join(OriginReport().build(scan_result((made,)), later).markdown)
    assert "Its role in this SDK rests on: [sec.gov]" in text
    assert "(as of 2020-03-31, **more than 12 months before this scan**)" in text


def test_us_lists_never_change_the_country_status() -> None:
    with_lists = _by_id(build_data(scan_result(SDKS), context()))
    without = _by_id(build_data(scan_result(SDKS), context(us_lists=())))
    for sdk_id in SDKS:
        assert with_lists[sdk_id]["status"] == without[sdk_id]["status"]
        assert without[sdk_id]["us_lists"] == []


def test_report_chosen_lists_only() -> None:
    data = build_data(scan_result(SDKS), context(us_lists=("bis_entity_list",)))
    sdks = _by_id(data)
    assert sdks["tbank_sdk"]["us_lists"] == [] and sdks["sber_id"]["us_lists"] == []
    assert [m["entry"]["id"] for m in sdks["huawei_push"]["us_lists"]] == [
        "bis_huawei_software_technologies"
    ]


def test_report_markdown_has_its_own_section() -> None:
    out = OriginReport().build(scan_result(SDKS), context())
    text = "\n".join(out.markdown)
    assert "- US government lists (separate from the owner-chain country status):" in text
    assert "## US government lists" in text
    assert text.index("## Country lists and rules") < text.index("## US government lists")
    assert "**OFAC SDN List** (31 CFR Chapter V;" in text
    assert "does not by itself mean that using an SDK is unlawful" in text
    assert "Why this is the same company (the entry gives a registration number" in text
    none = "\n".join(OriginReport().build(scan_result(SDKS), context(us_lists=())).markdown)
    assert "No US government list was chosen" in none


def test_report_sarif_has_a_separate_rule() -> None:
    out = OriginReport().build(scan_result(SDKS), context())
    assert RULE_US_LIST in out.rules
    results = [r for r in out.results if r.rule_id == RULE_US_LIST.id]
    assert {r.properties["sdk_id"] for r in results} == {
        "huawei_push", "tbank_sdk", "sber_id", "yookassa", "iflytek_msc"
    }  # fmt: skip
    assert all(r.level == "note" for r in results)
    assert all(r.message.endswith("Evidence for review, not legal advice.") for r in results)
    sber = next(r for r in results if r.properties["sdk_id"] == "sber_id")
    assert sber.properties["us_lists"] == ["ofac_sdn", "ofac_non_sdn"]


FORBIDDEN = re.compile(
    r"\b(banned|blacklist\w*|sanctioned|illegal|prohibited|violat\w*|unlawful)\b", re.I
)


def test_us_list_wording_is_neutral() -> None:
    """The report's own words about the lists: list names and quoted data only, no labels.
    The one use of "unlawful" is the note saying a listing does not by itself make use
    unlawful."""
    out = OriginReport().build(scan_result(SDKS), context())
    text = "\n".join(out.markdown) + json.dumps(out.data, ensure_ascii=False)
    text += " ".join(r.message for r in out.results)
    own = re.sub(r"https://\S+", "", text)
    reg = registry()
    quoted = [x for p in reg.party_lists for x in (p.about, p.note or "")]
    quoted += [x for e in reg.party_list_entries for x in (e.note or "",)]
    quoted += [link.statement for link in reg.party_list_links]
    quoted += [f.statement for s in SDKS for f in reg.sdk(s).facts]
    quoted += [f.note or "" for s in SDKS for f in reg.sdk(s).facts]
    for q in sorted(filter(None, quoted), key=len, reverse=True):
        own = own.replace(q, "").replace(json.dumps(q, ensure_ascii=False)[1:-1], "")
    own = own.replace("does not by itself mean that using an SDK is unlawful", "")
    assert not FORBIDDEN.search(own), FORBIDDEN.findall(own)


def test_stale_entry_is_marked() -> None:
    later = replace(context(), today=date(2028, 6, 1))
    data = build_data(scan_result(("tbank_sdk",)), later)
    match = data["sdks"][0]["us_lists"][0]
    assert match["entry"]["source"]["stale"] and match["link"]["stale"]
    text = "\n".join(OriginReport().build(scan_result(("tbank_sdk",)), later).markdown)
    assert "**(more than 12 months before this scan)**" in text


# --- selection: --us-lists and sdklens.toml ---------------------------------------------------


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from test_cli_reports import _demo

    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return _demo(tmp_path / "build")


def _us_lists(capsys: pytest.CaptureFixture[str], *argv: str) -> list[str]:
    assert main(["scan", *argv]) == 0
    doc = json.loads(capsys.readouterr().out)
    return [c["id"] for c in doc["reports"]["origin"]["us_lists"]]


def test_us_lists_default_is_all(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _us_lists(capsys, str(app)) == [p.id for p in load(default_root()).party_lists]


def test_us_lists_flag_and_aliases(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _us_lists(capsys, str(app), "--us-lists", "sdn,entity_list") == [
        "ofac_sdn",
        "bis_entity_list",
    ]
    assert _us_lists(capsys, str(app), "--us-lists", "") == []


def test_us_lists_config(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    Path("sdklens.toml").write_text('us_lists = ["fcc", "non_sdn"]\n')
    assert _us_lists(capsys, str(app)) == ["fcc_covered_list", "ofac_non_sdn"]
    assert _us_lists(capsys, str(app), "--us-lists", "ofac_sdn") == ["ofac_sdn"]  # flag wins


def test_unknown_us_list_exits_2(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(app), "--us-lists", "eu_list"]) == 2
    assert "unknown US list(s) eu_list" in capsys.readouterr().err
    Path("sdklens.toml").write_text("us_lists = 3\n")
    assert main(["scan", str(app)]) == 2
    assert "must be a list of strings" in capsys.readouterr().err


def test_countries_file_unchanged_by_lists() -> None:
    """The DOJ/PADFA country lists stay in countries.toml; the US lists in us_lists.toml."""
    assert "[[entry]]" not in COUNTRIES
    root = default_root()
    assert "us_lists" not in (root / "countries.toml").read_text(encoding="utf-8")


def test_the_defense_department_list_names_companies_by_their_own_statement() -> None:
    sdks = _by_id(build_data(scan_result(("wechat_open_sdk", "alipay_sdk")), context()))
    (tencent,) = sdks["wechat_open_sdk"]["us_lists"]
    assert tencent["lists"] == ["dod_1260h"] and tencent["link"]["basis"] == "company_statement"
    assert "appears on the Section 1260H list as 'Tencent Holdings Limited'" in tencent["text"]
    assert "Tencent says it is neither" in tencent["text"]  # the company's side is shown too
    assert sdks["wechat_open_sdk"]["status"] == "listed"  # from its country, never from the list


def test_a_list_of_names_needs_the_company_its_group_or_a_linked_entry_to_confirm() -> None:
    reg = registry()
    for link in reg.party_list_links:
        entry = next(e for e in reg.party_list_entries if e.id == link.entry)
        if entry.lists == ("dod_1260h",):
            assert link.basis in (
                LinkBasis.COMPANY_STATEMENT,
                LinkBasis.NAME_AND_GROUP,
                LinkBasis.SAME_NAME_AS_LINKED_ENTRY,
            )
            assert (link.basis is LinkBasis.NAME_AND_GROUP) == bool(entry.group)
