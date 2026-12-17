"""Checks the registry files before anything uses them.

Errors make the registry unusable; warnings (for example a fact older than 12 months) ask for a
re-check but do not fail it.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sdklens.registry.schema import (
    CATEGORIES,
    CONTROL_FIELDS,
    COUNTRY_FIELDS,
    LOCKFILE_ECOSYSTEMS,
    SIGNAL_FIELDS,
    STAKE_KEYS,
    CitationKind,
    ControlType,
    FactConfidence,
    FactField,
    HolderType,
    Hosting,
    LeiStatus,
    LinkBasis,
    ListAuthority,
    Platform,
    SourceType,
    scheme_problem,
    scheme_regex,
)

STALE_AFTER_DAYS = 365
COUNTRIES_FILE = "countries.toml"
INFO_FILE = "registry.toml"
PARTY_LISTS_FILE = "us_lists.toml"  # optional: US government lists that name companies
SDKS_DIR = "sdks"

# ObjC class prefixes shorter than this collide easily with app or other library classes.
MIN_OBJC_PREFIX = 4

# Single common English words that make poor iOS framework names to match on their own: an app
# or open-source module may use the same name. An SDK whose ios_frameworks holds one of these
# should also list ios_bundle_ids, so a match can require the vendor's bundle id.
GENERIC_FRAMEWORK_WORDS: frozenset[str] = frozenset(
    {
        "ads", "amplitude", "analytics", "app", "auth", "branch", "bridge", "bugs", "cache",
        "clarity", "client", "config", "consentviewcontroller", "core", "crash", "data", "events",
        "feed", "glean", "heap", "kit", "location", "log", "logger", "logs", "maps", "messaging",
        "metrics", "monitor", "network", "networking", "notifications", "payments", "purchases",
        "push", "segment", "sentry", "session", "share", "signal", "singular", "storage",
        "supportsdk", "sync", "trace", "tracker", "tracking", "ui", "user", "utils",
    }
)  # fmt: skip

_ID = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")
_LEI = re.compile(r"^[0-9A-Z]{18}[0-9]{2}$")
_ENTITY_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
GLEIF_HOST = "api.gleif.org"  # where every lei_registry fact must be read from
# The source types a high-confidence fact may rest on: a regulator, registry or government
# record. A vendor's own page is medium at most; news and "other" sources are low.
HIGH_SOURCES = frozenset(
    {SourceType.OFFICIAL_FILING.value, SourceType.LEI_REGISTRY.value, SourceType.GOVERNMENT.value}
)
LOW_ONLY_SOURCES = frozenset({SourceType.NEWS.value, SourceType.OTHER.value})
CHAIN_FIELDS = frozenset(
    {FactField.OWNER.value, FactField.PARENT.value, FactField.ULTIMATE_PARENT.value}
)


def lei_checksum_ok(lei: str) -> bool:
    """ISO 17442: the 20 characters, letters read as 10 to 35, leave remainder 1 mod 97."""
    return int("".join(str(int(c, 36)) for c in lei)) % 97 == 1


_VERSION = re.compile(r"^\d{4}\.\d{1,2}\.\d+$")
_BUNDLE_ID = re.compile(r"^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+\.?$")
_MAVEN_PART = re.compile(r"^[A-Za-z0-9_.-]+$")
_PUB_NAME = re.compile(r"^[a-z0-9_]+$")
_NPM_NAME = re.compile(r"^(@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$")
_POD_NAME = re.compile(r"^[A-Za-z0-9_.+-]+(/[A-Za-z0-9_.+-]+)*$")
_SPM_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
# Apple's SKAdNetwork identifier: lower-case letters and digits, then ".skadnetwork"
_SKADNETWORK_ID = re.compile(r"^[a-z0-9]{6,20}\.skadnetwork$")
_PLIST_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{2,79}$")
# A lower-case domain name with at least two labels (vendor.com), no scheme, path or wildcard
_DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_SCHEME_FIELDS = ("ios_url_schemes", "ios_query_schemes")

_SDK_KEYS = {
    "id",
    "name",
    "category",
    "platforms",
    "signals",
    "settings",
    "facts",
    "owner_unknown",
    "hosting",
}
_HOSTING_KEYS = {"modes", "statement", "source_url", "retrieved"}
_INFO_KEYS = {"version", "built", "shared_signal_ok", "short_objc_prefix_ok"}
_SHARED_KEYS = {"field", "value", "sdks", "reason"}
_SHORT_PREFIX_KEYS = {"sdk", "prefix", "reason"}
_SETTING_KEYS = {
    "name", "platform", "where", "key", "safe_value", "doc_url", "purpose", "default_value"
}  # fmt: skip
SETTING_PURPOSES = {"child_directed", "privacy"}
_FACT_KEYS = {
    "field",
    "value",
    "statement",
    "source_url",
    "source_type",
    "retrieved",
    "confidence",
    # optional
    "id",
    "scope",
    "control_type",
    "lei_status",
    "valid_from",
    "valid_to",
    "valid_to_approx",
    "conflicts_with",
    "note",
    "as_of",
    "entity_id",
    "reviewed_by",
    "reviewed",
    *STAKE_KEYS,
}
_LIST_KEYS = {
    "id",
    "name",
    "countries",
    "note",
    "citation",
    "source_url",
    "source_type",
    "retrieved",
    "confidence",
}


_PARTY_LIST_KEYS = {
    "id", "name", "short_name", "authority", "legal_basis", "about", "source_url",
    "source_type", "retrieved", "as_of", "note",
}  # fmt: skip
_ENTRY_KEYS = {
    "id", "lists", "listed_name", "source_url", "retrieved", "aliases", "addresses",
    "identifiers", "group", "company_response", "listed_under", "citation", "record_id",
    "programs", "listed_on", "as_of", "note",
}  # fmt: skip
_CITATION_KEYS = {"kind", "cite", "date", "url", "document"}
_LINK_KEYS = {"entry", "entity_ids", "basis", "statement", "source_urls", "retrieved"}
_FR_CITE = re.compile(r"^\d{1,3} FR \d{1,6}$")  # 84 FR 22961
_FR_DOCUMENT = re.compile(r"^\d{4}-\d{4,6}$")  # 2019-10616
_FCC_CITE = re.compile(r"^(DA|FCC) \d{2}-\d{1,5}$")  # DA 26-870
_OFAC_RECORD = re.compile(r"^\d+$")
_OFAC_PROGRAM = re.compile(r"^[A-Z0-9][A-Z0-9-]*$")  # RUSSIA-EO14024
# What each publisher's entries must cite.
CITATION_FOR: dict[ListAuthority, CitationKind] = {
    ListAuthority.BIS: CitationKind.FEDERAL_REGISTER,
    ListAuthority.FCC: CitationKind.FCC_PUBLIC_NOTICE,
    ListAuthority.DOD: CitationKind.FEDERAL_REGISTER,
}


class Level(StrEnum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    file: str
    message: str

    def __str__(self) -> str:
        return f"{self.level}: {self.file}: {self.message}"


@dataclass(frozen=True, slots=True)
class ValidationResult:
    issues: tuple[Issue, ...]

    @property
    def errors(self) -> tuple[Issue, ...]:
        return tuple(i for i in self.issues if i.level is Level.ERROR)

    @property
    def warnings(self) -> tuple[Issue, ...]:
        return tuple(i for i in self.issues if i.level is Level.WARNING)

    @property
    def ok(self) -> bool:
        return not self.errors


class _Collector:
    def __init__(self, today: date, future_dates: bool = True) -> None:
        self.today = today
        # False when loading for a scan: the reader's clock may be behind the registry's dates.
        self.future_dates = future_dates
        self.issues: list[Issue] = []

    def error(self, file: str, message: str) -> None:
        self.issues.append(Issue(Level.ERROR, file, message))

    def warning(self, file: str, message: str) -> None:
        self.issues.append(Issue(Level.WARNING, file, message))

    def text(self, file: str, where: str, table: dict[str, Any], key: str) -> str | None:
        value = table.get(key)
        if not isinstance(value, str) or not value.strip():
            self.error(file, f"{where}: '{key}' must be a non-empty string")
            return None
        return value

    def url(self, file: str, where: str, table: dict[str, Any], key: str) -> None:
        value = self.text(file, where, table, key)
        if value is None:
            return
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.netloc:
            self.error(file, f"{where}: '{key}' must be an https URL, got {value!r}")

    def choice(
        self, file: str, where: str, table: dict[str, Any], key: str, allowed: set[str]
    ) -> str | None:
        value = self.text(file, where, table, key)
        if value is not None and value not in allowed:
            self.error(file, f"{where}: '{key}' is {value!r}, expected one of {sorted(allowed)}")
            return None
        return value

    def day(self, file: str, where: str, table: dict[str, Any], key: str) -> date | None:
        value = table.get(key)
        if isinstance(value, str):
            try:
                value = date.fromisoformat(value)
            except ValueError:
                value = None
        if not isinstance(value, date):
            self.error(file, f"{where}: '{key}' must be a date (YYYY-MM-DD)")
            return None
        return value

    def retrieved(self, file: str, where: str, table: dict[str, Any]) -> None:
        value = self.day(file, where, table, "retrieved")
        if value is None:
            return
        if value > self.today:
            if self.future_dates:
                self.error(file, f"{where}: 'retrieved' {value} is in the future")
        elif (self.today - value).days > STALE_AFTER_DAYS:
            self.warning(file, f"{where}: retrieved {value}, over 12 months ago; re-check it")

    def unknown_keys(self, file: str, where: str, table: dict[str, Any], known: set[str]) -> None:
        for key in sorted(set(table) - known):
            self.error(file, f"{where}: unknown key '{key}'")


def _read(path: Path, out: _Collector) -> dict[str, Any] | None:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        out.error(path.name, f"cannot read: {exc}")
        return None


def _tables(file: str, where: str, value: object, out: _Collector) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(t, dict) for t in value):
        out.error(file, f"'{where}' must be an array of tables ([[{where}]])")
        return []
    return value


def _countries(root: Path, out: _Collector) -> set[str]:
    """Checks countries.toml and returns the country codes it defines."""
    path = root / COUNTRIES_FILE
    file = COUNTRIES_FILE
    if not path.is_file():
        out.error(file, "missing")
        return set()
    data = _read(path, out)
    if data is None:
        return set()
    out.unknown_keys(file, "top level", data, {"country", "list"})
    codes: set[str] = set()
    for entry in _tables(file, "country", data.get("country"), out):
        out.unknown_keys(file, "country", entry, {"code", "name"})
        code = out.text(file, "country", entry, "code")
        out.text(file, f"country {code}", entry, "name")
        if code is None:
            continue
        if not _COUNTRY_CODE.match(code):
            out.error(file, f"country code {code!r} must be two capital letters (ISO 3166-1)")
        if code in codes:
            out.error(file, f"country {code} is listed twice")
        codes.add(code)
    list_ids: set[str] = set()
    lists = _tables(file, "list", data.get("list"), out)
    if not lists:
        out.error(file, "no [[list]] entries")
    for entry in lists:
        list_id = out.text(file, "list", entry, "id") or "?"
        where = f"list {list_id}"
        if list_id in list_ids:
            out.error(file, f"{where}: duplicate id")
        list_ids.add(list_id)
        out.unknown_keys(file, where, entry, _LIST_KEYS)
        for key in ("name", "note", "citation"):
            out.text(file, where, entry, key)
        out.url(file, where, entry, "source_url")
        out.choice(file, where, entry, "source_type", {s.value for s in SourceType})
        out.choice(file, where, entry, "confidence", {c.value for c in FactConfidence})
        out.retrieved(file, where, entry)
        members = entry.get("countries")
        if not isinstance(members, list) or not members:
            out.error(file, f"{where}: 'countries' must be a non-empty list of country codes")
            continue
        for member in members:
            if member not in codes:
                out.error(file, f"{where}: country {member!r} is not defined in [[country]]")
    return codes


def _optional_fact_keys(
    file: str,
    where: str,
    fact: dict[str, Any],
    field: str | None,
    fact_ids: set[str],
    out: _Collector,
) -> None:
    """Checks a fact's optional keys: scope, note, control_type, lei_status, dates, conflicts."""
    for key in ("scope", "note"):
        if key in fact:
            out.text(file, where, fact, key)
    if "control_type" in fact:
        out.choice(file, where, fact, "control_type", {c.value for c in ControlType})
        if field is not None and field not in {f.value for f in CONTROL_FIELDS}:
            out.error(file, f"{where}: 'control_type' is only for parent and ultimate_parent facts")
    if "lei_status" in fact:
        out.choice(file, where, fact, "lei_status", {s.value for s in LeiStatus})
        from_registry = fact.get("source_type") == SourceType.LEI_REGISTRY
        if field is not None and field != FactField.LEI and not from_registry:
            out.error(
                file,
                f"{where}: 'lei_status' is only for lei facts, or facts read from an LEI record "
                "(source_type lei_registry)",
            )
    _provenance_keys(file, where, fact, field, out)
    valid_from = out.day(file, where, fact, "valid_from") if "valid_from" in fact else None
    valid_to = out.day(file, where, fact, "valid_to") if "valid_to" in fact else None
    if "valid_to_approx" in fact:
        if not isinstance(fact["valid_to_approx"], bool):
            out.error(file, f"{where}: 'valid_to_approx' must be true or false")
        elif "valid_to" not in fact:
            out.error(file, f"{where}: 'valid_to_approx' needs 'valid_to'")
    if valid_from is not None and valid_to is not None and valid_to < valid_from:
        out.error(file, f"{where}: 'valid_to' {valid_to} is before 'valid_from' {valid_from}")
    if "conflicts_with" not in fact:
        return
    others = fact["conflicts_with"]
    if (
        not isinstance(others, list)
        or not others
        or not all(isinstance(o, str) and o.strip() for o in others)
    ):
        out.error(file, f"{where}: 'conflicts_with' must be a non-empty list of fact ids")
        return
    for other in others:
        if other == fact.get("id"):
            out.error(file, f"{where}: 'conflicts_with' names the fact itself")
        elif other not in fact_ids:
            out.error(file, f"{where}: 'conflicts_with' names {other!r}, which is no fact's id")


