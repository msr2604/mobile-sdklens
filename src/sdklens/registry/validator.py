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
    ControlType,
    FactConfidence,
    FactField,
    LeiStatus,
    Platform,
    SourceType,
)

STALE_AFTER_DAYS = 365
COUNTRIES_FILE = "countries.toml"
SDKS_DIR = "sdks"

_ID = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")

_SDK_KEYS = {"id", "name", "category", "platforms", "signals", "settings", "facts", "owner_unknown"}
_SETTING_KEYS = {"name", "platform", "where", "key", "safe_value", "doc_url"}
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
    "conflicts_with",
    "note",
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
    def __init__(self, today: date) -> None:
        self.today = today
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
        if field is not None and field != FactField.LEI:
            out.error(file, f"{where}: 'lei_status' is only for lei facts")
    valid_from = out.day(file, where, fact, "valid_from") if "valid_from" in fact else None
    valid_to = out.day(file, where, fact, "valid_to") if "valid_to" in fact else None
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
        for name in signals.get("lockfile_names", []) if total else []:
            if not isinstance(name, str):
                continue
            ecosystem, sep, rest = name.partition(":")
            if not sep or not rest or ecosystem not in LOCKFILE_ECOSYSTEMS:
                out.error(
                    file,
                    f"signals.lockfile_names entry {name!r} must start with one of "
                    f"{sorted(LOCKFILE_ECOSYSTEMS)} and a colon",
                )
            elif "*" in rest and (
                ecosystem != "maven"
                or not rest.endswith(":*")
                or rest.count("*") != 1
                or rest.count(":") != 1
                or "." not in rest
            ):
                out.error(
                    file,
                    f"signals.lockfile_names entry {name!r}: `*` is only allowed as a whole "
                    "Maven artifact, to name every artifact of a group (maven:com.vendor:*)",
                )

    for index, setting in enumerate(_tables(file, "settings", data.get("settings"), out)):
        where = f"settings[{index}]"
        out.unknown_keys(file, where, setting, _SETTING_KEYS)
        for key in ("name", "where", "key", "safe_value"):
            out.text(file, where, setting, key)
        out.choice(file, where, setting, "platform", allowed_platforms)
        out.url(file, where, setting, "doc_url")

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
        if field == FactField.OWNER:
            has_owner = True
        if (
            field in {f.value for f in COUNTRY_FIELDS}
            and value is not None
            and (value not in countries)
        ):
            out.error(file, f"{where}: country {value!r} is not defined in {COUNTRIES_FILE}")

    owner_unknown = data.get("owner_unknown", False)
    if not isinstance(owner_unknown, bool):
        out.error(file, "'owner_unknown' must be true or false")
    elif owner_unknown and has_owner:
        out.error(file, "has an owner fact and owner_unknown = true; keep one")
    elif not owner_unknown and not has_owner:
        out.error(file, "needs an owner fact, or owner_unknown = true")
    return sdk_id


def validate(root: Path, today: date | None = None) -> ValidationResult:
    """Checks the registry under `root` (countries.toml and sdks/*.toml)."""
    out = _Collector(today or date.today())
    countries = _countries(root, out)
    sdk_dir = root / SDKS_DIR
    paths = sorted(sdk_dir.glob("*.toml")) if sdk_dir.is_dir() else []
    if not paths:
        out.error(SDKS_DIR, "no SDK files")
    seen: dict[str, str] = {}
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
    return ValidationResult(tuple(out.issues))
