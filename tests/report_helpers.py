"""Builds synthetic ScanResults for the report tests, from the real registry. No app files."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from functools import cache

from sdklens.core import (
    AgeSignalCheck,
    AppIdentity,
    Confidence,
    DeclaredPrivacy,
    InputKind,
    Permission,
    PrivacyManifest,
    ReportContext,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
    Signal,
    SignalKind,
    data_reach,
    make_finding,
)
from sdklens.registry import Registry, load
from sdklens.registry.schema import Sdk


@cache
def registry() -> Registry:
    return load()


def _evidence(sdk_id: str, confidence: Confidence) -> list[Signal]:
    code = Signal(SignalKind.CLASS_PREFIX, sdk_id, "classes.dex", "3 classes in 1 packages")
    if confidence is Confidence.HIGH:
        # the built app and the project's lock file: two independent sources
        return [code, Signal(SignalKind.LOCKFILE, f"maven:{sdk_id}:x", "gradle.lockfile:1")]
    if confidence is Confidence.LOW:
        return [Signal(SignalKind.STRING, sdk_id, "classes.dex")]
    return [code]


def finding(sdk: Sdk, confidence: Confidence = Confidence.MEDIUM) -> SdkFinding:
    return SdkFinding(make_finding(sdk.id, None, _evidence(sdk.id, confidence)), sdk, None)


def scan_result(
    sdks: Iterable[str | Sdk],
    *,
    confidence: Mapping[str, Confidence] | None = None,
    settings: Mapping[str, SettingStatus] | None = None,
    permissions: Sequence[str] = (),
    manifests: Sequence[DeclaredPrivacy] = (),
    age: Sequence[AgeSignalCheck] = (),
    platform: str = "android",
    queries: Sequence[str] = (),
) -> ScanResult:
    """SDKs by registry id (or as Sdk records); `settings` maps setting keys to the status the
    matcher would give; settings not named get NOT_SET (or NOT_VISIBLE when made in code)."""
    records = [registry().sdk(s) if isinstance(s, str) else s for s in sdks]
    levels = confidence or {}
    found = tuple(finding(r, levels.get(r.id, Confidence.MEDIUM)) for r in records)
    statuses = settings or {}
    results = []
    for r in records:
        for s in r.settings:
            if s.platform != platform:
                continue
            default = (
                SettingStatus.NOT_VISIBLE if s.where.startswith("code") else SettingStatus.NOT_SET
            )
            status = statuses.get(s.key, default)
            value = {SettingStatus.SAFE: s.safe_value, SettingStatus.NOT_SAFE: "true"}.get(status)
            where = "AndroidManifest.xml <application>" if value else None
            results.append(SettingResult(r.id, s, status, value, where))
    perms = tuple(Permission(p, None, "AndroidManifest.xml") for p in permissions)
    return ScanResult(
        identity=AppIdentity(platform, "com.example.app", "1.0", "1", InputKind.APK, ("a.apk",)),
        findings=found,
        unmatched_roots=(),
        unmatched_version_files=(),
        unmatched_native_libs=(),
        permissions=perms,
        data_reach=data_reach(perms, platform),
        settings=tuple(results),
        age_signals=tuple(age),
        queries=tuple(Signal(SignalKind.MANIFEST_QUERY, q, "AndroidManifest.xml") for q in queries),
        unreadable=(),
        notes=(),
        stats=(),
        registry_size=len(registry().sdks),
        privacy_manifests=tuple(manifests),
    )


def tracking_manifest(sdk_id: str, domains: Sequence[str] = ("t.example.com",)) -> DeclaredPrivacy:
    manifest = PrivacyManifest(
        location=f"Frameworks/{sdk_id}.framework/PrivacyInfo.xcprivacy",
        bundle=f"Frameworks/{sdk_id}.framework",
        bundle_name=sdk_id,
        own=False,
        tracking=True,
        tracking_domains=tuple(domains),
    )
    return DeclaredPrivacy(manifest, sdk_id)


def context(
    lists: Sequence[str] = ("doj_28cfr202_601", "padfa"),
    min_confidence: Confidence = Confidence.LOW,
    hidden: Sequence[str] = (),
    us_lists: Sequence[str] | None = None,
) -> ReportContext:
    """`us_lists`: US government list ids to apply; None for every list the registry has."""
    reg = registry()
    party = reg.party_lists if us_lists is None else tuple(reg.party_list(x) for x in us_lists)
    return ReportContext(
        tool_version="test",
        countries=reg.countries,
        country_lists=tuple(reg.country_list(x) for x in lists),
        min_confidence=min_confidence,
        hidden_findings=tuple(hidden),
        party_lists=party,
        party_list_entries=reg.party_list_entries,
        party_list_links=reg.party_list_links,
    )