def _stake_keys(
    file: str,
    where: str,
    fact: dict[str, Any],
    field: str | None,
    value: str | None,
    out: _Collector,
) -> None:
    """An ownership_percent fact says who holds what share of which company, as numbers that
    reports can compare with a list's ownership test; no other fact has these keys."""
    present = [k for k in STAKE_KEYS if k in fact]
    if field is None:
        return
    if field != FactField.OWNERSHIP_PERCENT:
        for key in present:
            out.error(file, f"{where}: '{key}' is only for ownership_percent facts")
        return
    for key in ("holder", "held"):
        if key not in fact:
            out.error(file, f"{where}: an ownership_percent fact needs '{key}'")
        else:
            out.text(file, where, fact, key)
    if "held_id" in fact:
        out.text(file, where, fact, "held_id")
    if "holder_type" not in fact:
        out.error(file, f"{where}: an ownership_percent fact needs 'holder_type'")
    else:
        out.choice(file, where, fact, "holder_type", {h.value for h in HolderType})
    numbers = [k for k in ("equity_percent", "votes_percent") if k in fact]
    if not numbers:
        out.error(
            file, f"{where}: an ownership_percent fact needs 'equity_percent' or 'votes_percent'"
        )
    for key in numbers:
        number = fact[key]
        if isinstance(number, bool) or not isinstance(number, int | float) or not 0 < number <= 100:
            out.error(file, f"{where}: '{key}' must be a number above 0 and at most 100")
        elif value is not None and f"{number:g}" not in value:
            out.error(file, f"{where}: '{key}' {number:g} does not appear in value {value!r}")


