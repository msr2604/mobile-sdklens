"""The matcher: compares what a platform module saw (AppSignals) with the registry, and builds
the scan result every output and report reads.

Package names match on package boundaries (`com.facebook.ads` matches `com.facebook.ads.x` but
not `com.facebook.adsx`), and each package goes to the most specific registry prefix only. The
naming rules live in sdklens.core.android and sdklens.core.ios, the registry index in
sdklens.core.index, settings in sdklens.core.settings, age signals in sdklens.core.age and the
result types in sdklens.core.result.
"""

from __future__ import annotations

import dataclasses
from collections import defaultdict
from collections.abc import Iterable, Sequence

from sdklens.core.age import age_checks
from sdklens.core.android import (
    is_platform_version_file,
    maven_version_files,
    package_evidence,
    unmatched_roots,
)
from sdklens.core.app import AppSignals
from sdklens.core.confidence import STRONG_KINDS, make_finding, set_up_only
from sdklens.core.data_reach import APP_LEVEL_NOTE, IOS_NOTE, data_reach, declared_reach
from sdklens.core.evidence import Confidence, Signal, SignalKind
from sdklens.core.framework import FrameworkSignals, framework_evidence, framework_results
from sdklens.core.index import SignalIndex, build_index
from sdklens.core.ios import (
    bundle_owner,
    foreign_frameworks,
    generic_named,
    loose_class_match,
    objc_evidence,
    own_bundles,
    unmatched_bundles,
    vendor_confirmed,
)
from sdklens.core.packages import MAVEN
from sdklens.core.privacy import attribute
from sdklens.core.result import AdNetworkClue, DeclaredPrivacy, ScanResult, SdkFinding
from sdklens.core.settings import settings
from sdklens.registry.schema import Platform, Registry, Sdk


def signal_owner(index: SignalIndex, signal: Signal) -> str | None:
    """The SDK a non-code signal points to, if any."""
    kind, value = signal.kind, signal.value
    if kind is SignalKind.FRAMEWORK_BUNDLE:
        return bundle_owner(index, value)
    if kind in (SignalKind.LINKED_LIBRARY, SignalKind.SWIFT_MODULE):
        return index.ios_frameworks.get(value)
    if kind is SignalKind.ENTITLEMENT:
        return None
    if kind is SignalKind.PLIST_KEY:
        return index.plist_keys.get(value)
    if kind is SignalKind.TRACKING_DOMAIN:
        return index.tracking_domain_owner(value)
    if kind in (SignalKind.URL_SCHEME, SignalKind.QUERY_SCHEME):
        return index.scheme_owner(value, kind is SignalKind.QUERY_SCHEME)
    if kind is SignalKind.SKADNETWORK_ID:
        return index.skadnetwork_ids.get(value.strip().casefold())
    if kind is SignalKind.NATIVE_LIB:
        return index.native_libs.get(value)
    if kind is SignalKind.VERSION_FILE:
        return index.version_files.get(value)
    if kind is SignalKind.MAVEN_ARTIFACT:
        return index.packages.owner(MAVEN, value)
    if kind is SignalKind.MANIFEST_QUERY:
        # <queries> names another app (its package id) or a provider the app wants to see, not
        # code in this app: only a name the registry lists as such, never a Java package prefix.
        return index.manifest.get(value)
    if kind in (
        SignalKind.MANIFEST_COMPONENT,
        SignalKind.DECLARED_COMPONENT,
        SignalKind.META_DATA,
    ):
        if value in index.manifest:
            return index.manifest[value]
        if kind is SignalKind.META_DATA and value in index.setting_keys:
            return index.setting_keys[value]
        # Firebase-style discovery entries name a class after a colon:
        # "com.google.firebase.components:com.example.sdk.Registrar".
        for name in (value.rpartition(":")[2], value) if ":" in value else (value,):
            found = index.by_prefix(name)
            if found:
                return found[1]
    return None


def _version(
    index: SignalIndex, evidence: Iterable[Signal], sdk: Sdk
) -> tuple[str | None, str | None]:
    """The version from the SDK's version files: files the registry names first, then files
    named after its Maven artifacts, each in the registry's order. An SDK can span several
    artifacts with their own version numbers; the one listed first is its core artifact, so
    the version does not depend on the order the files were read in. On iOS, from the
    Info.plist of the SDK's own framework that the registry lists first (its core framework)."""
    signals = list(evidence)
    files = [s for s in signals if s.kind is SignalKind.VERSION_FILE and s.detail]
    if files:
        listed = (
            *sdk.signals.android_version_files,
            *maven_version_files(index.packages.names(sdk.id)),
        )
        rank = {name: i for i, name in reversed(list(enumerate(listed)))}
        files.sort(key=lambda s: rank.get(s.value, len(rank)))
        return files[0].detail, files[0].location
    order = {name: i for i, name in enumerate(sdk.signals.ios_frameworks)}
    stated = [
        s
        for s in signals
        if s.version and s.kind is SignalKind.FRAMEWORK_BUNDLE and s.value in order
    ]
    stated.sort(key=lambda s: order[s.value])
    if stated:
        return stated[0].version, f"{stated[0].location}/Info.plist"
    return None, None


def _is_setting_key_only(index: SignalIndex, signal: Signal) -> bool:
    """True when a signal is one of an SDK's settings keys and the registry does not list it
    as a sign of the SDK. A key spelled under the SDK's package prefix (`io.sentry.auto-init`)
    is still only a setting the app wrote."""
    return (
        signal.kind is SignalKind.META_DATA
        and signal.value in index.setting_keys
        and signal.value not in index.manifest
    )


