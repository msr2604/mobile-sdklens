from __future__ import annotations

import dataclasses

import pytest

from sdklens.core import (
    CONFIG_KINDS,
    STRONG_KINDS,
    WEAK_KINDS,
    Confidence,
    Finding,
    Signal,
    SignalKind,
    confidence_of,
    make_finding,
    set_up_only,
    signal_counts,
    sources_of,
)

K = SignalKind


def sig(kind: SignalKind, value: str = "x", location: str = "here") -> Signal:
    return Signal(kind, value, location)


def test_every_kind_is_either_strong_or_weak() -> None:
    assert set(SignalKind) == STRONG_KINDS | WEAK_KINDS | CONFIG_KINDS
    assert not STRONG_KINDS & WEAK_KINDS
    assert not CONFIG_KINDS & (STRONG_KINDS | WEAK_KINDS)
    assert {K.STRING, K.MANIFEST_QUERY, K.ENTITLEMENT} == WEAK_KINDS


def test_no_evidence_is_unknown() -> None:
    assert confidence_of([]) is Confidence.UNKNOWN


def test_only_strings_is_low() -> None:
    assert confidence_of([sig(K.STRING), sig(K.STRING, "y")]) is Confidence.LOW


@pytest.mark.parametrize("kind", sorted(STRONG_KINDS))
def test_one_strong_kind_is_medium(kind: SignalKind) -> None:
    assert confidence_of([sig(kind)]) is Confidence.MEDIUM


def test_many_values_of_one_kind_are_still_medium() -> None:
    evidence = [sig(K.CLASS_PREFIX, f"com.example.ads.C{i}") for i in range(20)]
    assert confidence_of(evidence) is Confidence.MEDIUM


def test_a_string_does_not_raise_one_strong_kind() -> None:
    assert confidence_of([sig(K.CLASS_PREFIX), sig(K.STRING)]) is Confidence.MEDIUM


# One artifact seen several ways is one source: MEDIUM, not HIGH.
@pytest.mark.parametrize(
    "evidence",
    [
        # an Android library: classes, manifest, native lib and version file all come from it
        [
            sig(K.CLASS_PREFIX, "io.sentry", "classes.dex"),
            sig(K.MANIFEST_COMPONENT, "io.sentry.android.core.SentryInitProvider"),
            sig(K.META_DATA, "io.sentry.dsn"),
            sig(K.NATIVE_LIB, "libsentry.so", "lib/arm64-v8a/libsentry.so"),
            sig(K.VERSION_FILE, "META-INF/io.sentry_sentry.version"),
        ],
        # manifest entries with no classes at all (the code was removed, the keys left)
        [
            sig(K.MANIFEST_COMPONENT, "io.sentry.android.core.SentryInitProvider"),
            sig(K.META_DATA, "io.sentry.dsn"),
        ],
        # an iOS dynamic framework: the bundle, the link to it and its own Swift module
        [
            sig(K.FRAMEWORK_BUNDLE, "Segment", "Frameworks/Segment.framework"),
            sig(K.LINKED_LIBRARY, "Segment", "MyApp"),
            sig(K.SWIFT_MODULE, "Segment", "Frameworks/Segment.framework/Segment"),
            sig(K.OBJC_CLASS, "SEG", "Frameworks/Segment.framework/Segment"),
        ],
        # a .dylib and the link to it
        [
            sig(K.FRAMEWORK_BUNDLE, "libFoo", "Frameworks/libFoo.dylib"),
            sig(K.LINKED_LIBRARY, "Foo", "MyApp"),
        ],
        # a lock file and a build file agree by construction
        [sig(K.LOCKFILE, "maven:a:b", "gradle.lockfile:3"), sig(K.DECLARED_DEPENDENCY, "x")],
    ],
)
def test_one_artifact_is_one_source(evidence: list[Signal]) -> None:
    assert len(sources_of(evidence)) == 1
    assert confidence_of(evidence) is Confidence.MEDIUM


# Independent origins make HIGH.
@pytest.mark.parametrize(
    "evidence",
    [
        # the built app and the project's lock file
        [sig(K.CLASS_PREFIX, "com.appsflyer"), sig(K.LOCKFILE, "maven:com.appsflyer:x")],
        # native classes and a framework's plugin list
        [sig(K.CLASS_PREFIX, "io.sentry"), sig(K.PUB_PACKAGE, "sentry_flutter")],
        # a static SDK: classes in the executable, and its own resource bundle
        [
            sig(K.OBJC_CLASS, "GAD", "MyApp"),
            sig(K.FRAMEWORK_BUNDLE, "GoogleMobileAdsResources.bundle", "Ads.bundle"),
        ],
        # a framework, and the app's own code importing its classes
        [
            sig(K.FRAMEWORK_BUNDLE, "FBSDKCoreKit", "Frameworks/FBSDKCoreKit.framework"),
            sig(K.OBJC_CLASS, "FBSDK", "MyApp, Frameworks/FBSDKCoreKit.framework/FBSDKCoreKit"),
        ],
    ],
)
def test_independent_sources_are_high(evidence: list[Signal]) -> None:
    assert len(sources_of(evidence)) >= 2
    assert confidence_of(evidence) is Confidence.HIGH


