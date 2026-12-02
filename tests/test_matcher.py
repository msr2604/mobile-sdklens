from __future__ import annotations

from sdklens.core import (
    REFERENCE,
    AppIdentity,
    AppSignals,
    CodePackage,
    Confidence,
    InputKind,
    MetaData,
    ObjcClass,
    Permission,
    SettingStatus,
    Signal,
    SignalKind,
    match,
)
from sdklens.core.android import maven_version_files
from sdklens.core.data_reach import APP, categories, data_reach
from sdklens.core.namespaces import is_platform, is_under, looks_obfuscated, root_of
from sdklens.core.packages import package_names
from sdklens.registry import load
from sdklens.registry.schema import Platform, Registry, Sdk, Setting, Signals

K = SignalKind


def sdk(
    sdk_id: str,
    packages: tuple[str, ...] = (),
    manifest: tuple[str, ...] = (),
    libs: tuple[str, ...] = (),
    version_files: tuple[str, ...] = (),
    lockfile: tuple[str, ...] = (),
    settings: tuple[Setting, ...] = (),
) -> Sdk:
    return Sdk(
        id=sdk_id,
        name=sdk_id.title(),
        category="ads",
        platforms=(Platform.ANDROID,),
        signals=Signals(
            android_packages=packages,
            android_manifest=manifest,
            android_native_libs=libs,
            android_version_files=version_files,
            lockfile_names=lockfile,
        ),
        settings=settings,
        facts=(),
        owner_unknown=True,
    )


def registry(*sdks: Sdk) -> Registry:
    return Registry(sdks=sdks, countries=(), country_lists=())


def app(
    packages: dict[str, int] | None = None,
    signals: tuple[Signal, ...] = (),
    meta: tuple[MetaData, ...] = (),
    permissions: tuple[str, ...] = (),
    own: tuple[str, ...] = (),
) -> AppSignals:
    return AppSignals(
        identity=AppIdentity("android", "com.example.app", "1.0", "1", InputKind.APK, ("a.apk",)),
        signals=signals,
        packages=tuple(CodePackage(n, c, ("classes.dex",)) for n, c in (packages or {}).items()),
        permissions=tuple(Permission(p, None, "AndroidManifest.xml") for p in permissions),
        meta_data=meta,
        own_namespaces=own,
    )


FB = sdk("facebook", packages=("com.facebook.ads",))


def test_package_match_respects_package_boundaries() -> None:
    result = match(app({"com.facebook.adsx": 3, "com.facebook.adsx.util": 1}), registry(FB))
    assert result.findings == ()
    result = match(app({"com.facebook.ads": 2, "com.facebook.ads.internal": 5}), registry(FB))
    (finding,) = result.findings
    assert finding.sdk_id == "facebook"
    (evidence,) = finding.evidence
    assert evidence == Signal(
        K.CLASS_PREFIX, "com.facebook.ads", "classes.dex", "7 classes in 2 packages"
    )
    assert finding.confidence is Confidence.MEDIUM
    assert finding.version is None


def test_most_specific_prefix_wins() -> None:
    general = sdk("gms_ads", packages=("com.google.android.gms.ads",))
    specific = sdk("ad_id", packages=("com.google.android.gms.ads.identifier",))
    result = match(
        app({"com.google.android.gms.ads.identifier": 4, "com.google.android.gms.ads.x": 1}),
        registry(general, specific),
    )
    by_id = {f.sdk_id: f for f in result.findings}
    assert by_id["ad_id"].evidence[0].value == "com.google.android.gms.ads.identifier"
    assert by_id["gms_ads"].evidence[0].detail == "1 classes in 1 packages"
    only_identifier = match(
        app({"com.google.android.gms.ads.identifier": 4}), registry(general, specific)
    )
    assert [f.sdk_id for f in only_identifier.findings] == ["ad_id"]


