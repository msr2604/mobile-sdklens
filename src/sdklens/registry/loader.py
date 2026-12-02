"""Reads the registry files into typed records, after the validator has passed them."""

from __future__ import annotations

import tomllib
from datetime import date
from pathlib import Path
from typing import Any

from sdklens.registry.schema import (
    SIGNAL_FIELDS,
    ControlType,
    Country,
    CountryList,
    Fact,
    FactConfidence,
    FactField,
    LeiStatus,
    Platform,
    Registry,
    Sdk,
    Setting,
    Signals,
    SourceType,
)
from sdklens.registry.validator import COUNTRIES_FILE, SDKS_DIR, ValidationResult, validate


class RegistryError(Exception):
    """The registry has errors and cannot be used."""

    def __init__(self, result: ValidationResult) -> None:
        self.result = result
        lines = "\n".join(str(issue) for issue in result.errors)
        super().__init__(f"the registry has {len(result.errors)} error(s):\n{lines}")


def default_root() -> Path:
    """The registry folder of a source checkout (the repo's `registry/`).

    Phase 0 reads the registry from the checkout; packaging it with the wheel comes later.
    """
    return Path(__file__).resolve().parents[3] / "registry"


def _date(value: object) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _optional_date(value: object) -> date | None:
    return None if value is None else _date(value)


def _fact(f: dict[str, Any]) -> Fact:
    control = f.get("control_type")
    lei_status = f.get("lei_status")
    return Fact(
        field=FactField(f["field"]),
        value=f["value"],
        statement=f["statement"],
        source_url=f["source_url"],
        source_type=SourceType(f["source_type"]),
        retrieved=_date(f["retrieved"]),
        confidence=FactConfidence(f["confidence"]),
        id=f.get("id"),
        scope=f.get("scope"),
        control_type=ControlType(control) if control is not None else None,
        lei_status=LeiStatus(lei_status) if lei_status is not None else None,
        valid_from=_optional_date(f.get("valid_from")),
        valid_to=_optional_date(f.get("valid_to")),
        conflicts_with=tuple(f.get("conflicts_with", ())),
        note=f.get("note"),
    )


def _toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def _sdk(data: dict[str, Any]) -> Sdk:
    raw_signals = data["signals"]
    signals = Signals(**{key: tuple(raw_signals.get(key, ())) for key in SIGNAL_FIELDS})
    settings = tuple(
        Setting(
            name=s["name"],
            platform=Platform(s["platform"]),
            where=s["where"],
            key=s["key"],
            safe_value=s["safe_value"],
            doc_url=s["doc_url"],
        )
        for s in data.get("settings", ())
    )
    facts = tuple(_fact(f) for f in data.get("facts", ()))
    return Sdk(
        id=data["id"],
        name=data["name"],
        category=data["category"],
        platforms=tuple(Platform(p) for p in data["platforms"]),
        signals=signals,
        settings=settings,
        facts=facts,
        owner_unknown=data.get("owner_unknown", False),
    )


def load(root: Path | None = None, today: date | None = None) -> Registry:
    """The registry under `root`. Raises RegistryError if the validator finds errors."""
    root = root or default_root()
    result = validate(root, today)
    if not result.ok:
        raise RegistryError(result)
    countries_data = _toml(root / COUNTRIES_FILE)
    countries = tuple(Country(c["code"], c["name"]) for c in countries_data.get("country", ()))
    lists = tuple(
        CountryList(
            id=entry["id"],
            name=entry["name"],
            countries=tuple(entry["countries"]),
            note=entry["note"],
            citation=entry["citation"],
            source_url=entry["source_url"],
            source_type=SourceType(entry["source_type"]),
            retrieved=_date(entry["retrieved"]),
            confidence=FactConfidence(entry["confidence"]),
        )
        for entry in countries_data["list"]
    )
    sdks = tuple(_sdk(_toml(path)) for path in sorted((root / SDKS_DIR).glob("*.toml")))
    return Registry(sdks=sdks, countries=countries, country_lists=lists)
