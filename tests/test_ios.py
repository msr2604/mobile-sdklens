from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from ios_helpers import (
    CPU_X86_64,
    FB,
    PLATFORM_IOS_SIMULATOR,
    framework_info,
    info,
    kids_game,
    macho,
    plist,
    privacy,
    write_app,
    write_ipa,
)
from sdklens.cli import main
from sdklens.core import (
    APP,
    AppSignals,
    Confidence,
    InputKind,
    ScanResult,
    SettingStatus,
    SignalKind,
    UnreadableInputError,
    match,
)
from sdklens.platforms.ios import IosExtractor
from sdklens.platforms.ios.extract import framework_version, swift_module
from sdklens.registry import load
from sdklens.registry.schema import Platform, Registry, Sdk, Setting, Signals
from sdklens.reports.scan.render import (
    next_steps,
    render_markdown,
    store_build_note,
    summary_lines,
)

K = SignalKind


def extract(path: Path) -> AppSignals:
    kind = InputKind.IOS_APP if path.is_dir() else InputKind.IPA
    return IosExtractor().extract([path], kind)


def scan(path: Path, registry: Registry | None = None) -> ScanResult:
    return match(extract(path), registry or load())


@pytest.fixture
def game_ipa(tmp_path: Path) -> Path:
    return write_ipa(tmp_path / "KidsGame.ipa", kids_game(), "KidsGame.app")


@pytest.fixture
def encrypted_ipa(tmp_path: Path) -> Path:
    return write_ipa(tmp_path / "KidsGame.ipa", kids_game(encrypted=True), "KidsGame.app")


# --- extraction ---------------------------------------------------------------------------------


def test_identity_and_own_namespaces(game_ipa: Path) -> None:
    app = extract(game_ipa)
    ident = app.identity
    assert (ident.platform, ident.app_id, ident.version_name, ident.version_code) == (
        "ios",
        "com.example.kidsgame",
        "2.1.0",
        "210",
    )
    assert ident.files == ("KidsGame.ipa",)
    # the bundle id, the main executable's module, the extension and the framework under the
    # app's own bundle-id prefix
    assert app.own_namespaces == ("KidsGame", "KidsKit", "Widget", "com.example.kidsgame")


def test_folder_and_ipa_give_the_same_signals(tmp_path: Path, game_ipa: Path) -> None:
    folder = write_app(tmp_path / "KidsGame.app", kids_game())
    a, b = extract(folder), extract(game_ipa)
    assert a.signals == b.signals and a.objc_classes == b.objc_classes
    assert a.privacy_manifests == b.privacy_manifests and a.permissions == b.permissions


def test_framework_bundle_with_version(game_ipa: Path) -> None:
    bundles = {s.value: s for s in extract(game_ipa).signals if s.kind is K.FRAMEWORK_BUNDLE}
    fb = bundles["FBSDKCoreKit"]
    assert fb.location == FB and fb.version == "17.0.0"
    assert fb.detail == (
        "bundle id com.facebook.sdk.FBSDKCoreKit, version 17.0.0, with a privacy manifest"
    )
    assert "GoogleMobileAdsResources.bundle" in bundles
    assert "Settings.bundle" not in bundles


@pytest.mark.parametrize(
    ("short", "build", "version"),
    [
        ("5.8.2", "1", "5.8.2"),  # Adjust: a real short version
        ("1.0", "7.0.4", "7.0.4"),  # AppsFlyerLib 7.0.4
        ("1.0", "19.0.1", "19.0.1"),  # FBSDKCoreKit 19.0.1
        ("1.0", "1", None),  # OneSignalCore 5.8.1: no version anywhere
        ("1", "1.0", None),
        ("0.0.0", "2025.1", "2025.1"),
        ("1.0.0", "1234", None),  # a build number, not a release
        ("1.0", None, None),
        (None, "3.2.1", "3.2.1"),
        ("2.1", "7.0.4", "2.1"),  # a real short version wins
    ],
)
def test_framework_version_skips_placeholders(
    short: str | None, build: str | None, version: str | None
) -> None:
    info = {
        k: v for k, v in (("CFBundleShortVersionString", short), ("CFBundleVersion", build)) if v
    }
    assert framework_version(info) == version