def _provenance_keys(
    file: str, where: str, fact: dict[str, Any], field: str | None, out: _Collector
) -> None:
    """Checks as_of, entity_id, reviewed_by and reviewed."""
    retrieved = fact.get("retrieved")
    if "as_of" in fact:
        as_of = out.day(file, where, fact, "as_of")
        if as_of is not None and isinstance(retrieved, date) and as_of > retrieved:
            out.error(file, f"{where}: 'as_of' {as_of} is after 'retrieved' {retrieved}")
        elif (
            as_of is not None
            and fact.get("confidence") == FactConfidence.HIGH
            and fact.get("lei_status") not in (None, LeiStatus.ISSUED)
            and field != FactField.LEI
            and (out.today - as_of).days > STALE_AFTER_DAYS
        ):
            out.warning(
                file,
                f"{where}: high confidence from a {fact.get('lei_status')} LEI record last "
                f"updated {as_of}, over 12 months ago; rate it medium or re-source it",
            )
    if "entity_id" in fact:
        entity = out.text(file, where, fact, "entity_id")
        if entity is not None and not (_LEI.match(entity) or _ENTITY_SLUG.match(entity)):
            out.error(
                file,
                f"{where}: 'entity_id' {entity!r} must be an LEI (20 characters) or a lower-case "
                "slug (letters, digits, - and _)",
            )
        value = fact.get("value")
        if (
            entity is not None
            and field == FactField.LEI
            and isinstance(value, str)
            and _LEI.match(value)
            and entity != value
        ):
            out.error(file, f"{where}: 'entity_id' of an lei fact must be the LEI itself")
    if "reviewed_by" in fact:
        people = fact["reviewed_by"]
        if (
            not isinstance(people, list)
            or not people
            or not all(isinstance(p, str) and p.strip() for p in people)
            or len(set(people)) != len(people)
        ):
            out.error(file, f"{where}: 'reviewed_by' must be a non-empty list of distinct names")
    if "reviewed" in fact:
        reviewed = out.day(file, where, fact, "reviewed")
        if reviewed is not None and reviewed > out.today and out.future_dates:
            out.error(file, f"{where}: 'reviewed' {reviewed} is in the future")
    if ("reviewed" in fact) != ("reviewed_by" in fact):
        out.error(file, f"{where}: 'reviewed' and 'reviewed_by' go together")


def _source_rules(
    file: str,
    where: str,
    fact: dict[str, Any],
    field: str | None,
    value: str | None,
    out: _Collector,
) -> None:
    """Rules that tie a fact's confidence to its kind of source, and LEI check digits. They
    cannot show that a source supports a fact (a person must read it); they stop the cheap
    mistakes: a blog cited as high confidence, an LEI record read from somewhere else, a
    mistyped LEI."""
    source, confidence = fact.get("source_type"), fact.get("confidence")
    if confidence == FactConfidence.HIGH and source not in HIGH_SOURCES and source is not None:
        out.error(
            file,
            f"{where}: confidence 'high' needs a source_type of {sorted(HIGH_SOURCES)}, not "
            f"{source!r}",
        )
    if source in LOW_ONLY_SOURCES and confidence not in (None, FactConfidence.LOW):
        out.error(file, f"{where}: a {source!r} source can only give confidence 'low'")
    url = fact.get("source_url")
    if (
        source == SourceType.LEI_REGISTRY
        and isinstance(url, str)
        and urlparse(url).hostname != GLEIF_HOST
    ):
        out.error(
            file,
            f"{where}: a lei_registry fact must cite the GLEIF record (https://{GLEIF_HOST}/...)",
        )
    for key, text in (("value", value if field == FactField.LEI else None),
                      ("entity_id", fact.get("entity_id"))):  # fmt: skip
        if isinstance(text, str) and _LEI.match(text) and not lei_checksum_ok(text):
            out.error(file, f"{where}: {key} {text!r} is not a valid LEI (check digits fail)")


def _lockfile_name(name: str) -> str | None:
    """Why no lockfile index can match `name`, or None if it is well formed."""
    ecosystem, sep, rest = name.partition(":")
    if not sep or not rest or ecosystem not in LOCKFILE_ECOSYSTEMS:
        return f"must start with one of {sorted(LOCKFILE_ECOSYSTEMS)} and a colon"
    if rest != rest.strip() or any(c.isspace() for c in rest):
        return "has white space"
    if ecosystem == "maven":
        parts = rest.split(":")
        if len(parts) != 2 or not all(parts):
            return "must be maven:<group>:<artifact> or maven:<group>:*"
        group, artifact = parts
        if "*" in group or not _MAVEN_PART.match(group):
            return "has a Maven group with characters Maven does not use"
        if artifact == "*" and "." not in group:
            return "may use `:*` only for a dotted group that holds nothing but the SDK"
        if artifact != "*" and not _MAVEN_PART.match(artifact):
            return "has an artifact with characters Maven does not use"
        return None
    if "*" in rest:
        return "`*` is only allowed as a whole Maven artifact (maven:com.vendor:*)"
    patterns = {"pod": _POD_NAME, "spm": _SPM_NAME, "pub": _PUB_NAME, "npm": _NPM_NAME}
    if not patterns[ecosystem].match(rest):
        hints = {
            "pod": "a pod name (subspecs as Pod/Sub)",
            "spm": "a package identity (the repository name, no owner/)",
            "pub": "a lower-case pub.dev name",
            "npm": "a lower-case npm name (@scope/name allowed)",
        }
        return f"is not {hints[ecosystem]}"
    return None


