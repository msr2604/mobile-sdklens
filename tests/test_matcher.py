from __future__ import annotations

import dataclasses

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
    maker_hint,
    match,
)
from sdklens.core.android import maven_version_files
from sdklens.core.data_reach import APP, categories, data_reach
from sdklens.core.ios import cocoapods_id, loose_prefix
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
    listed = sdk("vendor", packages=("com.vendor.sdk",), manifest=("com.vendor.app",))
    signals = (Signal(K.MANIFEST_QUERY, "com.vendor.app", "AndroidManifest.xml"),)
    (finding,) = match(app(signals=signals), registry(listed)).findings
    assert finding.confidence is Confidence.LOW
    assert len(match(app(signals=signals), registry(listed)).queries) == 1


def test_query_is_not_matched_by_package_prefix() -> None:
    # <queries> names another app, not code in this one: an app id that happens to sit under
    # an SDK's Java package prefix (or to equal it) says nothing about the SDK.
    for name in ("com.facebook.ads.app", "com.facebook.ads"):
        signals = (Signal(K.MANIFEST_QUERY, name, "AndroidManifest.xml", "<queries> package"),)
        result = match(app(signals=signals), registry(FB))
        assert result.findings == () and len(result.queries) == 1


def test_setting_key_under_the_package_prefix_is_still_only_a_setting() -> None:
    sentry = sdk(
        "sentry",
        packages=("io.sentry",),
        settings=(
            Setting(
                "x",
                Platform.ANDROID,
                "manifest meta-data in <application>",
                "io.sentry.auto-init",
                "false",
                "https://example.com",
            ),
        ),
    )
    signals = (Signal(K.META_DATA, "io.sentry.auto-init", "AndroidManifest.xml", "false"),)
    assert match(app(signals=signals), registry(sentry)).findings == ()
    with_code = match(app({"io.sentry": 3}, signals=signals), registry(sentry))
    assert {e.kind for e in with_code.findings[0].evidence} == {K.CLASS_PREFIX, K.META_DATA}


def test_age_signal_needs_more_than_a_hint() -> None:
    age = sdk(
        "google_play_age_signals",
        packages=("com.google.android.play.agesignals",),
        manifest=("com.vendor.agesignals.app",),
    )
    hint = (Signal(K.MANIFEST_QUERY, "com.vendor.agesignals.app", "AndroidManifest.xml"),)
    result = match(app(signals=hint), registry(age))
    assert [f.confidence for f in result.findings] == [Confidence.LOW]
    assert [(c.sdk_id, c.found) for c in result.age_signals] == [("google_play_age_signals", False)]
    result = match(app({"com.google.android.play.agesignals": 4}), registry(age))
    assert [c.found for c in result.age_signals] == [True]


def test_version_comes_from_the_first_listed_artifact() -> None:
    # One SDK, two Maven artifacts with their own version numbers: the version is the first
    # listed (core) artifact's, whatever order the files were read in.
    agent = sdk(
        "agent",
        packages=("com.vendor.agent",),
        lockfile=("maven:com.vendor:agent", "maven:com.vendor:agent-ndk"),
    )
    ndk = Signal(K.VERSION_FILE, "META-INF/com.vendor_agent-ndk.version", "META-INF/n", "1.1.1")
    core = Signal(K.VERSION_FILE, "META-INF/com.vendor_agent.version", "META-INF/c", "7.6.0")
    for signals in ((ndk, core), (core, ndk)):
        (finding,) = match(app(signals=signals), registry(agent)).findings
        assert (finding.version, finding.version_source) == ("7.6.0", "META-INF/c")
    (finding,) = match(app(signals=(ndk,)), registry(agent)).findings
    assert (finding.version, finding.version_source) == ("1.1.1", "META-INF/n")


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


def test_a_pod_built_by_cocoapods_keeps_its_name() -> None:
    # CocoaPods gives a pod it builds as a framework the id org.cocoapods.<framework name>.
    # It is not someone else's module, so it is kept, with its version; but for a common-word
    # name it does not confirm the vendor either (the app's own pod would get the same id).
    reg = _segment(("com.segment.",))
    (finding,) = match(_ios_app("org.cocoapods.Segment"), reg).findings
    assert (finding.sdk_id, finding.confidence, finding.version) == (
        "segment",
        Confidence.LOW,
        "1.0",
    )
    assert match(_ios_app("org.cocoapods.Segment"), reg).unmatched_bundles == ()
    # Another pod's id, or a longer one, is not this framework's.
    assert match(_ios_app("org.cocoapods.SegmentedControl"), reg).findings == ()
    assert match(_ios_app("org.cocoapods.Other"), reg).findings == ()
    assert cocoapods_id("Kit_Core") == "org.cocoapods.Kit-Core"


def _classes_app(*names: str, bundle: str | None = None) -> AppSignals:
    signals = (Signal(K.FRAMEWORK_BUNDLE, bundle, bundle, "resource bundle"),) if bundle else ()
    return AppSignals(
        identity=AppIdentity("ios", "com.example.app", "1.0", "1", InputKind.IPA, ("a.ipa",)),
        signals=signals,
        objc_classes=tuple(
            ObjcClass(name, binary)
            for name in names
            for binary in ("Example", "PlugIns/Widget.appex/Widget")
        ),
    )


def _prefixes(*prefixes: str) -> Registry:
    vendor = Sdk(
        id="vendor",
        name="Vendor",
        category="ads",
        platforms=(Platform.IOS,),
        signals=Signals(ios_objc_prefixes=prefixes, ios_bundles=("VendorAds.bundle",)),
        settings=(),
        facts=(),
        owner_unknown=True,
    )
    return registry(vendor)