def test_linked_libraries_classes_and_swift_modules(game_ipa: Path) -> None:
    app = extract(game_ipa)
    linked = {(s.value, s.location) for s in app.signals if s.kind is K.LINKED_LIBRARY}
    assert ("FBSDKCoreKit", "KidsGame") in linked and ("DeclaredAgeRange", "KidsGame") in linked
    weak = [s for s in app.signals if s.value == "AppTrackingTransparency"]
    assert weak[0].detail is not None and weak[0].detail.endswith("(weak)")
    defined = {c.name for c in app.objc_classes if not c.imported and c.location == "KidsGame"}
    assert {"GADBannerView", "AppDelegate"} <= defined
    assert not any(n.startswith("_Tt") for n in defined)
    imported = {c.name for c in app.objc_classes if c.imported}
    assert imported == {"FBSDKApplicationDelegate", "FBSDKSettings", "UIViewController"}
    modules = {(s.value, s.location) for s in app.signals if s.kind is K.SWIFT_MODULE}
    assert ("KidsGame", "KidsGame") in modules and (
        "Lottie",
        "Frameworks/Lottie.framework/Lottie",
    ) in modules


def test_entitlements_and_usage_descriptions(game_ipa: Path) -> None:
    app = extract(game_ipa)
    ents = {s.value: s.detail for s in app.signals if s.kind is K.ENTITLEMENT}
    assert ents["com.apple.developer.declared-age-range"] == "true"
    assert ents["get-task-allow"] == "false"
    assert [p.name for p in app.permissions] == [
        "NSCameraUsageDescription",
        "NSLocationWhenInUseUsageDescription",
        "NSUserTrackingUsageDescription",
    ]
    meta = {m.name: m.value for m in app.meta_data}
    assert meta["FacebookAutoLogAppEventsEnabled"] == "false"


def test_privacy_manifests_are_parsed_and_placed(game_ipa: Path) -> None:
    manifests = {m.location: m for m in extract(game_ipa).privacy_manifests}
    fb = manifests[f"{FB}/PrivacyInfo.xcprivacy"]
    assert (fb.bundle, fb.bundle_name, fb.own, fb.tracking) == (FB, "FBSDKCoreKit", False, True)
    assert fb.tracking_domains == ("tracking.example.net",)
    assert fb.collected[0].type == "NSPrivacyCollectedDataTypeDeviceID"
    assert fb.collected[0].purposes == (
        "NSPrivacyCollectedDataTypePurposeThirdPartyAdvertising",
        "NSPrivacyCollectedDataTypePurposeAnalytics",
    )
    assert fb.accessed_apis[0].type == "NSPrivacyAccessedAPICategoryUserDefaults"
    gma = manifests["GoogleMobileAdsResources.bundle/PrivacyInfo.xcprivacy"]
    assert (gma.bundle_name, gma.own) == ("GoogleMobileAdsResources.bundle", False)
    own = manifests["PrivacyInfo.xcprivacy"]
    assert (own.bundle, own.own) == ("", True)


def test_unencrypted_app_reads_everything(game_ipa: Path) -> None:
    app = extract(game_ipa)
    assert app.unreadable == ()
    stats = dict(app.stats)
    assert stats["binaries"] == 5 and stats["encrypted_binaries"] == 0
    assert stats["frameworks"] == 3 and stats["privacy_manifests"] == 3