def _normalized(field: str, value: str) -> str:
    """The form two SDKs' signal values are compared in: case-folded, without spaces."""
    value = value.strip().casefold()
    if field == "lockfile_names":
        ecosystem, _, rest = value.partition(":")
        if ecosystem == "pod":  # Firebase/Analytics is the pod Firebase
            rest = rest.split("/", 1)[0]
        value = f"{ecosystem}:{rest}"
    return value


def _hosting(file: str, data: dict[str, Any], out: _Collector) -> None:
    hosting = data.get("hosting")
    if hosting is None:
        return
    if not isinstance(hosting, dict):
        out.error(file, "'hosting' must be a table ([hosting])")
        return
    out.unknown_keys(file, "hosting", hosting, _HOSTING_KEYS)
    modes = hosting.get("modes")
    allowed = {h.value for h in Hosting}
    if (
        not isinstance(modes, list)
        or not modes
        or not all(isinstance(m, str) and m in allowed for m in modes)
        or len(set(modes)) != len(modes)
    ):
        out.error(file, f"hosting: 'modes' must be a non-empty list from {sorted(allowed)}")
    out.text(file, "hosting", hosting, "statement")
    out.url(file, "hosting", hosting, "source_url")
    out.retrieved(file, "hosting", hosting)


def _sdk(path: Path, data: dict[str, Any], countries: set[str], out: _Collector) -> str | None:
    """Checks one SDK file and returns its id."""
    file = f"{SDKS_DIR}/{path.name}"
    out.unknown_keys(file, "top level", data, _SDK_KEYS)
    sdk_id = out.text(file, "top level", data, "id")
    if sdk_id is not None:
        if not _ID.match(sdk_id):
            out.error(file, f"id {sdk_id!r} must be lower case letters, digits and _")
        if sdk_id != path.stem:
            out.error(file, f"id {sdk_id!r} must match the file name")
    out.text(file, "top level", data, "name")
    out.choice(file, "top level", data, "category", set(CATEGORIES))
    _hosting(file, data, out)

    platforms = data.get("platforms")
    allowed_platforms = {p.value for p in Platform}
    if (
        not isinstance(platforms, list)
        or not platforms
        or not set(platforms) <= allowed_platforms
        or len(set(platforms)) != len(platforms)
    ):
        out.error(file, f"'platforms' must be a non-empty list from {sorted(allowed_platforms)}")

    signals = data.get("signals")
    if not isinstance(signals, dict):
        out.error(file, "missing [signals] table")
    else:
        out.unknown_keys(file, "signals", signals, set(SIGNAL_FIELDS))
        total = 0
        for key in SIGNAL_FIELDS:
            values = signals.get(key, [])
            if not isinstance(values, list) or not all(
                isinstance(v, str) and v.strip() for v in values
            ):
                out.error(file, f"signals.{key} must be a list of non-empty strings")
                continue
            if len(set(values)) != len(values):
                out.error(file, f"signals.{key} has a duplicate value")
            total += len(values)
        if total == 0:
            out.error(file, "[signals] is empty: an SDK needs at least one detection signal")
        for package in _strings(signals.get("android_packages")):
            if "." not in package.strip("."):
                out.error(
                    file,
                    f"signals.android_packages entry {package!r} is a single segment and would "
                    "match unrelated code; use the SDK's own package (com.vendor.sdk)",
                )
        for name in _strings(signals.get("lockfile_names")):
            problem = _lockfile_name(name)
            if problem is not None:
                out.error(file, f"signals.lockfile_names entry {name!r} {problem}")
        for bundle_id in _strings(signals.get("ios_bundle_ids")):
            if not _BUNDLE_ID.match(bundle_id):
                out.error(
                    file,
                    f"signals.ios_bundle_ids entry {bundle_id!r} must be a reverse-DNS bundle id "
                    "or prefix (io.vendor.Sdk, or io.vendor. for every id under it)",
                )
        for skan_id in _strings(signals.get("skadnetwork_ids")):
            if not _SKADNETWORK_ID.match(skan_id):
                out.error(
                    file,
                    f"signals.skadnetwork_ids entry {skan_id!r} must be an SKAdNetwork identifier "
                    "in lower case (abcd123456.skadnetwork)",
                )
        for key in _strings(signals.get("ios_plist_keys")):
            if not _PLIST_KEY.match(key):
                out.error(
                    file,
                    f"signals.ios_plist_keys entry {key!r} must be an Info.plist key "
                    "(letters, digits, _ . -; 3 to 80 characters)",
                )
        for domain in _strings(signals.get("ios_tracking_domains")):
            if not _DOMAIN.match(domain):
                out.error(
                    file,
                    f"signals.ios_tracking_domains entry {domain!r} must be a lower-case domain "
                    "name (vendor.com; no scheme, path or wildcard)",
                )
        for scheme_field in _SCHEME_FIELDS:
            for pattern in _strings(signals.get(scheme_field)):
                problem = scheme_problem(pattern)
                if problem is not None:
                    out.error(file, f"signals.{scheme_field} entry {pattern!r} {problem}")

    for index, setting in enumerate(_tables(file, "settings", data.get("settings"), out)):
        where = f"settings[{index}]"
        out.unknown_keys(file, where, setting, _SETTING_KEYS)
        for key in ("name", "where", "key", "safe_value"):
            out.text(file, where, setting, key)
        out.choice(file, where, setting, "platform", allowed_platforms)
        out.url(file, where, setting, "doc_url")
        if "purpose" in setting:
            out.choice(file, where, setting, "purpose", SETTING_PURPOSES)
        if "default_value" in setting:
            out.text(file, where, setting, "default_value")

    has_owner = False
    facts = _tables(file, "facts", data.get("facts"), out)
    fact_ids: set[str] = set()
    for index, fact in enumerate(facts):
        fact_id = fact.get("id")
        if fact_id is None:
            continue
        if not isinstance(fact_id, str) or not _ID.match(fact_id):
            out.error(file, f"facts[{index}]: id {fact_id!r} must be lower case, digits and _")
        elif fact_id in fact_ids:
            out.error(file, f"facts[{index}]: fact id {fact_id!r} is used twice")
        else:
            fact_ids.add(fact_id)
    for index, fact in enumerate(facts):
        where = f"facts[{index}]"
        out.unknown_keys(file, where, fact, _FACT_KEYS)
        field = out.choice(file, where, fact, "field", {f.value for f in FactField})
        value = out.text(file, where, fact, "value")
        out.text(file, where, fact, "statement")
        out.url(file, where, fact, "source_url")
        out.choice(file, where, fact, "source_type", {s.value for s in SourceType})
        out.choice(file, where, fact, "confidence", {c.value for c in FactConfidence})
        out.retrieved(file, where, fact)
        _optional_fact_keys(file, where, fact, field, fact_ids, out)
        _stake_keys(file, where, fact, field, value, out)
        _source_rules(file, where, fact, field, value, out)
        if field in (FactField.OWNER, FactField.PUBLISHER):
            has_owner = True
        if (
            field in {f.value for f in COUNTRY_FIELDS}
            and value is not None
            and (value not in countries)
        ):
            out.error(file, f"{where}: country {value!r} is not defined in {COUNTRIES_FILE}")

    entity_ids = {f.get("entity_id") for f in facts if isinstance(f, dict)}
    for index, fact in enumerate(facts):
        held_id = fact.get("held_id") if isinstance(fact, dict) else None
        if isinstance(held_id, str) and held_id not in entity_ids:
            out.error(
                file,
                f"facts[{index}]: held_id {held_id!r} is no fact's entity_id in this file; give "
                "the held company's facts that entity_id, so the stake links to it",
            )

    owner_unknown = data.get("owner_unknown", False)
    if not isinstance(owner_unknown, bool):
        out.error(file, "'owner_unknown' must be true or false")
    elif owner_unknown and has_owner:
        out.error(file, "has an owner or publisher fact and owner_unknown = true; keep one")
    elif not owner_unknown and not has_owner:
        out.error(file, "needs an owner fact (or a publisher fact), or owner_unknown = true")
    return sdk_id


