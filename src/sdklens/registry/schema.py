"""The registry's typed records. registry/README.md describes the same schema in plain words."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class FactField(StrEnum):
    """What an ownership fact is about."""

    OWNER = "owner"
    PARENT = "parent"
    ULTIMATE_PARENT = "ultimate_parent"
    COUNTRY_INCORPORATION = "country_incorporation"
    COUNTRY_HQ = "country_hq"
    OWNERSHIP_PERCENT = "ownership_percent"
    LEI = "lei"
    # A company a privacy notice names as data controller (for a region or service). Not an owner.
    DATA_CONTROLLER = "data_controller"
    # A company named as publisher or copyright holder (a licence, footer or store listing). The
    # source does not say it owns or operates the SDK, so it is not an owner either.
    PUBLISHER = "publisher"


# Facts whose value must be a country code listed in countries.toml.
COUNTRY_FIELDS: frozenset[FactField] = frozenset(
    {FactField.COUNTRY_INCORPORATION, FactField.COUNTRY_HQ}
)


class SourceType(StrEnum):
    """Where a fact comes from."""

    OFFICIAL_FILING = "official_filing"
    LEI_REGISTRY = "lei_registry"
    VENDOR_SITE = "vendor_site"
    GOVERNMENT = "government"
    NEWS = "news"
    OTHER = "other"


class FactConfidence(StrEnum):
    """How sure a fact is: see docs/design.md, Confidence."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ControlType(StrEnum):
    """How a parent controls the company below it."""

    EQUITY = "equity"  # it owns shares
    CONTRACTUAL_VIE = "contractual_vie"  # contracts, not shares (a variable interest entity)
    UNKNOWN = "unknown"


class HolderType(StrEnum):
    """Who holds a recorded stake (ownership_percent facts)."""

    COMPANY = "company"  # a company, fund or partnership
    PERSON = "person"  # one or more natural persons, as a filing names them


# The keys only ownership_percent facts carry: who holds what share of which company.
STAKE_KEYS = ("holder", "holder_type", "held", "held_id", "equity_percent", "votes_percent")


# Facts that describe ownership or control. Reports build "owner" and "parent" lines from these;
# data_controller and publisher facts are shown apart and never count as ownership.
OWNERSHIP_FIELDS: frozenset[FactField] = frozenset(
    {
        FactField.OWNER,
        FactField.PARENT,
        FactField.ULTIMATE_PARENT,
        FactField.OWNERSHIP_PERCENT,
    }
)

# Facts that may say how control works.
CONTROL_FIELDS: frozenset[FactField] = frozenset({FactField.PARENT, FactField.ULTIMATE_PARENT})


class LeiStatus(StrEnum):
    """The registration status GLEIF gives an LEI. A lapsed LEI was not renewed: its data is
    still on record but no longer re-checked."""

    ISSUED = "issued"
    LAPSED = "lapsed"
    RETIRED = "retired"
    ANNULLED = "annulled"
    MERGED = "merged"
    DUPLICATE = "duplicate"
    PENDING_TRANSFER = "pending_transfer"
    PENDING_ARCHIVAL = "pending_archival"


class Hosting(StrEnum):
    """Where an SDK can send its data. Owner country says little about data destination for an
    SDK whose server the app maker can run themselves."""

    VENDOR_CLOUD = "vendor_cloud"  # the vendor runs the server
    SELF_HOSTABLE = "self_hostable"  # the app maker can run the server
    ON_DEVICE = "on_device"  # data stays on the device unless the app sends it


class Platform(StrEnum):
    ANDROID = "android"
    IOS = "ios"


CATEGORIES: frozenset[str] = frozenset(
    {
        "ads",
        "analytics",
        "attribution",
        "push",
        "crash",
        "auth",
        "payments",
        "social",
        "platform",
        "other",
    }
)

# Prefixes for `lockfile_names` entries, one per package ecosystem.
LOCKFILE_ECOSYSTEMS: frozenset[str] = frozenset({"maven", "pod", "spm", "pub", "npm"})

SIGNAL_FIELDS: tuple[str, ...] = (
    "android_packages",
    "android_manifest",
    "android_native_libs",
    "android_version_files",
    "ios_frameworks",
    "ios_bundles",
    "ios_objc_prefixes",
    "ios_bundle_ids",
    "lockfile_names",
    "skadnetwork_ids",
    "ios_plist_keys",
    "ios_url_schemes",
    "ios_query_schemes",
    "ios_tracking_domains",
)


