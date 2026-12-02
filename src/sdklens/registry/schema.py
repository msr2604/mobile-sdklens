"""The registry's typed records. registry/README.md describes the same schema in plain words."""

from __future__ import annotations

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
    """How sure a fact is: see REQUIREMENTS.md section 7."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ControlType(StrEnum):
    """How a parent controls the company below it."""

    EQUITY = "equity"  # it owns shares
    CONTRACTUAL_VIE = "contractual_vie"  # contracts, not shares (a variable interest entity)
    UNKNOWN = "unknown"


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
    "lockfile_names",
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
    lockfile_names: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Setting:
    """A known setting of an SDK, for example a child-safe flag, and the doc that defines it."""

    name: str
    platform: Platform
    where: str
    key: str
    safe_value: str
    doc_url: str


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
    conflicts_with: tuple[str, ...] = ()  # ids of facts in the same file that disagree
    note: str | None = None  # a caveat, in plain words

    @property
    def historical(self) -> bool:
        return self.valid_to is not None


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


@dataclass(frozen=True, slots=True)
class Registry:
    sdks: tuple[Sdk, ...]
    countries: tuple[Country, ...]
    country_lists: tuple[CountryList, ...]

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