def test_one_library_seen_five_ways_is_one_source() -> None:
    vendor = sdk(
        "vendor",
        packages=("com.vendor",),
        manifest=("com.vendor.KEY",),
        libs=("libvendor.so",),
        version_files=("META-INF/com.vendor_core.version",),
    )
    signals = (
        Signal(K.MANIFEST_COMPONENT, "com.vendor.push.Service", "AndroidManifest.xml"),
        Signal(K.META_DATA, "com.vendor.KEY", "AndroidManifest.xml <application>", "k"),
        Signal(K.NATIVE_LIB, "libvendor.so", "lib/arm64-v8a/libvendor.so"),
        Signal(K.NATIVE_LIB, "libother.so", "lib/arm64-v8a/libother.so"),
        Signal(K.VERSION_FILE, "META-INF/com.vendor_core.version", "META-INF/x", "9.1"),
        Signal(K.VERSION_FILE, "META-INF/com.squareup_okio.version", "META-INF/y", "3.0"),
        Signal(K.VERSION_FILE, "META-INF/androidx.core_core.version", "META-INF/z", "1.0"),
    )
    result = match(app({"com.vendor": 1}, signals), registry(vendor))
    (finding,) = result.findings
    # Classes, manifest entries, a native library and a version file all come from the one
    # Android library: one independent source, so MEDIUM (PE-02).
    assert finding.confidence is Confidence.MEDIUM
    assert finding.sources == ("android_library",)
    assert finding.version == "9.1" and finding.version_source == "META-INF/x"
    assert {s.kind for s in finding.evidence} == {
        K.CLASS_PREFIX,
        K.MANIFEST_COMPONENT,
        K.META_DATA,
        K.NATIVE_LIB,
        K.VERSION_FILE,
    }
    # Unmatched version files leave out platform libraries (androidx, kotlin...).
    assert [s.value for s in result.unmatched_version_files] == [
        "META-INF/com.squareup_okio.version"
    ]
    assert [s.value for s in result.unmatched_native_libs] == ["libother.so"]


def test_version_files_derived_from_maven_names() -> None:
    fa = sdk(
        "fa",
        packages=("com.google.firebase.analytics",),
        lockfile=("maven:com.google.firebase:firebase-analytics", "pod:FirebaseAnalytics"),
    )
    other = sdk("um", packages=("com.umeng",), lockfile=("maven:com.umeng.umsdk:common",))
    assert maven_version_files(package_names(fa)) == (
        "META-INF/com.google.firebase_firebase-analytics.version",
        "firebase-analytics.properties",
    )
    # Only Google groups ship <artifact>.properties; "common.properties" must not match Umeng.
    assert maven_version_files(package_names(other)) == ("META-INF/com.umeng.umsdk_common.version",)
    signals = (
        Signal(
            K.VERSION_FILE,
            "firebase-analytics.properties",
            "firebase-analytics.properties",
            "22.1.0",
        ),
        Signal(K.VERSION_FILE, "common.properties", "common.properties", "18.11.0"),
    )
    result = match(app(signals=signals), registry(fa, other))
    assert [(f.sdk_id, f.version) for f in result.findings] == [("fa", "22.1.0")]


def test_sdk_index_file_names_the_sdk_by_its_maven_artifact() -> None:
    ph = sdk("ph", packages=("com.posthog",), lockfile=("maven:com.posthog:posthog-android",))
    grp = sdk("rc", lockfile=("maven:com.revenuecat.purchases:*",))
    signals = (
        Signal(K.MAVEN_ARTIFACT, "com.posthog:posthog-android", "META-INF/com/posthog/x", "i"),
        Signal(K.MAVEN_ARTIFACT, "com.revenuecat.purchases:purchases", "META-INF/r", "i"),
        Signal(K.MAVEN_ARTIFACT, "com.unknown:sdk", "META-INF/u", "i"),
    )
    # R8 removed or renamed every class: the SDK Index file still names the SDK.
    result = match(app({"a.b": 40}, signals), registry(ph, grp))
    found = {f.sdk_id: f for f in result.findings}
    assert set(found) == {"ph", "rc"}
    # It is packed in the library's own jar: the same origin as its classes, so MEDIUM.
    assert found["ph"].confidence is Confidence.MEDIUM
    assert found["ph"].sources == ("android_library",)
    assert found["ph"].version is None  # the file has a token, not a version
    both = match(app({"com.posthog": 3}, signals[:1]), registry(ph)).findings[0]
    assert both.sources == ("android_library",)