def test_encrypted_app_says_so_and_keeps_unencrypted_parts(encrypted_ipa: Path) -> None:
    app = extract(encrypted_ipa)
    encrypted = [u for u in app.unreadable if "encrypted by the App Store" in u]
    assert [u.split(":")[0] for u in encrypted] == ["KidsGame", f"{FB}/FBSDKCoreKit"]
    assert dict(app.stats)["encrypted_binaries"] == 2
    # class names of encrypted binaries are not read (they would be ciphertext) ...
    assert not any(c.location == "KidsGame" and not c.imported for c in app.objc_classes)
    # ... but imported symbols, load commands, entitlements and plists still are
    assert any(c.imported and c.name == "FBSDKSettings" for c in app.objc_classes)
    assert any(s.kind is K.LINKED_LIBRARY and s.value == "FBSDKCoreKit" for s in app.signals)
    assert any(s.kind is K.ENTITLEMENT for s in app.signals)
    assert len(app.privacy_manifests) == 3


def test_store_build_is_said_once_at_the_top(encrypted_ipa: Path) -> None:
    result = match(extract(encrypted_ipa), load())
    note = store_build_note(result)
    assert note is not None and note.startswith("App Store build: 2 of ")
    markdown = render_markdown(result, "0")
    in_short = markdown.split("## In short", 1)[1].split("\n## ", 1)[0]
    assert "🔒 **App Store build.**" in in_short
    assert "scan your own unencrypted build" in in_short.lower()
    assert markdown.count("cannot be seen; scan your own") <= 2  # In short and Summary only
    assert any("App Store build" in line for line in summary_lines(result, ()))
    assert next_steps(result, ())[0].startswith("Scan your own unencrypted build")


def test_unencrypted_build_has_no_store_note(game_ipa: Path) -> None:
    result = match(extract(game_ipa), load())
    assert store_build_note(result) is None
    assert "App Store build" not in render_markdown(result, "0")


# --- matching -----------------------------------------------------------------------------------


def test_findings_on_the_real_registry(game_ipa: Path) -> None:
    result = scan(game_ipa)
    found = {f.sdk_id: f for f in result.findings}
    assert set(found) == {"facebook_sdk", "google_mobile_ads"}
    fb = found["facebook_sdk"]
    assert fb.version == "17.0.0" and fb.version_source == f"{FB}/Info.plist"
    assert fb.confidence is Confidence.HIGH
    assert {s.kind for s in fb.evidence} == {
        K.FRAMEWORK_BUNDLE,
        K.LINKED_LIBRARY,
        K.OBJC_CLASS,
        K.SWIFT_MODULE,
    }
    gma = found["google_mobile_ads"]  # static: class names and its resource bundle
    assert gma.version is None and gma.confidence is Confidence.HIGH
    objc = next(s for s in gma.evidence if s.kind is K.OBJC_CLASS)
    assert (objc.value, objc.location) == ("GAD", "KidsGame")
    assert objc.detail == "4 classes defined, for example GADBannerView"


def test_privacy_manifest_attribution_and_data_reach(game_ipa: Path) -> None:
    result = scan(game_ipa)
    by_location = {d.manifest.location: d.attributed_to for d in result.privacy_manifests}
    assert by_location == {
        "PrivacyInfo.xcprivacy": APP,
        "GoogleMobileAdsResources.bundle/PrivacyInfo.xcprivacy": "google_mobile_ads",
        f"{FB}/PrivacyInfo.xcprivacy": "facebook_sdk",
    }
    reach = {(r.category, r.attributed_to, r.basis) for r in result.data_reach}
    assert ("camera", APP, "usage_description") in reach
    assert ("advertising_id", APP, "usage_description") in reach  # NSUserTrackingUsageDescription
    assert ("phone_device_ids", "facebook_sdk", "privacy_manifest") in reach
    assert ("location_approximate", "google_mobile_ads", "privacy_manifest") in reach
    assert ("user_content", APP, "privacy_manifest") in reach
    camera = next(r for r in result.data_reach if r.category == "camera")
    assert camera.sources[0].startswith("https://developer.apple.com/documentation/")
    assert "declared by the SDK's own privacy manifest" in result.data_reach_note