def _strings(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


@dataclass(frozen=True, slots=True)
class _Allowances:
    """Exceptions registry.toml grants, each with a written reason."""

    shared: dict[tuple[str, str], frozenset[str]]  # (field, normalized value) -> sdk ids
    short_prefixes: frozenset[tuple[str, str]]  # (sdk id, prefix)


def _info(root: Path, out: _Collector) -> _Allowances:
    """Checks registry.toml (optional: version, built date and the allow-lists)."""
    path = root / INFO_FILE
    empty = _Allowances({}, frozenset())
    if not path.is_file():
        return empty
    data = _read(path, out)
    if data is None:
        return empty
    file = INFO_FILE
    out.unknown_keys(file, "top level", data, _INFO_KEYS)
    version = out.text(file, "top level", data, "version")
    if version is not None and not _VERSION.match(version):
        out.error(file, f"version {version!r} must look like YYYY.MM.N (2026.12.1)")
    built = out.day(file, "top level", data, "built")
    if built is not None and built > out.today and out.future_dates:
        out.error(file, f"'built' {built} is in the future")
    shared: dict[tuple[str, str], frozenset[str]] = {}
    for index, entry in enumerate(
        _tables(file, "shared_signal_ok", data.get("shared_signal_ok"), out)
    ):
        where = f"shared_signal_ok[{index}]"
        out.unknown_keys(file, where, entry, _SHARED_KEYS)
        field = out.choice(file, where, entry, "field", set(SIGNAL_FIELDS))
        value = out.text(file, where, entry, "value")
        out.text(file, where, entry, "reason")
        sdks = _strings(entry.get("sdks"))
        if len(set(sdks)) < 2 or len(sdks) != len(entry.get("sdks") or []):
            out.error(file, f"{where}: 'sdks' must list at least two SDK ids")
        if field is not None and value is not None:
            shared[(field, _normalized(field, value))] = frozenset(sdks)
    prefixes: set[tuple[str, str]] = set()
    entries = _tables(file, "short_objc_prefix_ok", data.get("short_objc_prefix_ok"), out)
    for index, entry in enumerate(entries):
        where = f"short_objc_prefix_ok[{index}]"
        out.unknown_keys(file, where, entry, _SHORT_PREFIX_KEYS)
        sdk = out.text(file, where, entry, "sdk")
        prefix = out.text(file, where, entry, "prefix")
        out.text(file, where, entry, "reason")
        if sdk is not None and prefix is not None:
            prefixes.add((sdk, prefix))
    return _Allowances(shared, frozenset(prefixes))


def _cross_sdk(
    sdks: dict[str, tuple[str, dict[str, Any]]], allow: _Allowances, out: _Collector
) -> None:
    """Checks that need every SDK file: shared signals, short ObjC prefixes, generic names."""
    claims: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for sdk_id, (file, data) in sdks.items():
        signals = data.get("signals")
        if not isinstance(signals, dict):
            continue
        for field in SIGNAL_FIELDS:
            for value in _strings(signals.get(field)):
                claims.setdefault((field, _normalized(field, value)), []).append((sdk_id, file))
        bundle_ids = _strings(signals.get("ios_bundle_ids"))
        for prefix in _strings(signals.get("ios_objc_prefixes")):
            if len(prefix) < MIN_OBJC_PREFIX and (sdk_id, prefix) not in allow.short_prefixes:
                out.warning(
                    file,
                    f"signals.ios_objc_prefixes {prefix!r} is shorter than {MIN_OBJC_PREFIX} "
                    f"characters and may match other code; use a longer class stem, or allow it "
                    f"with a reason in {INFO_FILE} [[short_objc_prefix_ok]]",
                )
        for name in _strings(signals.get("ios_frameworks")):
            if name.casefold() in GENERIC_FRAMEWORK_WORDS and not bundle_ids:
                out.warning(
                    file,
                    f"signals.ios_frameworks {name!r} is a common word; add the vendor's "
                    "signals.ios_bundle_ids so a match can require them; until then a match on the "
                    "name alone is reported as possible (low)",
                )
    _scheme_overlaps(sdks, claims)
    used: set[tuple[str, str]] = set()
    for key, owners in sorted(claims.items()):
        ids = {sdk_id for sdk_id, _ in owners}
        if len(owners) < 2:
            continue
        if len(ids) == 1:
            continue  # one SDK listing a value twice is caught per file
        if allow.shared.get(key) == frozenset(ids):
            used.add(key)
            continue
        field, value = key
        files = ", ".join(sorted(file for _, file in owners))
        out.error(
            files,
            f"signals.{field} value {value!r} is claimed by {len(ids)} SDKs "
            f"({', '.join(sorted(ids))}); give it to one, or list it with a reason in "
            f"{INFO_FILE} [[shared_signal_ok]]",
        )
    for key in sorted(set(allow.shared) - used):
        out.warning(INFO_FILE, f"shared_signal_ok {key[0]} {key[1]!r} is not shared; remove it")
    for sdk_id, prefix in sorted(allow.short_prefixes):
        entry = sdks.get(sdk_id)
        signals = entry[1].get("signals") if entry else None
        listed = _strings(signals.get("ios_objc_prefixes")) if isinstance(signals, dict) else []
        if prefix not in listed:
            out.warning(INFO_FILE, f"short_objc_prefix_ok {sdk_id} {prefix!r} is not in use")


def _scheme_overlaps(
    sdks: dict[str, tuple[str, dict[str, Any]]],
    claims: dict[tuple[str, str], list[tuple[str, str]]],
) -> None:
    """Adds a claim when one SDK's URL scheme pattern matches a scheme another SDK's pattern
    stands for (`fb{digits}` and `fb123`), so the shared-value check reports it like any
    other value two SDKs claim. A pattern's sample is its literal text plus `1`, which every
    placeholder accepts."""
    for field in _SCHEME_FIELDS:
        patterns: list[tuple[str, str, str]] = []  # (sdk id, file, pattern)
        for sdk_id, (file, data) in sdks.items():
            signals = data.get("signals")
            if isinstance(signals, dict):
                patterns += [
                    (sdk_id, file, p)
                    for p in _strings(signals.get(field))
                    if scheme_problem(p) is None
                ]
        for sdk_a, _, pattern in patterns:
            regex = scheme_regex(pattern)
            for sdk_b, file_b, other in patterns:
                if sdk_a == sdk_b or other == pattern:
                    continue
                sample = other[: other.index("{")] + "1" if "{" in other else other
                if regex.match(sample):
                    key = (field, _normalized(field, pattern))
                    owners = claims.setdefault(key, [])
                    if (sdk_b, file_b) not in owners:
                        owners.append((sdk_b, file_b))


def _counting(fact: dict[str, Any]) -> bool:
    """As sdklens.core.ownership.counts: current, not low confidence, not news."""
    return (
        "valid_to" not in fact
        and fact.get("confidence") != FactConfidence.LOW
        and fact.get("source_type") != SourceType.NEWS
    )


def _entity_countries(sdks: dict[str, tuple[str, dict[str, Any]]], out: _Collector) -> None:
    """One company, one answer: a company (by entity_id) that is owner, parent or ultimate
    parent in several SDK files must have the same counting country facts in each. Otherwise
    two SDKs of one company get different statuses."""
    country_fields = {f.value for f in COUNTRY_FIELDS}
    seen: dict[str, dict[str, set[tuple[str, str]]]] = {}  # entity -> file -> {(field, code)}
    for _, (file, data) in sdks.items():
        facts = [f for f in data.get("facts") or [] if isinstance(f, dict)]
        for fact in facts:
            entity = fact.get("entity_id")
            if isinstance(entity, str) and fact.get("field") in CHAIN_FIELDS and _counting(fact):
                seen.setdefault(entity, {}).setdefault(file, set())
        for fact in facts:
            entity, field, value = fact.get("entity_id"), fact.get("field"), fact.get("value")
            if (
                isinstance(entity, str)
                and file in seen.get(entity, {})
                and field in country_fields
                and isinstance(value, str)
                and _counting(fact)
            ):
                seen[entity][file].add((str(field), value))
    for entity, files in sorted(seen.items()):
        if len({frozenset(v) for v in files.values()}) < 2:
            continue
        parts = []
        for file, pairs in sorted(files.items()):
            shown = ", ".join(f"{f.removeprefix('country_')} {c}" for f, c in sorted(pairs))
            parts.append(f"{Path(file).stem}: {shown or 'none'}")
        out.error(
            ", ".join(sorted(files)),
            f"company {entity!r} has different country facts in different SDK files "
            f"({'; '.join(parts)}); give every file the same country_incorporation and "
            "country_hq facts for it, each with entity_id",
        )


def _entity_stakes(sdks: dict[str, tuple[str, dict[str, Any]]], out: _Collector) -> None:
    """One company, one answer for stakes too: a company in the owner chain of several SDK
    files must have the same counting stakes in it (held_id) in each, so two SDKs of one group
    show the same shareholders."""
    seen: dict[str, dict[str, set[tuple[object, ...]]]] = {}  # held company -> file -> stakes
    for _, (file, data) in sdks.items():
        facts = [f for f in data.get("facts") or [] if isinstance(f, dict)]
        for fact in facts:
            entity = fact.get("entity_id")
            if isinstance(entity, str) and fact.get("field") in CHAIN_FIELDS and _counting(fact):
                seen.setdefault(entity, {}).setdefault(file, set())
        for fact in facts:
            held = fact.get("held_id")
            if (
                fact.get("field") == FactField.OWNERSHIP_PERCENT
                and isinstance(held, str)
                and file in seen.get(held, {})
                and _counting(fact)
            ):
                seen[held][file].add(
                    (fact.get("holder"), fact.get("equity_percent"), fact.get("votes_percent"))
                )
    for entity, files in sorted(seen.items()):
        if len({frozenset(v) for v in files.values()}) < 2:
            continue
        parts = [
            f"{Path(file).stem}: {len(stakes)} stake(s)" for file, stakes in sorted(files.items())
        ]
        out.error(
            ", ".join(sorted(files)),
            f"company {entity!r} has different ownership_percent facts (held_id) in different "
            f"SDK files ({'; '.join(parts)}); give every file the same stakes in it",
        )


def _entity_parents(sdks: dict[str, tuple[str, dict[str, Any]]], out: _Collector) -> None:
    """One company, one answer for parents too: two SDKs with the same single owner company must
    record the same parents, or one is "parent not recorded" where the other is not."""
    seen: dict[str, dict[str, frozenset[tuple[str, str]]]] = {}  # owner -> file -> parents
    for _, (file, data) in sdks.items():
        facts = [f for f in data.get("facts") or [] if isinstance(f, dict) and _counting(f)]
        owners = {f.get("entity_id") for f in facts if f.get("field") == FactField.OWNER}
        owner = next(iter(owners)) if len(owners) == 1 else None
        if isinstance(owner, str):
            # a GLEIF exception names no company, so its text is what is compared
            seen.setdefault(owner, {})[file] = frozenset(
                (
                    str(f["field"]),
                    str(f["value"] if "(GLEIF: " in str(f["value"]) else f.get("entity_id")),
                )
                for f in facts
                if f.get("field") in (FactField.PARENT, FactField.ULTIMATE_PARENT)
            )
    for owner, files in sorted(seen.items()):
        if len(set(files.values())) < 2:
            continue
        parts = [
            f"{Path(file).stem}: {', '.join(f'{f} {v}' for f, v in sorted(found)) or 'none'}"
            for file, found in sorted(files.items())
        ]
        out.error(
            ", ".join(sorted(files)),
            f"owner company {owner!r} has different parents in different SDK files "
            f"({'; '.join(parts)}); give every file the same parent and ultimate_parent facts",
        )


def _entity_ids(sdks: dict[str, tuple[str, dict[str, Any]]]) -> set[str]:
    """Every entity_id an SDK file's facts use."""
    out: set[str] = set()
    for _, data in sdks.values():
        facts = data.get("facts")
        if isinstance(facts, list):
            out |= {f["entity_id"] for f in facts if isinstance(f, dict)
                    and isinstance(f.get("entity_id"), str)}  # fmt: skip
    return out


def _text_list(
    file: str, where: str, table: dict[str, Any], key: str, out: _Collector
) -> list[str]:
    """An optional list of distinct non-empty strings."""
    if key not in table:
        return []
    value = table[key]
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(v, str) and v.strip() for v in value)
        or len(set(value)) != len(value)
    ):
        out.error(file, f"{where}: '{key}' must be a non-empty list of distinct strings")
        return []
    return value