def test_loose_objc_prefixes() -> None:
    for prefix in ("GAD", "ADJ", "Sentry", "Amplitude", "LevelPlay"):
        assert loose_prefix(prefix), prefix
    for prefix in ("UADS", "FBSDK", "JPUSHService", "SEGAnalytics", "MiPushSDK", "UMConfigure"):
        assert not loose_prefix(prefix), prefix


def test_a_short_or_word_like_objc_prefix_alone_is_only_possible() -> None:
    # The app's own classes can start like these prefixes, in the app and in its extension.
    for prefix, name in [
        ("GAD", "GADGETController"),
        ("Sentry", "SentryModeCameraView"),
        ("LevelPlay", "LevelPlayScene"),
    ]:
        (finding,) = match(_classes_app(name), _prefixes(prefix)).findings
        assert finding.confidence is Confidence.LOW, prefix
        assert not finding.set_up_only
    # With another strong signal of the SDK (its resource bundle) the classes count as before.
    with_bundle = _classes_app("GADBannerView", bundle="VendorAds.bundle")
    (finding,) = match(with_bundle, _prefixes("GAD")).findings
    assert finding.confidence is Confidence.HIGH
    # A prefix with an acronym in it is specific enough on its own.
    (finding,) = match(_classes_app("FBSDKSettings"), _prefixes("FBSDK")).findings
    assert finding.confidence is Confidence.MEDIUM
    # Many distinct classes under a word-like prefix are a statically linked SDK, not chance.
    many = [f"Sentry{part}" for part in ("Client", "Hub", "Scope", "Event", "Options")]
    (finding,) = match(_classes_app(*many), _prefixes("Sentry")).findings
    assert finding.confidence is Confidence.MEDIUM
    (finding,) = match(_classes_app(*many[:4]), _prefixes("Sentry")).findings
    assert finding.confidence is Confidence.LOW


def test_the_app_and_its_extensions_are_one_source() -> None:
    (finding,) = match(_classes_app("FBSDKSettings", "FBSDKAppEvents"), _prefixes("FBSDK")).findings
    assert finding.sources == ("ios:binary:Example",)
    assert finding.confidence is Confidence.MEDIUM


def test_a_common_word_name_needs_the_vendors_bundle_id() -> None:
    # The registry gives the vendor's bundle ids, but nothing in the app states one: a Swift
    # module of that name in the app's own executable, or a framework without a readable id.
    reg = _segment(("com.segment.",))
    static = AppSignals(
        identity=AppIdentity("ios", "com.example.app", "1.0", "1", InputKind.IPA, ("a.ipa",)),
        signals=(Signal(K.SWIFT_MODULE, "Segment", "Example", "4 Swift classes or protocols"),),
    )
    # ... or a resource bundle named after it, as the app's own Swift package would have.
    bundle = dataclasses.replace(
        static,
        signals=(
            Signal(K.FRAMEWORK_BUNDLE, "Segment_Segment.bundle", "Segment_Segment.bundle", "x"),
        ),
    )
    for unconfirmed in (static, bundle, _ios_app(None)):
        (finding,) = match(unconfirmed, reg).findings
        assert finding.confidence is Confidence.LOW
    (finding,) = match(_ios_app("com.segment.analytics"), reg).findings
    assert finding.confidence is Confidence.MEDIUM


def test_a_framework_with_another_vendors_bundle_id_is_not_the_sdk() -> None:
    reg = _segment(("com.segment.",))
    assert match(_ios_app("com.example.segment"), reg).findings == ()
    result = match(_ios_app("com.example.segment"), reg)
    assert {s.value for s in result.unmatched_bundles} == {"Segment"}
    assert [f.sdk_id for f in match(_ios_app("com.segment.analytics"), reg).findings] == ["segment"]
    # No readable bundle id: nothing contradicts the name, so it is kept.
    assert [f.sdk_id for f in match(_ios_app(None), reg).findings] == ["segment"]


def test_manifest_lines_without_code_are_only_possible() -> None:
    """A key or a component left behind by a removed SDK does not show the SDK is in the app."""
    result = match(
        app(
            signals=(
                Signal(K.DECLARED_COMPONENT, "com.google.android.gms.ads.AdActivity", "m"),
                Signal(
                    K.META_DATA, "com.google.android.gms.ads.APPLICATION_ID", "m", "ca-app-pub-1"
                ),
            )
        ),
        load(),
    )
    (finding,) = result.findings
    assert finding.sdk_id == "google_mobile_ads"
    assert finding.confidence is Confidence.LOW and finding.set_up_only
    assert finding.sources == ()


def test_maker_hint_compares_the_first_names() -> None:
    sdk_ = sdk("vendor", packages=("com.vendor.push",))
    own = AppIdentity("android", "com.vendor.app", "1", "1", InputKind.APK, ())
    other = AppIdentity("android", "com.example.app", "1", "1", InputKind.APK, ())
    assert maker_hint(own, sdk_) == "com.vendor"
    assert maker_hint(other, sdk_) is None
    google = sdk("ads", packages=("com.google.android.gms.ads",))  # a shared start says nothing
    app_ = AppIdentity("android", "com.google.maps", "1", "1", InputKind.APK, ())
    assert maker_hint(app_, google) is None


def test_three_letter_names_are_renamed_code_unless_they_start_like_a_real_name() -> None:
    assert looks_obfuscated("q00") and looks_obfuscated("he3.a")
    assert not looks_obfuscated("com.ibm") and not looks_obfuscated("okio")


def test_maker_hint_skips_short_company_names() -> None:
    """com.my is myTarget's root but also any indie app's (com.my.weather)."""
    mytarget = sdk("mytarget", packages=("com.my.target",))
    indie = AppIdentity("android", "com.my.weather", "1", "1", InputKind.APK, ())
    assert maker_hint(indie, mytarget) is None