def test_unmatched_bundles_leave_out_own_code(game_ipa: Path) -> None:
    result = scan(game_ipa)
    assert {(s.kind, s.value) for s in result.unmatched_bundles} == {
        (K.FRAMEWORK_BUNDLE, "Lottie"),
        (K.SWIFT_MODULE, "Lottie"),
    }


def test_declared_age_range_check(game_ipa: Path, encrypted_ipa: Path) -> None:
    for path in (game_ipa, encrypted_ipa):
        (check,) = scan(path).age_signals
        assert (check.sdk_id, check.kind, check.found) == (
            "apple_declared_age_range",
            "platform_api",
            True,
        )
        assert {s.kind for s in check.evidence} == {K.LINKED_LIBRARY, K.ENTITLEMENT}


def test_no_age_api(tmp_path: Path) -> None:
    files = {"Info.plist": plist(info()), "Example": macho(entitlements={"x": True})}
    (check,) = scan(write_app(tmp_path / "Example.app", files)).age_signals
    assert not check.found and check.evidence == ()


def test_encrypted_app_still_finds_sdks(encrypted_ipa: Path) -> None:
    found = {f.sdk_id: f for f in scan(encrypted_ipa).findings}
    assert set(found) == {"facebook_sdk", "google_mobile_ads"}
    assert found["facebook_sdk"].version == "17.0.0"
    gma_kinds = {s.kind for s in found["google_mobile_ads"].evidence}
    # its resource bundle (no class names) and its Info.plist setup key, which is not a second
    # source: the level stays MEDIUM
    assert gma_kinds == {K.FRAMEWORK_BUNDLE, K.PLIST_KEY}
    assert found["google_mobile_ads"].confidence is Confidence.MEDIUM
    assert found["google_mobile_ads"].sources == ("ios:GoogleMobileAdsResources.bundle",)
    assert not found["google_mobile_ads"].set_up_only


def _ios_sdk(**signals: tuple[str, ...]) -> Sdk:
    return Sdk(
        id="vendor",
        name="Vendor SDK",
        category="ads",
        platforms=(Platform.IOS,),
        signals=Signals(**signals),
        settings=(
            Setting(
                "Auto logging",
                Platform.IOS,
                "Info.plist key",
                "FacebookAutoLogAppEventsEnabled",
                "false",
                "https://example.com/docs",
            ),
        ),
        facts=(),
        owner_unknown=True,
    )


def test_ios_matching_rules_and_info_plist_settings(game_ipa: Path) -> None:
    registry = Registry(
        sdks=(_ios_sdk(ios_objc_prefixes=("GADBanner", "GA"), ios_bundles=("Nope.bundle",)),),
        countries=(),
        country_lists=(),
    )
    result = scan(game_ipa, registry)
    (finding,) = result.findings
    objc = [s for s in finding.evidence if s.kind is K.OBJC_CLASS]
    # each class goes to the longest prefix that ends on a word boundary
    assert {s.value: s.detail for s in objc} == {
        "GA": "3 classes defined, for example GADInterstitialAd",
        "GADBanner": "1 classes defined, for example GADBannerView",
    }
    (setting,) = result.settings
    assert setting.status is SettingStatus.SAFE and setting.location == "Info.plist"


def test_objc_prefix_needs_a_word_boundary(tmp_path: Path) -> None:
    files = {"Info.plist": plist(info()), "Example": macho(classnames=["Gadget", "GADView"])}
    registry = Registry(
        sdks=(_ios_sdk(ios_objc_prefixes=("GAD",)),), countries=(), country_lists=()
    )
    result = scan(write_app(tmp_path / "Example.app", files), registry)
    assert result.findings[0].evidence[0].detail == "1 classes defined, for example GADView"
    assert scan(write_app(tmp_path / "Other.app", {"Info.plist": plist(info()), "Example":
                macho(classnames=["Gadget"])}), registry).findings == ()  # fmt: skip


