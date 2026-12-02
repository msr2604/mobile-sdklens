"""core.compare: source dependencies matched with the registry and compared with a scan."""

from __future__ import annotations

import dataclasses

from sdklens.core import (
    AppIdentity,
    AppSignals,
    CodePackage,
    Confidence,
    Finding,
    InputKind,
    SettingStatus,
    SignalKind,
    match,
)
from sdklens.core.compare import code_queries, combine, match_source, source_only
from sdklens.core.source import (
    CodeHit,
    Dependency,
    Ecosystem,
    Presence,
    Scope,
    SourceSignals,
)
from sdklens.registry.schema import Platform, Registry, Sdk, Setting, Signals


def _sdk(sdk_id: str, packages: tuple[str, ...], lockfile: tuple[str, ...], **kw: object) -> Sdk:
    return Sdk(
        id=sdk_id,
        name=sdk_id.title(),
        category="ads",
        platforms=(Platform.ANDROID, Platform.IOS),
        signals=Signals(android_packages=packages, lockfile_names=lockfile),
        settings=kw.get("settings", ()),  # type: ignore[arg-type]
        facts=(),
        owner_unknown=True,
    )


ADS_SETTING = Setting(
    name="Child-directed tag",
    platform=Platform.ANDROID,
    where="code: RequestConfiguration.Builder.setTagForChildDirectedTreatment()",
    key="setTagForChildDirectedTreatment",
    safe_value="TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE",
    doc_url="https://example.com/docs",
)

REGISTRY = Registry(
    sdks=(
        _sdk(
            "ads",
            ("com.google.android.gms.ads",),
            ("maven:com.google.android.gms:play-services-ads", "pub:google_mobile_ads"),
            settings=(ADS_SETTING,),
        ),
        _sdk("sentry", ("io.sentry",), ("maven:io.sentry:sentry-android", "pod:Sentry")),
        _sdk("revenuecat", ("com.revenuecat",), ("maven:com.revenuecat.purchases:*",)),
        _sdk("glean", ("mozilla.telemetry.glean",), ("spm:glean-swift",)),
        _sdk("acra", ("org.acra",), ("maven:ch.acra:acra-core",)),
        _sdk("firebase", ("com.google.firebase.analytics",), ("npm:@react-native-firebase/app",)),
    ),
    countries=(),
    country_lists=(),
)


def dep(
    ecosystem: Ecosystem,
    name: str,
    version: str | None = None,
    scope: Scope = Scope.RUNTIME,
    locked: bool = False,
    platform: str | None = "android",
    **kw: object,
) -> Dependency:
    return Dependency(
        ecosystem,
        name,
        version,
        "build.gradle:1",
        "build file",
        scope,
        locked=locked,
        platform=platform,
        **kw,  # type: ignore[arg-type]
    )


def _app(*packages: str) -> AppSignals:
    return AppSignals(
        identity=AppIdentity("android", "com.example", "1.0", "1", InputKind.APK, ("a.apk",)),
        packages=tuple(CodePackage(p, 10, ("classes.dex",)) for p in packages),
    )


def test_matching_rules() -> None:
    signals = SourceSignals(
        root="p",
        dependencies=(
            dep(Ecosystem.MAVEN, "com.google.android.gms:play-services-ads", "23.0.0"),
            dep(Ecosystem.MAVEN, "com.google.android.gms:play-services-ads-lite", "23.0.0"),
            dep(Ecosystem.MAVEN, "com.revenuecat.purchases:purchases-kmp-core", "1.0"),
            dep(Ecosystem.POD, "Sentry/HybridSDK", "8.0.0", platform="ios"),
            dep(Ecosystem.SPM, "Glean-Swift", "60.0.0", platform="ios"),
            dep(Ecosystem.CARTHAGE, "getsentry/sentry-cocoa", platform="ios"),
            dep(Ecosystem.NPM, "@react-native-firebase/app", "20.0.0", platform=None),
            dep(Ecosystem.NPM, "@react-native-firebase/app-x", platform=None),
        ),
    )
    found = {s.sdk_id: s for s in match_source(signals, REGISTRY).sdks}
    assert set(found) == {"ads", "revenuecat", "sentry", "glean", "firebase"}
    assert len(found["ads"].dependencies) == 1  # exact artifact, not a prefix
    assert found["sentry"].platforms == ("ios",)
    assert found["firebase"].platforms == ("android", "ios")


def test_lock_version_wins_and_hints() -> None:
    signals = SourceSignals(
        root="p",
        dependencies=(
            dep(Ecosystem.MAVEN, "io.sentry:sentry-android", "7.0.0"),
            dep(Ecosystem.MAVEN, "io.sentry:sentry-android", "7.1.0", Scope.TRANSITIVE, True),
            dep(Ecosystem.MAVEN, "ch.acra:acra-core", "5.0", flavor="fdroid"),
            dep(Ecosystem.MAVEN, "com.google.android.gms:play-services-ads", "1", Scope.TEST),
        ),
    )
    found = {s.sdk_id: s for s in match_source(signals, REGISTRY).sdks}
    assert found["sentry"].version == "7.1.0"
    assert {e.kind for e in found["sentry"].evidence} == {
        SignalKind.LOCKFILE,
        SignalKind.DECLARED_DEPENDENCY,
    }
    assert "flavour" in found["acra"].hints[0]
    assert not found["ads"].ships and "test dependency" in found["ads"].hints[0]


