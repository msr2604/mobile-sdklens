"""Reads the registry files into typed records, after the validator has passed them."""

from __future__ import annotations

import hashlib
import tomllib
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Any

from sdklens.registry.schema import (
    SIGNAL_FIELDS,
    CitationKind,
    ControlType,
    Country,
    CountryList,
    Fact,
    FactConfidence,
    FactField,
    HolderType,
    Hosting,
    HostingInfo,
    LeiStatus,
    LinkBasis,
    ListAuthority,
    ListCitation,
    PartyList,
    PartyListEntry,
    PartyListLink,
    Platform,
    Registry,
    RegistryInfo,
    Sdk,
    Setting,
    Signals,
    SourceType,
)
from sdklens.registry.validator import (
    COUNTRIES_FILE,
    INFO_FILE,
    PARTY_LISTS_FILE,
    SDKS_DIR,
    Issue,
    Level,
    ValidationResult,
    validate,
)


class RegistryError(Exception):
    """The registry has errors and cannot be used."""

    def __init__(self, result: ValidationResult) -> None:
        self.result = result
        lines = "\n".join(str(issue) for issue in result.errors)
        super().__init__(f"the registry has {len(result.errors)} error(s):\n{lines}")


class RegistryNotFoundError(RegistryError):
    """The registry folder has neither countries.toml nor any SDK file: a wrong path or a broken
    install, not bad data."""

    def __init__(self, root: Path) -> None:
        self.root = root
        issue = Issue(Level.ERROR, str(root), "no registry here")
        self.result = ValidationResult((issue,))
        Exception.__init__(
            self,
            f"sdklens could not find its SDK registry (looked in {root}). "
            "Reinstall sdklens, or pass --registry DIR.",
        )


def default_root() -> Path:
    """The registry data shipped inside the package (sdklens/registry/data).

    A source checkout and an installed wheel read the same files from the same place.
    """
    data = resources.files("sdklens.registry") / "data"
    if not isinstance(data, Path):  # a zipped install; sdklens is not zip-safe
        raise RuntimeError(f"sdklens must be installed unzipped; registry data at {data}")
    return data


def data_files(root: Path) -> list[Path]:
    """Every data file of the registry, in a fixed order: registry.toml, countries.toml,
    us_lists.toml and sdks/*.toml."""
    files = [root / INFO_FILE, root / COUNTRIES_FILE, root / PARTY_LISTS_FILE]
    files = [f for f in files if f.is_file()]
    sdk_dir = root / SDKS_DIR
    if sdk_dir.is_dir():
        files += sorted(sdk_dir.glob("*.toml"))
    return files


def content_hash(root: Path) -> str:
    """A stable hash of the registry's data: sha256 over "<relative path> NUL <sha256 of the file
    with CRLF turned into LF>" lines, in path order. Same files, same hash, on any OS."""
    outer = hashlib.sha256()
    for path in data_files(root):
        inner = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        outer.update(f"{path.relative_to(root).as_posix()}\0{inner}\n".encode())
    return f"sha256:{outer.hexdigest()}"


def _date(value: object) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def _optional_date(value: object) -> date | None:
    return None if value is None else _date(value)


def _optional_float(value: object) -> float | None:
    return None if value is None else float(str(value))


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
        valid_to_approx=f.get("valid_to_approx", False),
        conflicts_with=tuple(f.get("conflicts_with", ())),
        note=f.get("note"),
        as_of=_optional_date(f.get("as_of")),
        entity_id=f.get("entity_id"),
        reviewed_by=tuple(f.get("reviewed_by", ())),
        reviewed=_optional_date(f.get("reviewed")),
        holder=f.get("holder"),
        holder_type=HolderType(f["holder_type"]) if "holder_type" in f else None,
        held=f.get("held"),
        held_id=f.get("held_id"),
        equity_percent=_optional_float(f.get("equity_percent")),
        votes_percent=_optional_float(f.get("votes_percent")),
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
            purpose=s.get("purpose"),
            default_value=s.get("default_value"),
        )
        for s in data.get("settings", ())
    )
    facts = tuple(_fact(f) for f in data.get("facts", ()))
    raw_hosting = data.get("hosting")
    hosting = (
        HostingInfo(
            modes=tuple(Hosting(m) for m in raw_hosting["modes"]),
            statement=raw_hosting["statement"],
            source_url=raw_hosting["source_url"],
            retrieved=_date(raw_hosting["retrieved"]),
        )
        if raw_hosting is not None
        else None
    )
    return Sdk(
        id=data["id"],
        name=data["name"],
        category=data["category"],
        platforms=tuple(Platform(p) for p in data["platforms"]),
        signals=signals,
        settings=settings,
        facts=facts,
        owner_unknown=data.get("owner_unknown", False),
        hosting=hosting,
    )