def test_meta_data_settings() -> None:
    def setting(key: str, safe: str, where: str = "manifest meta-data in <application>") -> Setting:
        return Setting(key, Platform.ANDROID, where, key, safe, "https://example.com/doc")

    vendor = sdk(
        "vendor",
        packages=("com.vendor",),
        settings=(
            setting("com.vendor.AutoLog", "false"),
            setting("com.vendor.AdId", "false"),
            setting("com.vendor.Missing", "false"),
            setting("com.vendor.Res", "false"),
            setting("setChildDirected", "true", "code: Vendor.setChildDirected()"),
            setting("other", "x", "gradle"),
        ),
    )
    meta = (
        MetaData("com.vendor.AutoLog", "FALSE", "AndroidManifest.xml <application>"),
        MetaData("com.vendor.AdId", "true", "AndroidManifest.xml <application>"),
        MetaData("com.vendor.Res", REFERENCE, "AndroidManifest.xml <application>"),
    )
    result = match(app({"com.vendor": 1}, meta=meta), registry(vendor))
    assert [(s.setting.key, s.status, s.value) for s in result.settings] == [
        ("com.vendor.AutoLog", SettingStatus.SAFE, "FALSE"),
        ("com.vendor.AdId", SettingStatus.NOT_SAFE, "true"),
        ("com.vendor.Missing", SettingStatus.NOT_SET, None),
        ("com.vendor.Res", SettingStatus.UNRESOLVED, REFERENCE),
        ("setChildDirected", SettingStatus.NOT_VISIBLE, None),
        ("other", SettingStatus.NOT_CHECKED, None),
    ]
    # Settings are only reported for SDKs that were found.
    assert match(app(meta=meta), registry(vendor)).settings == ()


def test_setting_key_counts_only_with_other_evidence() -> None:
    fa = sdk(
        "fa",
        packages=("com.google.firebase.analytics",),
        settings=(
            Setting(
                "x",
                Platform.ANDROID,
                "manifest meta-data in <application>",
                "firebase_analytics_collection_enabled",
                "false",
                "https://example.com",
            ),
        ),
    )
    signals = (
        Signal(
            K.META_DATA, "firebase_analytics_collection_enabled", "AndroidManifest.xml", "false"
        ),
    )
    # Alone, a settings key is not proof: build tools can strip the SDK and keep the key.
    assert match(app(signals=signals), registry(fa)).findings == ()
    # With code from the SDK, the key is part of its evidence.
    with_code = app(signals=signals, packages={"com.google.firebase.analytics": 3})
    (finding,) = match(with_code, registry(fa)).findings
    assert K.META_DATA in {e.kind for e in finding.evidence}


def test_discovery_meta_data_names_a_class_after_a_colon() -> None:
    fa = sdk("fa", packages=("com.google.firebase.analytics",))
    name = "com.google.firebase.components:com.google.firebase.analytics.connector.Registrar"
    signals = (Signal(K.META_DATA, name, "AndroidManifest.xml", "x"),)
    assert [f.sdk_id for f in match(app(signals=signals), registry(fa)).findings] == ["fa"]


def test_query_alone_is_low_confidence() -> None:
    signals = (Signal(K.MANIFEST_QUERY, "com.facebook.ads.app", "AndroidManifest.xml"),)
    (finding,) = match(app(signals=signals), registry(FB)).findings
    assert finding.confidence is Confidence.LOW
    assert len(match(app(signals=signals), registry(FB)).queries) == 1


def test_unmatched_roots_skip_own_platform_obfuscated_and_matched() -> None:
    packages = {
        "com.example.app.ui": 10,  # own
        "androidx.core": 50,  # platform
        "kotlin.collections": 5,
        "j$.util": 3,
        "a.b": 400,  # renamed by a shrinker
        "": 7,
        "com.facebook.ads": 3,  # matched
        "io.sentry": 20,
        "io.sentry.android": 5,
        "com.google.android.gms.common": 9,
        "com.google.firebase.components": 1,
        "io.github.alice.lib": 2,
    }
    result = match(app(packages, own=("com.example",)), registry(FB))
    assert [(r.root, r.classes, r.packages) for r in result.unmatched_roots] == [
        ("io.sentry", 25, 2),
        ("com.google.android.gms.common", 9, 1),
        ("io.github.alice", 2, 1),
        ("com.google.firebase.components", 1, 1),
    ]