def _not_after(
    file: str, where: str, table: dict[str, Any], key: str, out: _Collector
) -> date | None:
    """An optional date that is not after `retrieved` (the source cannot describe a later day)."""
    if key not in table:
        return None
    value = out.day(file, where, table, key)
    retrieved = table.get("retrieved")
    if value is not None and isinstance(retrieved, date) and value > retrieved:
        out.error(file, f"{where}: '{key}' {value} is after 'retrieved' {retrieved}")
    return value


def _party_list_tables(
    file: str, data: dict[str, Any], out: _Collector
) -> dict[str, ListAuthority | None]:
    """Checks the [[list]] tables and returns each list id with its authority."""
    lists: dict[str, ListAuthority | None] = {}
    for entry in _tables(file, "list", data.get("list"), out):
        list_id = out.text(file, "list", entry, "id") or "?"
        where = f"list {list_id}"
        out.unknown_keys(file, where, entry, _PARTY_LIST_KEYS)
        if list_id != "?" and not _ID.match(list_id):
            out.error(file, f"{where}: id must be lower case letters, digits and _")
        if list_id in lists:
            out.error(file, f"{where}: duplicate id")
        for key in ("name", "short_name", "legal_basis", "about"):
            out.text(file, where, entry, key)
        if "note" in entry:
            out.text(file, where, entry, "note")
        out.url(file, where, entry, "source_url")
        out.choice(file, where, entry, "source_type", {t.value for t in SourceType})
        out.retrieved(file, where, entry)
        _not_after(file, where, entry, "as_of", out)
        authority = out.choice(file, where, entry, "authority", {a.value for a in ListAuthority})
        lists[list_id] = ListAuthority(authority) if authority else None
    return lists