def test_a_pod_built_as_a_framework_by_cocoapods_is_found(tmp_path: Path) -> None:
    def amplitude(bundle_id: str) -> dict[str, bytes]:
        fw = "Frameworks/AmplitudeSwift.framework"
        return {
            "Info.plist": plist(info()),
            "Example": macho(dylibs=["@rpath/AmplitudeSwift.framework/AmplitudeSwift"]),
            f"{fw}/Info.plist": framework_info(bundle_id, "1.9.2", "AmplitudeSwift"),
            f"{fw}/AmplitudeSwift": macho(classnames=["_TtC14AmplitudeSwift9Amplitude"]),
        }

    # the vendor's own id, and the id CocoaPods gives the pod when the app builds it
    for bundle_id in ("com.amplitude.Amplitude-Swift", "org.cocoapods.AmplitudeSwift"):
        app = write_app(tmp_path / f"{bundle_id}.app", amplitude(bundle_id))
        (finding,) = scan(app).findings
        assert (finding.sdk_id, finding.version) == ("amplitude", "1.9.2"), bundle_id
        assert finding.confidence is Confidence.MEDIUM
    # someone else's framework of that name is still not the SDK
    other = write_app(tmp_path / "Other.app", amplitude("org.other.AmplitudeSwift"))
    assert scan(other).findings == ()


def test_own_classes_named_like_an_sdk_are_only_possible(tmp_path: Path) -> None:
    names = ["AppDelegate", "AmplitudeMeterView", "SentryModeCameraView", "GADGETController"]
    files = {
        "Info.plist": plist(info()),
        "Example": macho(classnames=names),
        # the same code compiled into a widget is not a second source
        "PlugIns/Widget.appex/Info.plist": plist(
            info(CFBundleIdentifier="com.example.app.widget", CFBundleExecutable="Widget")
        ),
        "PlugIns/Widget.appex/Widget": macho(classnames=names),
    }
    result = scan(write_ipa(tmp_path / "Example.ipa", files))
    assert {f.sdk_id for f in result.findings} == {"amplitude", "sentry", "google_mobile_ads"}
    for finding in result.findings:
        assert finding.confidence is Confidence.LOW, finding.sdk_id
        assert finding.sources == ("ios:binary:Example",)


def test_resource_bundle_naming_conventions(tmp_path: Path) -> None:
    registry = Registry(sdks=(_ios_sdk(ios_frameworks=("Kit",)),), countries=(), country_lists=())
    for name, matched in [
        ("Kit.bundle", True),
        ("Kit_Privacy.bundle", True),
        ("KitResources.bundle", True),
        ("vendor-kit_Kit.bundle", True),  # Swift Package Manager: <package>_<target>
        ("Kitchen.bundle", False),
        ("Toolkit.bundle", False),
        ("Kit_.bundle", True),
        ("MyKit_Other.bundle", False),
    ]:
        files = {"Info.plist": plist(info()), f"{name}/a.png": b"x"}
        result = scan(write_app(tmp_path / f"{name}.app", files), registry)
        assert bool(result.findings) is matched, name


# --- odd inputs -------------------------------------------------------------------------------


def test_missing_info_plist_is_unreadable(tmp_path: Path) -> None:
    ipa = write_ipa(tmp_path / "x.ipa", {"Example": macho()})
    with pytest.raises(UnreadableInputError):
        extract(ipa)


def test_not_a_zip(tmp_path: Path) -> None:
    bad = tmp_path / "x.ipa"
    bad.write_bytes(b"PK not really")
    with pytest.raises(UnreadableInputError):
        extract(bad)