def test_data_reach_is_app_level() -> None:
    result = match(
        app(
            permissions=(
                "android.permission.ACCESS_FINE_LOCATION",
                "android.permission.ACCESS_COARSE_LOCATION",
                "android.permission.INTERNET",
                "android.permission.health.READ_HEART_RATE",
                "com.google.android.gms.permission.AD_ID",
            )
        ),
        registry(FB),
    )
    reach = {r.category: [p.name for p in r.permissions] for r in result.data_reach}
    assert reach == {
        "location_precise": ["android.permission.ACCESS_FINE_LOCATION"],
        "location_approximate": ["android.permission.ACCESS_COARSE_LOCATION"],
        "health_sensors": ["android.permission.health.READ_HEART_RATE"],
        "advertising_id": ["com.google.android.gms.permission.AD_ID"],
    }
    assert {r.attributed_to for r in result.data_reach} == {APP}
    assert "cannot tell which SDK" in result.data_reach_note


def test_data_reach_mapping_is_well_formed() -> None:
    seen: set[str] = set()
    keys: set[str] = set()
    collected: set[str] = set()
    for category in categories():
        assert all(s.startswith("https://") for s in category.sources + category.ios_sources)
        assert bool(category.sources) == bool(category.permissions or category.prefixes)
        assert bool(category.ios_sources) == bool(category.ios_keys)
        assert category.permissions or category.prefixes or category.ios_collected
        assert not category.permissions & seen, f"{category.id} repeats a permission"
        assert not category.ios_keys & keys, f"{category.id} repeats an iOS key"
        assert not category.ios_collected & collected, f"{category.id} repeats a data type"
        seen |= category.permissions
        keys |= category.ios_keys
        collected |= category.ios_collected
    assert len(collected) == 35  # every NSPrivacyCollectedDataType Apple lists
    assert all(k.startswith("NS") and k.endswith("UsageDescription") for k in keys)
    assert data_reach([]) == ()


def test_age_signals_reported_when_in_registry() -> None:
    age = sdk("google_play_age_signals", packages=("com.google.android.play.agesignals",))
    result = match(app({"com.google.android.play.agesignals": 3}), registry(age, FB))
    assert [(a.sdk_id, a.found) for a in result.age_signals] == [("google_play_age_signals", True)]
    assert match(app(), registry(age)).age_signals[0].found is False
    assert match(app(), registry(FB)).age_signals == ()


def test_repo_registry_matches_seed_sdks() -> None:
    """The real registry: AdMob is not reported for the advertising-ID library alone."""
    result = match(
        app({"com.google.android.gms.ads.identifier": 5, "com.appsflyer.internal": 9}), load()
    )
    assert [f.sdk_id for f in result.findings] == ["appsflyer", "google_ads_identifier"]


def test_namespace_helpers() -> None:
    assert is_under("com.a.b", "com.a") and is_under("com.a", "com.a")
    assert not is_under("com.ab", "com.a")
    assert is_platform("androidx.core.view") and not is_platform("androidxx.core")
    assert looks_obfuscated("a.bc") and looks_obfuscated("") and not looks_obfuscated("io.ktor")
    assert root_of("com.duckduckgo.sync.impl") == "com.duckduckgo"
    assert root_of("com.google.android.gms.ads.internal") == "com.google.android.gms.ads"
    assert root_of("io.github.alice") == "io.github.alice"
    assert root_of("okhttp3") == "okhttp3"


# --- PE-02, PE-12: iOS frameworks with generic names ---------------------------------------


def _ios_app(bundle_id: str | None) -> AppSignals:
    detail = f"bundle id {bundle_id}, version 1.0" if bundle_id else "no readable Info.plist"
    return AppSignals(
        identity=AppIdentity("ios", "com.example.app", "1.0", "1", InputKind.IPA, ("a.ipa",)),
        signals=(
            Signal(K.FRAMEWORK_BUNDLE, "Segment", "Frameworks/Segment.framework", detail, "1.0"),
            Signal(K.LINKED_LIBRARY, "Segment", "Example", "@rpath/Segment.framework/Segment"),
            Signal(K.SWIFT_MODULE, "Segment", "Frameworks/Segment.framework/Segment", "4"),
        ),
    )