def _citation(
    file: str, where: str, citation: dict[str, Any], retrieved: object, out: _Collector
) -> str | None:
    """Checks one [[entry.citation]] and returns its kind."""
    out.unknown_keys(file, where, citation, _CITATION_KEYS)
    kind = out.choice(file, where, citation, "kind", {k.value for k in CitationKind})
    cite = out.text(file, where, citation, "cite")
    out.url(file, where, citation, "url")
    published = out.day(file, where, citation, "date")
    if published is not None and isinstance(retrieved, date) and published > retrieved:
        out.error(file, f"{where}: 'date' {published} is after 'retrieved' {retrieved}")
    if kind == CitationKind.FEDERAL_REGISTER:
        if cite is not None and not _FR_CITE.match(cite):
            out.error(file, f"{where}: 'cite' {cite!r} must look like '84 FR 22961'")
        document = out.text(file, where, citation, "document")
        if document is not None and not _FR_DOCUMENT.match(document):
            out.error(
                file, f"{where}: 'document' {document!r} must be an FR doc number (2019-10616)"
            )
        host = urlparse(str(citation.get("url", ""))).netloc
        if host and not host.endswith(("federalregister.gov", "govinfo.gov")):
            out.error(
                file,
                f"{where}: a Federal Register citation must link to federalregister.gov or "
                "govinfo.gov",
            )
    elif kind == CitationKind.FCC_PUBLIC_NOTICE:
        if cite is not None and not _FCC_CITE.match(cite):
            out.error(file, f"{where}: 'cite' {cite!r} must look like 'DA 26-870'")
        if "document" in citation:
            out.error(file, f"{where}: 'document' is only for Federal Register citations")
    return kind


def _party_entry(
    file: str, entry: dict[str, Any], lists: dict[str, ListAuthority | None], out: _Collector
) -> str | None:
    """Checks one [[entry]] and returns its id."""
    entry_id = out.text(file, "entry", entry, "id")
    where = f"entry {entry_id or '?'}"
    out.unknown_keys(file, where, entry, _ENTRY_KEYS)
    if entry_id is not None and not _ID.match(entry_id):
        out.error(file, f"{where}: id must be lower case letters, digits and _")
    out.text(file, where, entry, "listed_name")
    out.url(file, where, entry, "source_url")
    out.retrieved(file, where, entry)
    _not_after(file, where, entry, "as_of", out)
    _not_after(file, where, entry, "listed_on", out)
    for key in ("aliases", "addresses", "identifiers", "group"):
        _text_list(file, where, entry, key, out)
    for key in ("listed_under", "company_response", "note"):
        if key in entry:
            out.text(file, where, entry, key)
    named = entry.get("lists")
    if not isinstance(named, list) or not named or len(set(map(str, named))) != len(named):
        out.error(file, f"{where}: 'lists' must be a non-empty list of distinct list ids")
        named = []
    authorities = set()
    for list_id in named:
        if list_id not in lists:
            out.error(file, f"{where}: list {list_id!r} is not defined in [[list]]")
        elif lists[list_id] is not None:
            authorities.add(lists[list_id])
    if len(authorities) > 1:
        out.error(file, f"{where}: names lists of different publishers; write one entry each")
    authority = next(iter(authorities)) if len(authorities) == 1 else None
    kinds = [
        _citation(file, f"{where} citation[{i}]", c, entry.get("retrieved"), out)
        for i, c in enumerate(_tables(file, "entry.citation", entry.get("citation"), out))
    ]
    needed = CITATION_FOR.get(authority) if authority else None
    if needed is not None and needed.value not in kinds:
        out.error(file, f"{where}: a {authority} list entry needs a {needed.value} citation")
    if authority is ListAuthority.OFAC:
        record = out.text(file, where, entry, "record_id")
        if record is not None and not _OFAC_RECORD.match(record):
            out.error(file, f"{where}: 'record_id' must be OFAC's record number (digits)")
        programs = _text_list(file, where, entry, "programs", out)
        if not programs:
            out.error(file, f"{where}: an OFAC entry needs 'programs' (its programme tags)")
        for program in programs:
            if not _OFAC_PROGRAM.match(program):
                out.error(
                    file, f"{where}: programme tag {program!r} must be upper case (RUSSIA-EO14024)"
                )
    elif authority is not None:
        for key in ("record_id", "programs"):
            if key in entry:
                out.error(file, f"{where}: '{key}' is only for OFAC entries")
    return entry_id