def test_combine_compares_and_boosts_confidence() -> None:
    scan = match(_app("io.sentry.android", "org.acra.config"), REGISTRY)
    assert {f.sdk_id: f.confidence for f in scan.findings} == {
        "acra": Confidence.MEDIUM,
        "sentry": Confidence.MEDIUM,
    }
    signals = SourceSignals(
        root="p",
        dependencies=(
            dep(Ecosystem.MAVEN, "io.sentry:sentry-android", "7.1.0", Scope.TRANSITIVE, True),
            dep(Ecosystem.MAVEN, "com.google.android.gms:play-services-ads", "23.0.0"),
            dep(Ecosystem.MAVEN, "com.revenuecat.purchases:purchases-kmp-core", platform="ios"),
        ),
        vendored=("libs/x.aar",),
    )
    result = combine(scan, match_source(signals, REGISTRY))
    findings = {f.sdk_id: f for f in result.findings}
    assert findings["sentry"].confidence is Confidence.HIGH  # app + lock file
    assert findings["sentry"].version == "7.1.0"  # the app had none
    assert findings["acra"].confidence is Confidence.MEDIUM
    comparison = result.comparison
    assert comparison is not None
    by = {c.sdk_id: c for c in comparison.sdks}
    assert by["sentry"].presence is Presence.BOTH
    assert by["acra"].presence is Presence.ONLY_IN_BUILD
    assert any("x.aar" in h for h in by["acra"].hints)
    assert by["ads"].presence is Presence.ONLY_IN_SOURCE and by["ads"].source_ships
    assert by["revenuecat"].presence is Presence.ONLY_IN_SOURCE
    assert by["revenuecat"].source_ships is False
    assert "only for ios" in by["revenuecat"].hints[0]
    # Expected-to-ship differences come first among the source-only ones.
    only = [c.sdk_id for c in comparison.where(Presence.ONLY_IN_SOURCE)]
    assert only == ["ads", "revenuecat"]
    assert result.source is not None and "--source" in result.limits


def test_version_mismatch() -> None:
    scan = match(_app("io.sentry.android"), REGISTRY)
    item = scan.findings[0]
    with_version = Finding(item.sdk_id, "v7.0.0", item.evidence, item.confidence)
    scan = dataclasses.replace(scan, findings=(dataclasses.replace(item, finding=with_version),))
    signals = SourceSignals(
        root="p",
        dependencies=(dep(Ecosystem.MAVEN, "io.sentry:sentry-android", "7.1.0", locked=True),),
    )
    comparison = combine(scan, match_source(signals, REGISTRY)).comparison
    assert comparison is not None
    assert [c.sdk_id for c in comparison.version_mismatches] == ["sentry"]


def test_code_settings_in_combined_and_source_only_results() -> None:
    queries = code_queries(REGISTRY)
    assert [(q.sdk_id, q.key) for q in queries] == [("ads", "setTagForChildDirectedTreatment")]
    assert "com.google.android.gms.ads" in queries[0].anchors
    assert "google_mobile_ads" in queries[0].anchors
    hit = CodeHit("ads", "setTagForChildDirectedTreatment", "App.kt:10", "TAG_TRUE")
    signals = SourceSignals(
        root="p",
        dependencies=(dep(Ecosystem.MAVEN, "com.google.android.gms:play-services-ads"),),
        code_hits=(hit, hit),
        platform="android",
    )
    declared = match_source(signals, REGISTRY)
    scan = match(_app("com.google.android.gms.ads.internal"), REGISTRY)
    assert scan.settings[0].status is SettingStatus.NOT_VISIBLE
    setting = combine(scan, declared).settings[0]
    assert setting.status is SettingStatus.IN_SOURCE
    assert setting.value == "TAG_TRUE"
    assert setting.location == "App.kt:10 (and 1 more)"
    alone = source_only(declared, REGISTRY)
    assert alone.identity.input_kind is InputKind.SOURCE
    assert alone.identity.app_id == "p"
    assert [f.sdk_id for f in alone.findings] == ["ads"]
    assert alone.findings[0].confidence is Confidence.MEDIUM  # one source only
    assert alone.settings[0].status is SettingStatus.IN_SOURCE
    assert alone.comparison is None


def test_source_only_leaves_out_what_does_not_ship_and_other_platforms() -> None:
    signals = SourceSignals(
        root="p",
        dependencies=(
            dep(Ecosystem.MAVEN, "io.sentry:sentry-android", scope=Scope.TEST),
            dep(Ecosystem.POD, "Sentry", platform="ios"),
            dep(Ecosystem.MAVEN, "ch.acra:acra-core", locked=True),
            dep(Ecosystem.MAVEN, "ch.acra:acra-core"),
        ),
        platform="android",
    )
    alone = source_only(match_source(signals, REGISTRY), REGISTRY)
    assert [f.sdk_id for f in alone.findings] == ["acra"]
    # A lock file and a build file are one source: still MEDIUM.
    assert alone.findings[0].confidence is Confidence.MEDIUM