@dataclass(frozen=True, slots=True)
class Signals:
    """Names that point to one SDK. Each tuple may be empty, but not all of them."""

    android_packages: tuple[str, ...] = ()
    android_manifest: tuple[str, ...] = ()
    android_native_libs: tuple[str, ...] = ()
    android_version_files: tuple[str, ...] = ()
    ios_frameworks: tuple[str, ...] = ()
    ios_bundles: tuple[str, ...] = ()
    ios_objc_prefixes: tuple[str, ...] = ()
    # CFBundleIdentifier prefixes of the vendor's frameworks (from their Info.plist). When an SDK
    # lists them, a framework name match should also need a matching bundle id.
    ios_bundle_ids: tuple[str, ...] = ()
    lockfile_names: tuple[str, ...] = ()
    # Configuration clues from the app's Info.plist (see registry/README.md, "Info.plist
    # clues"). They show the app is set up for the SDK, not that its code is there.
    skadnetwork_ids: tuple[str, ...] = ()  # the network's own SKAdNetworkIdentifier values
    ios_plist_keys: tuple[str, ...] = ()  # top-level keys the vendor's setup guide adds
    ios_url_schemes: tuple[str, ...] = ()  # CFBundleURLSchemes patterns (scheme_problem)
    ios_query_schemes: tuple[str, ...] = ()  # LSApplicationQueriesSchemes patterns
    # Domains (and every subdomain) the vendor's own privacy manifest lists as tracking domains.
    ios_tracking_domains: tuple[str, ...] = ()


# --- URL scheme patterns ---------------------------------------------------------------------
#
# A pattern is lower-case literal text, optionally ending in one placeholder. Nothing else is
# accepted, so a pattern compiles to an anchored regular expression with one literal and at
# most one character-class repetition: it cannot backtrack badly on any input.

SCHEME_PLACEHOLDERS: dict[str, str] = {
    "{digits}": "[0-9]+",
    "{hex}": "[0-9a-f]+",
    "{alnum}": "[0-9a-z]+",
    "{any}": "[0-9a-z.+-]+",
}
_SCHEME_LITERAL = re.compile(r"^[a-z][a-z0-9.+-]*$")
MIN_SCHEME_PREFIX = 2  # literal characters before a placeholder


def scheme_problem(pattern: str) -> str | None:
    """Why `pattern` is not a valid URL scheme pattern, or None when it is."""
    literal, placeholder = pattern, ""
    for name in SCHEME_PLACEHOLDERS:
        if pattern.endswith(name):
            literal, placeholder = pattern[: -len(name)], name
            break
    if not _SCHEME_LITERAL.match(literal):
        return (
            "must be lower-case literal text (a-z, 0-9, '.', '+', '-', starting with a letter), "
            f"optionally ending in one of {', '.join(SCHEME_PLACEHOLDERS)}; regular "
            "expressions are not accepted"
        )
    if placeholder and len(literal) < MIN_SCHEME_PREFIX:
        return f"needs at least {MIN_SCHEME_PREFIX} literal characters before {placeholder}"
    return None


def scheme_regex(pattern: str) -> re.Pattern[str]:
    """The anchored expression a valid pattern stands for (compare with the case-folded
    scheme). Raises ValueError for an invalid pattern."""
    problem = scheme_problem(pattern)
    if problem is not None:
        raise ValueError(f"URL scheme pattern {pattern!r} {problem}")
    for name, cls in SCHEME_PLACEHOLDERS.items():
        if pattern.endswith(name):
            return re.compile(re.escape(pattern[: -len(name)]) + cls + r"\Z")
    return re.compile(re.escape(pattern) + r"\Z")


@dataclass(frozen=True, slots=True)
class Setting:
    """A known setting of an SDK, for example a child-safe flag, and the doc that defines it."""

    name: str
    platform: Platform
    where: str
    key: str
    safe_value: str  # the more protective value, as the vendor's doc gives it
    doc_url: str
    # Optional. "child_directed" when the vendor's doc describes the setting for children or
    # COPPA; "privacy" for a general data-collection setting. Unset: reports infer it from the
    # setting's name, key and doc URL (sdklens.core.settings.purpose_of).
    purpose: str | None = None
    # Optional. The value the SDK uses when the app does not set it, per the vendor's doc.
    default_value: str | None = None