# What a link's basis needs the entry to publish: the identifier or address it compares.
BASIS_NEEDS: dict[LinkBasis, str | None] = {
    LinkBasis.IDENTIFIER: "identifiers",
    LinkBasis.NAME_AND_ADDRESS: "addresses",
    LinkBasis.NAME_AND_CITY: "addresses",
    LinkBasis.COMPANY_STATEMENT: None,  # the company's own statement is in the link's sources
    LinkBasis.NAME_AND_GROUP: "group",
    LinkBasis.SAME_NAME_AS_LINKED_ENTRY: None,  # checked against the other links below
}


def _same_name(a: object, b: object) -> bool:
    return (
        isinstance(a, str)
        and isinstance(b, str)
        and " ".join(a.split()).casefold() == (" ".join(b.split()).casefold())
    )


def _check_same_name_links(
    file: str, links: list[dict[str, Any]], entries: dict[str, dict[str, Any]], out: _Collector
) -> None:
    """A `same_name_as_linked_entry` link needs another entry with the same listed name, linked
    to the same companies by an identifier."""
    by_identifier = [
        x
        for x in links
        if x.get("basis") == LinkBasis.IDENTIFIER.value and x.get("entry") in entries
    ]
    for index, link in enumerate(links):
        if link.get("basis") != LinkBasis.SAME_NAME_AS_LINKED_ENTRY.value:
            continue
        entry = entries.get(link.get("entry"))  # type: ignore[arg-type]
        if entry is None:
            continue
        ids = set(link.get("entity_ids") or ())
        if not any(
            other.get("entry") != link.get("entry")
            and ids <= set(other.get("entity_ids") or ())
            and _same_name(entries[other["entry"]].get("listed_name"), entry.get("listed_name"))
            for other in by_identifier
        ):
            out.error(
                file,
                f"link[{index}]: basis 'same_name_as_linked_entry' needs another entry with the "
                "same listed name, linked to the same companies by an identifier",
            )


def _party_links(
    file: str,
    data: dict[str, Any],
    entries: dict[str, dict[str, Any]],
    entity_ids: set[str],
    out: _Collector,
) -> set[str]:
    """Checks the [[link]] tables and returns the ids of the entries they link."""
    linked: set[str] = set()
    seen: set[tuple[str, str]] = set()
    for index, link in enumerate(_tables(file, "link", data.get("link"), out)):
        where = f"link[{index}]"
        out.unknown_keys(file, where, link, _LINK_KEYS)
        entry = out.text(file, where, link, "entry")
        if entry is not None and entry not in entries:
            out.error(file, f"{where}: entry {entry!r} is not defined in [[entry]]")
        elif entry is not None:
            linked.add(entry)
        basis = out.choice(file, where, link, "basis", {b.value for b in LinkBasis})
        if basis and entry in entries:
            needs = BASIS_NEEDS[LinkBasis(basis)]
            if needs is not None and not entries[entry].get(needs):
                out.error(
                    file,
                    f"{where}: basis {basis!r} compares the entry's {needs}, but entry "
                    f"{entry!r} gives none",
                )
        # A link without its own reasons and sources is never allowed: no name matching.
        out.text(file, where, link, "statement")
        urls = link.get("source_urls")
        if not isinstance(urls, list) or not urls:
            out.error(file, f"{where}: 'source_urls' must be a non-empty list of https URLs")
        else:
            for url in urls:
                parsed = urlparse(url) if isinstance(url, str) else None
                if parsed is None or parsed.scheme != "https" or not parsed.netloc:
                    out.error(file, f"{where}: source URL {url!r} must be an https URL")
        out.retrieved(file, where, link)
        ids = link.get("entity_ids")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            out.error(
                file, f"{where}: 'entity_ids' must be a non-empty list of registry entity_ids"
            )
            continue
        for entity in ids:
            if entity not in entity_ids:
                out.error(
                    file,
                    f"{where}: entity_id {entity!r} is not used by any SDK fact; a link must "
                    "point at a company the registry records",
                )
            if entry is not None:
                if (entry, entity) in seen:
                    out.error(file, f"{where}: {entity!r} is linked to {entry!r} twice")
                seen.add((entry, entity))
    _check_same_name_links(
        file, [x for x in data.get("link") or () if isinstance(x, dict)], entries, out
    )
    return linked


def _party_lists(root: Path, entity_ids: set[str], out: _Collector) -> None:
    """Checks us_lists.toml, if there is one."""
    path = root / PARTY_LISTS_FILE
    if not path.is_file():
        return
    data = _read(path, out)
    if data is None:
        return
    file = PARTY_LISTS_FILE
    out.unknown_keys(file, "top level", data, {"list", "entry", "link"})
    lists = _party_list_tables(file, data, out)
    entries: dict[str, dict[str, Any]] = {}
    for entry in _tables(file, "entry", data.get("entry"), out):
        entry_id = _party_entry(file, entry, lists, out)
        if entry_id is None:
            continue
        if entry_id in entries:
            out.error(file, f"entry {entry_id}: duplicate id")
        entries[entry_id] = entry
    linked = _party_links(file, data, entries, entity_ids, out)
    for entry_id in sorted(set(entries) - linked):
        out.error(
            file,
            f"entry {entry_id}: no [[link]] points at it; keep only entries linked to a "
            "registry company",
        )


def validate(root: Path, today: date | None = None, future_dates: bool = True) -> ValidationResult:
    """Checks the registry under `root` (registry.toml, countries.toml, sdks/*.toml and, if
    present, us_lists.toml).

    `future_dates=False` skips the "this date is in the future" errors. Those catch typos when
    the registry is edited (`sdklens registry validate`, CI). When a scan loads the registry
    they would only stop a computer whose clock is behind the day the registry was built."""
    out = _Collector(today or date.today(), future_dates)
    allow = _info(root, out)
    countries = _countries(root, out)
    sdk_dir = root / SDKS_DIR
    paths = sorted(sdk_dir.glob("*.toml")) if sdk_dir.is_dir() else []
    if not paths:
        out.error(SDKS_DIR, "no SDK files")
    seen: dict[str, str] = {}
    parsed: dict[str, tuple[str, dict[str, Any]]] = {}
    for path in paths:
        data = _read(path, out)
        if data is None:
            continue
        sdk_id = _sdk(path, data, countries, out)
        if sdk_id is None:
            continue
        if sdk_id in seen:
            out.error(f"{SDKS_DIR}/{path.name}", f"id {sdk_id!r} is also used by {seen[sdk_id]}")
        else:
            seen[sdk_id] = path.name
            parsed[sdk_id] = (f"{SDKS_DIR}/{path.name}", data)
    _cross_sdk(parsed, allow, out)
    _entity_countries(parsed, out)
    _entity_stakes(parsed, out)
    _entity_parents(parsed, out)
    _party_lists(root, _entity_ids(parsed), out)
    return ValidationResult(tuple(out.issues))