def test_broken_parts_are_listed_not_fatal(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(info()),
        "Example": macho(classnames=["GADView"]),
        "Frameworks/Bad.framework/Bad": macho(),
        "Frameworks/Bad.framework/Info.plist": b"not a plist",
        "Frameworks/Bad.framework/PrivacyInfo.xcprivacy": b"<plist>broken",
    }
    app = extract(write_app(tmp_path / "Example.app", files))
    text = "\n".join(app.unreadable)
    assert "Frameworks/Bad.framework/Info.plist: unreadable" in text
    assert "unreadable privacy manifest" in text
    bad = next(s for s in app.signals if s.value == "Bad")
    assert bad.detail == "no readable Info.plist, with a privacy manifest"


def test_an_unreadable_main_executable_stops_the_scan(tmp_path: Path) -> None:
    # Nobody read the app's own code, so a result would wrongly look complete. Older
    # readytoship versions listed it as unreadable instead; both are accepted.
    files = {
        "Info.plist": plist(info()),
        "Example": macho(classnames=["GADView"])[:60],  # cut inside the load commands
    }
    try:
        app = extract(write_app(tmp_path / "Cut.app", files))
    except UnreadableInputError as e:
        assert "cannot read the app's executable Example" in str(e)
    else:
        assert any(n.startswith("Example: ") for n in app.unreadable)


def test_class_names_that_cannot_be_read_are_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A binary that has a class list but no class-name section under the usual name: the
    # statically linked SDKs in it cannot be seen, and the scan says so.
    binary = macho(classnames=["AppDelegate", "JPUSHService"])
    renamed = binary.replace(b"__objc_classname", b"__objc_classlist")
    assert renamed != binary
    files = {"Info.plist": plist(info()), "Example": renamed}
    app = extract(write_app(tmp_path / "Renamed.app", files))
    assert app.objc_classes == ()
    assert any("Example: defines classes, but has no readable" in u for u in app.unreadable)
    plain = extract(write_app(tmp_path / "Plain.app", {**files, "Example": binary}))
    assert plain.unreadable == ()

    # Class names past a limit are not read silently either.
    monkeypatch.setattr("sdklens.platforms.ios.extract.MAX_CLASS_NAMES_TOTAL", 2)
    files = {
        "Info.plist": plist(info()),
        "Example": macho(classnames=["AppDelegate", "SceneDelegate", "JPUSHService"]),
    }
    app = extract(write_app(tmp_path / "Many.app", files))
    assert len(app.objc_classes) == 2
    assert any("Objective-C class names; the rest were not kept" in u for u in app.unreadable)
    monkeypatch.setattr("sdklens.platforms.ios.macho.MAX_CLASS_NAMES", 2)
    monkeypatch.setattr("sdklens.platforms.ios.extract.MAX_CLASS_NAMES", 2)
    app = extract(write_app(tmp_path / "Many.app", files))
    assert any("Example: more than 2 class names" in u for u in app.unreadable)


def test_simulator_build_without_arm64(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(info()),
        "Example": macho(cpu=CPU_X86_64, platform=PLATFORM_IOS_SIMULATOR),
    }
    notes = "\n".join(extract(write_app(tmp_path / "Example.app", files)).notes)
    assert "no 64-bit arm64 slice (x86_64)" in notes and "ios-simulator" in notes


def test_flutter_and_react_native_notes(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(info()),
        "Example": macho(),
        "main.jsbundle": b"var x;",
        "Frameworks/Flutter.framework/Flutter": macho(),
        "Frameworks/Flutter.framework/Info.plist": framework_info(
            "io.flutter.flutter", "1.0", "Flutter"
        ),  # fmt: skip
        "Frameworks/libswiftCore.dylib": macho(),
        "Frameworks/libVendor.dylib": macho(),
    }
    app = extract(write_app(tmp_path / "Example.app", files))
    notes = "\n".join(app.notes)
    assert "Flutter app" in notes and "React Native app" in notes
    dylibs = [
        s.value for s in app.signals if s.kind is K.FRAMEWORK_BUNDLE and "dylib" in s.location
    ]
    assert dylibs == ["libVendor"]