def _segment(bundle_ids: tuple[str, ...]) -> Registry:
    segment = Sdk(
        id="segment",
        name="Segment",
        category="analytics",
        platforms=(Platform.IOS,),
        signals=Signals(ios_frameworks=("Segment",), ios_bundle_ids=bundle_ids),
        settings=(),
        facts=(),
        owner_unknown=True,
    )
    return registry(segment)


def test_one_ios_framework_is_one_source() -> None:
    (finding,) = match(_ios_app("com.segment.analytics"), _segment(("com.segment.",))).findings
    assert finding.confidence is Confidence.MEDIUM
    assert finding.sources == ("ios:Segment",)


def test_generic_framework_name_without_bundle_ids_is_only_possible() -> None:
    # Segment.framework could be the app maker's segmented control: with no vendor bundle id
    # in the registry to confirm it, the name alone is weak evidence (F-08).
    app = _ios_app("com.mycorp.segmentedcontrol")
    (finding,) = match(app, _segment(())).findings
    assert finding.confidence is Confidence.LOW
    # With the vendor's bundle ids the foreign framework is dropped altogether.
    assert match(app, _segment(("com.segment.",))).findings == ()


def _vendor_app(app_imports: bool) -> AppSignals:
    core, basics = "Frameworks/FBSDKCoreKit.framework", "Frameworks/FBSDKCoreKit_Basics.framework"
    signals = [
        Signal(K.FRAMEWORK_BUNDLE, "FBSDKCoreKit", core),
        Signal(K.FRAMEWORK_BUNDLE, "FBSDKCoreKit_Basics", basics),
        Signal(
            K.FRAMEWORK_BUNDLE, "FBSDKCoreKit_Privacy.bundle", f"{core}/FBSDKCoreKit_Privacy.bundle"
        ),
        # the vendor's frameworks link each other
        Signal(K.LINKED_LIBRARY, "FBSDKCoreKit_Basics", f"{core}/FBSDKCoreKit"),
        Signal(K.SWIFT_MODULE, "FBSDKCoreKit", f"{basics}/FBSDKCoreKit_Basics"),
    ]
    classes: tuple[ObjcClass, ...] = ()
    if app_imports:
        classes = (ObjcClass("FBSDKSettings", "Example", imported=True),)
    return AppSignals(
        identity=AppIdentity("ios", "com.example.app", "1.0", "1", InputKind.IPA, ("a.ipa",)),
        signals=tuple(signals),
        objc_classes=classes,
    )


def _facebook() -> Registry:
    fb = Sdk(
        id="fb",
        name="Facebook",
        category="social",
        platforms=(Platform.IOS,),
        signals=Signals(
            ios_frameworks=("FBSDKCoreKit", "FBSDKCoreKit_Basics"), ios_objc_prefixes=("FBSDK",)
        ),
        settings=(),
        facts=(),
        owner_unknown=True,
    )
    return registry(fb)


def test_one_vendors_frameworks_are_one_source() -> None:
    (finding,) = match(_vendor_app(app_imports=False), _facebook()).findings
    assert finding.confidence is Confidence.MEDIUM
    assert finding.sources == ("ios:FBSDKCoreKit+FBSDKCoreKit_Basics+FBSDKCoreKit_Privacy.bundle",)


def test_the_apps_own_binary_using_the_sdk_is_another_source() -> None:
    (finding,) = match(_vendor_app(app_imports=True), _facebook()).findings
    assert finding.confidence is Confidence.HIGH
    assert finding.sources == (
        "ios:FBSDKCoreKit+FBSDKCoreKit_Basics+FBSDKCoreKit_Privacy.bundle",
        "ios:binary:Example",
    )


def test_a_framework_with_another_vendors_bundle_id_is_not_the_sdk() -> None:
    reg = _segment(("com.segment.",))
    assert match(_ios_app("com.example.segment"), reg).findings == ()
    result = match(_ios_app("com.example.segment"), reg)
    assert {s.value for s in result.unmatched_bundles} == {"Segment"}
    assert [f.sdk_id for f in match(_ios_app("com.segment.analytics"), reg).findings] == ["segment"]
    # No readable bundle id: nothing contradicts the name, so it is kept.
    assert [f.sdk_id for f in match(_ios_app(None), reg).findings] == ["segment"]