@dataclass(frozen=True, slots=True)
class Fact:
    """One checkable statement about an SDK's owner, with its source and the date it was read."""

    field: FactField
    value: str
    statement: str
    source_url: str
    source_type: SourceType
    retrieved: date
    confidence: FactConfidence
    # Optional. `id` names the fact so others can point at it in `conflicts_with`.
    id: str | None = None
    scope: str | None = None  # which entity or region the fact is about, when it matters
    control_type: ControlType | None = None  # parent and ultimate_parent facts only
    lei_status: LeiStatus | None = None  # lei facts only
    valid_from: date | None = None  # when the stated relation began, if a source dates it
    valid_to: date | None = None  # when it ended; a fact with valid_to is history
    # True when valid_to is only the last day a source showed the relation (an archive copy, a
    # news date, a record's lapse), not a dated end. Render it as "last seen {valid_to}".
    valid_to_approx: bool = False
    conflicts_with: tuple[str, ...] = ()  # ids of facts in the same file that disagree
    note: str | None = None  # a caveat, in plain words
    # The date the source content describes (a filing's period end, a news report's date, a
    # registry record's last update). `retrieved` is when we read it; `as_of` is how old it is.
    as_of: date | None = None
    # The company the fact is about, stable across files: its LEI, or a slug ("bytedance").
    entity_id: str | None = None
    reviewed_by: tuple[str, ...] = ()  # people who checked the fact against its source
    reviewed: date | None = None  # when they last did
    # ownership_percent facts only: `holder` holds `equity_percent` of the shares (or registered
    # capital) and/or `votes_percent` of the votes of `held`. `entity_id` is the holder's;
    # `held_id` is the held company's, so a stake links to the owner chain.
    holder: str | None = None
    holder_type: HolderType | None = None
    held: str | None = None
    held_id: str | None = None
    equity_percent: float | None = None
    votes_percent: float | None = None

    @property
    def historical(self) -> bool:
        return self.valid_to is not None

    @property
    def ownership(self) -> bool:
        """True for facts about owners and parents (not data controllers or publishers)."""
        return self.field in OWNERSHIP_FIELDS


@dataclass(frozen=True, slots=True)
class HostingInfo:
    """Where an SDK's data can go, with the source that says so."""

    modes: tuple[Hosting, ...]
    statement: str
    source_url: str
    retrieved: date


@dataclass(frozen=True, slots=True)
class Sdk:
    id: str
    name: str
    category: str
    platforms: tuple[Platform, ...]
    signals: Signals
    settings: tuple[Setting, ...]
    facts: tuple[Fact, ...]
    owner_unknown: bool
    hosting: HostingInfo | None = None


@dataclass(frozen=True, slots=True)
class Country:
    code: str  # ISO 3166-1 alpha-2
    name: str


@dataclass(frozen=True, slots=True)
class CountryList:
    """A legal list of countries, for example the DOJ's countries of concern."""

    id: str
    name: str
    countries: tuple[str, ...]  # country codes
    note: str
    citation: str
    source_url: str
    source_type: SourceType
    retrieved: date
    confidence: FactConfidence


class CitationKind(StrEnum):
    """Where a list entry was published."""

    FEDERAL_REGISTER = "federal_register"  # "84 FR 22961", with the FR document number
    FCC_PUBLIC_NOTICE = "fcc_public_notice"  # "DA 26-870"


class ListAuthority(StrEnum):
    """Who publishes a party list. It decides what each entry must cite."""

    BIS = "bis"  # Commerce, Bureau of Industry and Security: a Federal Register citation
    FCC = "fcc"  # Federal Communications Commission: an FCC public notice
    OFAC = "ofac"  # Treasury, OFAC: the record number and its programme tags
    DOD = "dod"  # Defense Department: a Federal Register citation


class LinkBasis(StrEnum):
    """How a link shows that a listed party and a registry company are the same."""

    # The list entry publishes a registration number, tax ID or LEI that the company's own
    # record (GLEIF or a filing) also gives.
    IDENTIFIER = "identifier"
    # The listed name and a listed street address match the company's published name and
    # registered address.
    NAME_AND_ADDRESS = "name_and_address"
    # The listed name is the company's full legal name, and the list gives only a city, which
    # matches the company's published address.
    NAME_AND_CITY = "name_and_city"
    # The list gives only names. The listed name is the company's full legal name, and the
    # company itself says, in a filing or in court, that it is the listed party.
    COMPANY_STATEMENT = "company_statement"
    # The list gives only names, but the entry states a relation between two companies (a
    # parent and its subsidiary) that the companies' own filings give too, both full legal names.
    NAME_AND_GROUP = "name_and_group"
    # The list gives only names. The listed name is, letter for letter (case aside), the name of
    # another US list entry that is linked to the same company by an identifier.
    SAME_NAME_AS_LINKED_ENTRY = "same_name_as_linked_entry"