def _info(root: Path) -> RegistryInfo:
    path = root / INFO_FILE
    data = _toml(path) if path.is_file() else {}
    built = data.get("built")
    return RegistryInfo(
        version=str(data.get("version", "unversioned")),
        built=_optional_date(built),
        content_hash=content_hash(root),
    )


def _party_lists(
    root: Path,
) -> tuple[tuple[PartyList, ...], tuple[PartyListEntry, ...], tuple[PartyListLink, ...]]:
    path = root / PARTY_LISTS_FILE
    if not path.is_file():
        return (), (), ()
    data = _toml(path)
    lists = tuple(
        PartyList(
            id=x["id"],
            name=x["name"],
            short_name=x["short_name"],
            authority=ListAuthority(x["authority"]),
            legal_basis=x["legal_basis"],
            about=x["about"],
            source_url=x["source_url"],
            source_type=SourceType(x["source_type"]),
            retrieved=_date(x["retrieved"]),
            as_of=_optional_date(x.get("as_of")),
            note=x.get("note"),
        )
        for x in data.get("list", ())
    )
    entries = tuple(
        PartyListEntry(
            id=x["id"],
            lists=tuple(x["lists"]),
            listed_name=x["listed_name"],
            source_url=x["source_url"],
            retrieved=_date(x["retrieved"]),
            aliases=tuple(x.get("aliases", ())),
            addresses=tuple(x.get("addresses", ())),
            identifiers=tuple(x.get("identifiers", ())),
            group=tuple(x.get("group", ())),
            company_response=x.get("company_response"),
            listed_under=x.get("listed_under"),
            citations=tuple(
                ListCitation(
                    kind=CitationKind(c["kind"]),
                    cite=c["cite"],
                    published=_date(c["date"]),
                    url=c["url"],
                    document=c.get("document"),
                )
                for c in x.get("citation", ())
            ),
            record_id=x.get("record_id"),
            programs=tuple(x.get("programs", ())),
            listed_on=_optional_date(x.get("listed_on")),
            as_of=_optional_date(x.get("as_of")),
            note=x.get("note"),
        )
        for x in data.get("entry", ())
    )
    links = tuple(
        PartyListLink(
            entry=x["entry"],
            entity_ids=tuple(x["entity_ids"]),
            basis=LinkBasis(x["basis"]),
            statement=x["statement"],
            source_urls=tuple(x["source_urls"]),
            retrieved=_date(x["retrieved"]),
        )
        for x in data.get("link", ())
    )
    return lists, entries, links


def load(root: Path | None = None, today: date | None = None) -> Registry:
    """The registry under `root` (default: the packaged data). Raises RegistryNotFoundError when
    there is no registry there, and RegistryError if the validator finds errors."""
    root = root or default_root()
    if not (root / COUNTRIES_FILE).is_file() and not (root / SDKS_DIR).is_dir():
        raise RegistryNotFoundError(root)
    result = validate(root, today, future_dates=False)  # a slow clock must not stop a scan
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
    party_lists, entries, links = _party_lists(root)
    return Registry(
        sdks=sdks,
        countries=countries,
        country_lists=lists,
        info=_info(root),
        party_lists=party_lists,
        party_list_entries=entries,
        party_list_links=links,
    )