def test_a_vendors_own_bundles_are_one_source() -> None:
    evidence = [
        sig(K.FRAMEWORK_BUNDLE, "OneSignalCore", "Frameworks/OneSignalCore.framework"),
        sig(K.FRAMEWORK_BUNDLE, "OneSignalFramework", "Frameworks/OneSignalFramework.framework"),
        sig(K.LINKED_LIBRARY, "OneSignalCore", "Frameworks/OneSignalFramework.framework/X"),
    ]
    assert confidence_of(evidence) is Confidence.HIGH  # without knowing the SDK: two bundles
    own = {"OneSignalCore", "OneSignalFramework"}.__contains__
    assert sources_of(evidence, own) == ("ios:OneSignalCore+OneSignalFramework",)
    assert confidence_of(evidence, own) is Confidence.MEDIUM
    assert make_finding("onesignal", None, evidence, own).confidence is Confidence.MEDIUM
    # code in the app's own executable is still another origin
    app_code = [*evidence, sig(K.OBJC_CLASS, "OSNotification", "MyApp")]
    assert confidence_of(app_code, own) is Confidence.HIGH
    # a bundle the registry does not give the SDK stays apart
    assert confidence_of(evidence, {"OneSignalCore"}.__contains__) is Confidence.HIGH


def test_the_app_and_its_extensions_are_one_source() -> None:
    # The same code compiled into the app and its widget is one piece of evidence, not two.
    both = [sig(K.OBJC_CLASS, "FBSDK", "MyApp, PlugIns/Widget.appex/Widget")]
    assert sources_of(both) == ("ios:binary:MyApp",)
    assert confidence_of(both) is Confidence.MEDIUM
    apart = [
        sig(K.OBJC_CLASS, "FBSDK", "PlugIns/Widget.appex/Widget"),
        sig(K.SWIFT_MODULE, "FBSDKCoreKit", "PlugIns/Share.appex/Share"),
    ]
    assert sources_of(apart) == ("ios:binary:PlugIns/Share.appex/Share",)
    # Two copies of one framework (the app's and an extension's) are one origin as well.
    copies = [
        sig(K.FRAMEWORK_BUNDLE, "Sentry", "Frameworks/Sentry.framework"),
        sig(K.FRAMEWORK_BUNDLE, "Sentry", "PlugIns/Widget.appex/Frameworks/Sentry.framework"),
        sig(K.OBJC_CLASS, "Sentry", "PlugIns/Widget.appex/Frameworks/Sentry.framework/Sentry"),
    ]
    assert sources_of(copies) == ("ios:Sentry",)
    # A framework, a resource bundle or the source is still apart from the app's binaries.
    assert confidence_of([*both, sig(K.LOCKFILE, "pod:FBSDKCoreKit")]) is Confidence.HIGH


def test_weak_signals_have_no_source() -> None:
    assert sources_of([sig(K.STRING), sig(K.MANIFEST_QUERY), sig(K.ENTITLEMENT)]) == ()
    assert confidence_of([sig(K.CLASS_PREFIX), sig(K.MANIFEST_QUERY)]) is Confidence.MEDIUM


def test_signal_counts_is_the_raw_vector() -> None:
    evidence = [sig(K.CLASS_PREFIX), sig(K.CLASS_PREFIX, "y"), sig(K.META_DATA)]
    assert signal_counts(evidence) == {"class_prefix": 2, "meta_data": 1}


def test_make_finding_computes_confidence_and_keeps_evidence() -> None:
    evidence = [
        sig(K.CLASS_PREFIX, "com.appsflyer", "classes.dex"),
        sig(K.LOCKFILE, "maven:com.appsflyer:af-android-sdk", "gradle.lockfile"),
    ]
    finding = make_finding("appsflyer", None, iter(evidence))
    assert finding == Finding(
        "appsflyer", None, tuple(evidence), Confidence.HIGH, ("android_library", "source")
    )
    assert finding.version is None


def test_records_are_frozen() -> None:
    signal = sig(K.STRING)
    with pytest.raises(dataclasses.FrozenInstanceError):
        signal.value = "changed"  # type: ignore[misc]
    finding = make_finding("x", "1.0", [signal])
    with pytest.raises(dataclasses.FrozenInstanceError):
        finding.confidence = Confidence.HIGH  # type: ignore[misc]


# --- Info.plist configuration clues -----------------------------------------------------------

CLUES = (K.PLIST_KEY, K.URL_SCHEME, K.QUERY_SCHEME, K.SKADNETWORK_ID)


@pytest.mark.parametrize("kind", CLUES)
def test_a_configuration_clue_alone_is_low_and_set_up_only(kind: SignalKind) -> None:
    signals = [sig(kind, "FacebookAppID", "Info.plist")]
    assert confidence_of(signals) is Confidence.LOW
    assert sources_of(signals) == ()
    assert set_up_only(signals)


def test_many_clues_of_every_kind_stay_low() -> None:
    signals = [sig(kind, f"v{i}") for i, kind in enumerate(CLUES * 5)]
    assert confidence_of(signals) is Confidence.LOW and set_up_only(signals)


def test_clues_never_raise_code_evidence() -> None:
    code = [sig(K.FRAMEWORK_BUNDLE, "GoogleMobileAdsResources.bundle", "x.bundle")]
    assert confidence_of(code) is Confidence.MEDIUM
    mixed = code + [sig(kind) for kind in CLUES]
    finding = make_finding("gma", None, mixed)
    assert finding.confidence is Confidence.MEDIUM  # not HIGH: a clue is not a second source
    assert finding.sources == sources_of(code)
    assert not set_up_only(mixed)


def test_clues_with_a_weak_hint_are_low_but_not_set_up_only() -> None:
    signals = [sig(K.PLIST_KEY), sig(K.STRING)]
    assert confidence_of(signals) is Confidence.LOW
    assert not set_up_only(signals)
    assert not set_up_only([])