@dataclass(frozen=True, slots=True)
class PartyList:
    """A US government list that names companies (the Commerce Entity List, the FCC Covered
    List, OFAC's lists). Kept apart from the country lists."""

    id: str
    name: str
    short_name: str
    authority: ListAuthority  # who publishes it; decides what an entry must cite
    legal_basis: str  # "15 CFR Part 744, Supplement No. 4"
    about: str  # what the list is, in plain words
    source_url: str
    source_type: SourceType
    retrieved: date
    as_of: date | None = None  # the list version read ("up to date as of")
    note: str | None = None


@dataclass(frozen=True, slots=True)
class ListCitation:
    """Where an entry was published: a Federal Register rule or an FCC public notice."""

    kind: CitationKind
    cite: str  # "84 FR 22961", "DA 26-870"
    published: date  # the `date` key in the data file
    url: str
    document: str | None = None  # the FR document number, "2019-10616"


@dataclass(frozen=True, slots=True)
class PartyListEntry:
    """One entry of one or more party lists, as published. Only entries a link points at are
    kept in the registry."""

    id: str
    lists: tuple[str, ...]  # PartyList ids
    listed_name: str  # exactly as published
    source_url: str  # where the entry's text was read
    retrieved: date
    aliases: tuple[str, ...] = ()
    addresses: tuple[str, ...] = ()
    identifiers: tuple[str, ...] = ()  # registration numbers, tax IDs, LEIs the entry gives
    group: tuple[str, ...] = ()  # parent and subsidiary relations the entry states
    # what the listed company itself says about its listing, when it disputes it
    company_response: str | None = None
    listed_under: str | None = None  # the country heading the entry sits under, if any
    citations: tuple[ListCitation, ...] = ()
    record_id: str | None = None  # OFAC's record number
    programs: tuple[str, ...] = ()  # OFAC programme tags, "RUSSIA-EO14024"
    listed_on: date | None = None  # a listing date the source gives
    as_of: date | None = None
    note: str | None = None


@dataclass(frozen=True, slots=True)
class PartyListLink:
    """A hand-written statement that registry companies (by entity_id) are the party a list
    entry names. Never made by matching names."""

    entry: str  # a PartyListEntry id
    entity_ids: tuple[str, ...]  # registry entity_ids of the same company
    basis: LinkBasis
    statement: str  # why they are the same, citing what each side publishes
    source_urls: tuple[str, ...]  # sources for the registry side
    retrieved: date


@dataclass(frozen=True, slots=True)
class RegistryInfo:
    """Which registry a run used, for the run manifest."""

    version: str  # from registry.toml, for example "2026.12.1"; "unversioned" if it has none
    built: date | None  # the day this version was cut
    content_hash: str  # "sha256:<hex>" over every data file; see loader.content_hash


@dataclass(frozen=True, slots=True)
class Registry:
    sdks: tuple[Sdk, ...]
    countries: tuple[Country, ...]
    country_lists: tuple[CountryList, ...]
    info: RegistryInfo | None = None  # None only for registries built in code (tests)
    party_lists: tuple[PartyList, ...] = ()
    party_list_entries: tuple[PartyListEntry, ...] = ()
    party_list_links: tuple[PartyListLink, ...] = ()

    @property
    def version(self) -> str:
        return self.info.version if self.info else "unversioned"

    @property
    def content_hash(self) -> str:
        return self.info.content_hash if self.info else ""

    @property
    def built(self) -> date | None:
        return self.info.built if self.info else None

    def sdk(self, sdk_id: str) -> Sdk:
        for sdk in self.sdks:
            if sdk.id == sdk_id:
                return sdk
        raise KeyError(sdk_id)

    def country_list(self, list_id: str) -> CountryList:
        for country_list in self.country_lists:
            if country_list.id == list_id:
                return country_list
        raise KeyError(list_id)

    def party_list(self, list_id: str) -> PartyList:
        for party_list in self.party_lists:
            if party_list.id == list_id:
                return party_list
        raise KeyError(list_id)