def test_ipa_without_payload_folder(tmp_path: Path) -> None:
    ipa = tmp_path / "flat.ipa"
    with zipfile.ZipFile(ipa, "w") as zf:
        zf.writestr("Example.app/Info.plist", plist(info()))
        zf.writestr("Example.app/Example", macho(classnames=["X"]))
    assert extract(ipa).identity.app_id == "com.example.app"


def test_swift_module_names() -> None:
    assert swift_module("_TtC5MyKit4View") == "MyKit"
    assert swift_module("_TtCC5MyKit5Outer5Inner") == "MyKit"
    assert swift_module("_TtP5MyKit5Proto_") == "MyKit"
    assert swift_module("_TtC7MyKit4View") is None  # the lengths do not add up
    assert swift_module("_TtCs12_SwiftObject") is None
    assert swift_module("_TtC99Short") is None
    assert swift_module("NSObject") is None


def test_extension_privacy_manifest_and_usage(tmp_path: Path) -> None:
    files = {
        "Info.plist": plist(info()),
        "Example": macho(),
        "PlugIns/Share.appex/Info.plist": plist(
            info(CFBundleExecutable="Share", NSContactsUsageDescription="Share with friends")
        ),
        "PlugIns/Share.appex/Share": macho(),
        "PlugIns/Share.appex/PrivacyInfo.xcprivacy": privacy(),
    }
    app = extract(write_app(tmp_path / "Example.app", files))
    assert [(p.name, p.location) for p in app.permissions] == [
        ("NSContactsUsageDescription", "PlugIns/Share.appex/Info.plist")
    ]
    (manifest,) = app.privacy_manifests
    assert manifest.own and manifest.bundle == "PlugIns/Share.appex"


# --- end to end ---------------------------------------------------------------------------------


def test_cli_scan_ipa_json(game_ipa: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(game_ipa)]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["app"]["platform"] == "ios" and doc["app"]["input_kind"] == "ipa"
    assert [f["sdk_id"] for f in doc["findings"]] == ["facebook_sdk", "google_mobile_ads"]
    fb_manifest = next(m for m in doc["privacy_manifests"] if m["attributed_to"] == "facebook_sdk")
    assert fb_manifest["tracking"] is True
    assert fb_manifest["collected"][0] == {
        "type": "NSPrivacyCollectedDataTypeDeviceID",
        "linked": True,
        "tracking": True,
        "purposes": [
            "NSPrivacyCollectedDataTypePurposeThirdPartyAdvertising",
            "NSPrivacyCollectedDataTypePurposeAnalytics",
        ],
    }
    declared = [c for c in doc["data_reach"]["categories"] if c["basis"] == "privacy_manifest"]
    assert all(c["declared_in"] and c["declared_types"] for c in declared)
    assert doc["age_signals"][0]["kind"] == "platform_api"
    assert [b["value"] for b in doc["unmatched"]["bundles"]] == ["Lottie", "Lottie"]
    assert any(e["value"] == "com.apple.developer.declared-age-range" for e in doc["entitlements"])


def test_cli_scan_encrypted_markdown(
    encrypted_ipa: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["scan", str(encrypted_ipa), "--format", "markdown"]) == 0
    text = capsys.readouterr().out
    not_read = text.index("## Not read")
    assert not_read < text.index("## SDKs")
    assert "- KidsGame: encrypted by the App Store" in text
    assert "### Facebook SDK and Audience Network: declared by the SDK's privacy manifest" in text
    assert "| DeviceID | yes | yes | ThirdPartyAdvertising, Analytics |" in text
    assert "Apple Declared Age Range: found (linked\\_library `DeclaredAgeRange`" in text


def test_cli_scan_app_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = write_app(tmp_path / "KidsGame.app", kids_game())
    assert main(["scan", str(folder)]) == 0
    assert json.loads(capsys.readouterr().out)["app"]["input_kind"] == "ios_app"