_NAMED_KINDS = (SignalKind.FRAMEWORK_BUNDLE, SignalKind.LINKED_LIBRARY, SignalKind.SWIFT_MODULE)


def match(
    app: AppSignals, registry: Registry, frameworks: Sequence[FrameworkSignals] = ()
) -> ScanResult:
    platform = app.identity.platform
    index = build_index(registry, platform)
    evidence, matched_packages = package_evidence(index, app.packages)
    for objc_owner, objc_signals in objc_evidence(index, app.objc_classes).items():
        evidence[objc_owner].extend(objc_signals)
    owners: dict[Signal, str] = {}
    for signal in app.signals:
        sdk_id = signal_owner(index, signal)
        if sdk_id is not None:
            owners[signal] = sdk_id
    # A framework whose bundle id is not the vendor's is someone else's module of that name.
    foreign = foreign_frameworks(owners, registry)
    used: set[Signal] = set()
    skadnetwork: dict[str, list[Signal]] = defaultdict(list)
    for signal, sdk_id in owners.items():
        if signal.kind in _NAMED_KINDS and signal.value in foreign:
            continue
        if signal.kind is SignalKind.SKADNETWORK_ID:
            # Often listed for a mediation partner's networks: never a finding on its own.
            skadnetwork[sdk_id].append(signal)
            continue
        evidence[sdk_id].append(signal)
        used.add(signal)
    # Set-up clues alone do not show the native SDK is there.
    native_ids = {
        sdk_id for sdk_id, signals in evidence.items() if signals and not set_up_only(signals)
    }
    for fw_owner, fw_signals in framework_evidence(frameworks, registry).items():
        evidence[fw_owner].extend(fw_signals)

    findings: list[SdkFinding] = []
    for sdk_id in sorted(evidence):
        signals = evidence[sdk_id]
        if all(_is_setting_key_only(index, s) for s in signals):
            # A settings key on its own (often one that turns the SDK off) is not proof the
            # SDK is in the build: build tools can remove the SDK and leave its manifest keys.
            continue
        sdk = registry.sdk(sdk_id)
        version, source = _version(index, signals, sdk)
        finding = make_finding(sdk_id, version, signals, own_bundles(sdk))
        strong = [s for s in signals if s.kind in STRONG_KINDS]
        named = all(s.kind in _NAMED_KINDS and generic_named(s, sdk) for s in strong)
        if strong and named and not any(vendor_confirmed(s, sdk) for s in strong):
            # Only a common-word framework name that no vendor bundle id confirms.
            finding = dataclasses.replace(finding, confidence=Confidence.LOW)
        if strong and all(loose_class_match(s) for s in strong):
            # Only class names under a short or word-like prefix: the app's own classes can
            # start the same way (GADGETController, SentryModeView), in however many binaries.
            finding = dataclasses.replace(finding, confidence=Confidence.LOW)
        findings.append(SdkFinding(finding, sdk, source))

    # An age-signal API counts as used only on strong evidence (MEDIUM or HIGH), not on a hint.
    found_ids = {f.sdk_id for f in findings if f.confidence in (Confidence.MEDIUM, Confidence.HIGH)}
    by_code = {f.sdk_id for f in findings if not f.set_up_only}
    ad_networks = tuple(
        AdNetworkClue(registry.sdk(sdk_id), tuple(skadnetwork[sdk_id]), sdk_id in by_code)
        for sdk_id in sorted(skadnetwork)
    )
    declared = tuple(DeclaredPrivacy(m, attribute(index, m)) for m in app.privacy_manifests)
    reach = data_reach(app.permissions, platform) + tuple(
        r for d in declared for r in declared_reach(d.manifest, d.attributed_to)
    )
    unmatched_files = tuple(
        s
        for s in app.signals
        if s.kind is SignalKind.VERSION_FILE
        and s not in used
        and not is_platform_version_file(s.value)
    )
    return ScanResult(
        identity=app.identity,
        findings=tuple(findings),
        unmatched_roots=unmatched_roots(app.packages, matched_packages, app.own_namespaces),
        unmatched_version_files=unmatched_files,
        unmatched_native_libs=tuple(
            s for s in app.signals if s.kind is SignalKind.NATIVE_LIB and s not in used
        ),
        permissions=app.permissions,
        data_reach=reach,
        settings=settings(findings, app.meta_data, platform),
        age_signals=age_checks(platform, registry, found_ids, app.signals),
        queries=tuple(s for s in app.signals if s.kind is SignalKind.MANIFEST_QUERY),
        unreadable=app.unreadable + tuple(u for f in frameworks for u in f.unreadable),
        notes=app.notes + tuple(n for f in frameworks for n in f.notes),
        stats=app.stats,
        registry_size=len(registry.sdks),
        own_namespaces=app.own_namespaces,
        data_reach_note=IOS_NOTE if platform == Platform.IOS else APP_LEVEL_NOTE,
        privacy_manifests=declared,
        entitlements=tuple(s for s in app.signals if s.kind is SignalKind.ENTITLEMENT),
        unmatched_bundles=unmatched_bundles(app, used),
        frameworks=framework_results(frameworks, registry, native_ids),
        ad_networks=ad_networks,
    )
