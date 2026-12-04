"""Age-signal checks: does the app use its platform's age-signal API? One function for the
scan of a finished app and for a source-only scan, so both list the same APIs for a platform.
The list lives in data/age_signals.toml."""

from __future__ import annotations

import tomllib
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from functools import cache
from importlib import resources

from sdklens.core.evidence import Signal, SignalKind
from sdklens.core.result import PLATFORM_UNKNOWN, AgeSignalCheck
from sdklens.registry.schema import Registry


@dataclass(frozen=True, slots=True)
class PlatformAgeApi:
    """An age-signal API that is part of the operating system rather than a library the app
    bundles, so it is not a registry SDK. Seen through the system library the app links or the
    entitlement it is signed with."""

    id: str
    name: str
    platform: str
    libraries: tuple[str, ...]  # LINKED_LIBRARY values (framework names)
    entitlements: tuple[str, ...]  # ENTITLEMENT keys
    doc_url: str


@dataclass(frozen=True, slots=True)
class AgeData:
    sdk_ids: tuple[str, ...]
    platform_apis: tuple[PlatformAgeApi, ...]


@cache
def age_data() -> AgeData:
    text = resources.files("sdklens.core").joinpath("data/age_signals.toml").read_text("utf-8")
    data = tomllib.loads(text)
    return AgeData(
        tuple(str(s["id"]) for s in data.get("sdk", ())),
        tuple(
            PlatformAgeApi(
                id=a["id"],
                name=a["name"],
                platform=a["platform"],
                libraries=tuple(a.get("libraries", ())),
                entitlements=tuple(a.get("entitlements", ())),
                doc_url=a["doc_url"],
            )
            for a in data.get("platform_api", ())
        ),
    )


def age_checks(
    platform: str, registry: Registry, found_ids: Collection[str], signals: Iterable[Signal] = ()
) -> tuple[AgeSignalCheck, ...]:
    """The age-signal APIs of `platform` and whether the app uses each: registry SDKs by the
    findings (`found_ids`: the SDKs found with MEDIUM or HIGH confidence; a `possible` finding
    is a hint, not use of the API), operating-system APIs by the app's linked libraries and
    entitlements (`signals`; a source-only scan has none, so they are not found). For an
    unknown platform, the registry SDKs of every platform are listed and no system API."""
    data = age_data()
    known = {s.id: s for s in registry.sdks}
    checks: list[AgeSignalCheck] = []
    for sdk_id in data.sdk_ids:
        sdk = known.get(sdk_id)
        if sdk is None:
            continue
        if platform != PLATFORM_UNKNOWN and platform not in sdk.platforms:
            continue
        checks.append(AgeSignalCheck(sdk_id, sdk.name, sdk_id in found_ids))
    seen = tuple(signals)
    for api in data.platform_apis:
        if api.platform != platform:
            continue
        evidence = tuple(
            s
            for s in seen
            if (s.kind is SignalKind.LINKED_LIBRARY and s.value in api.libraries)
            or (
                s.kind is SignalKind.ENTITLEMENT
                and s.value in api.entitlements
                and (s.detail or "").lower() != "false"
            )
        )
        checks.append(AgeSignalCheck(api.id, api.name, bool(evidence), "platform_api", evidence))
    return tuple(checks)
