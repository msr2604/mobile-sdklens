from __future__ import annotations

import gzip
import zlib
from collections.abc import Callable

import pytest

from framework_helpers import MemoryFiles, snapshot
from sdklens.core import (
    AppIdentity,
    AppSignals,
    CodePackage,
    InputKind,
    PackageRole,
    SignalKind,
    framework,
)
from sdklens.frameworks.flutter import FlutterAnalyzer
from sdklens.frameworks.flutter.analyze import FROM_NOTICES, NOTICES_DETAIL

LIBAPP = "lib/arm64-v8a/libapp.so"
LIBFLUTTER = "lib/arm64-v8a/libflutter.so"


def _app(platform: str = "android") -> AppSignals:
    kind = InputKind.APK if platform == "android" else InputKind.IPA
    return AppSignals(AppIdentity(platform, "com.example.app", None, None, kind, ("a",)))


def _engine() -> bytes:
    return b"\0junk\0" + b'3.13.7 (stable) (Thu Oct 22 14:28:57 2026 -0700) on "android_arm64"\0'


def _registrant(*pairs: tuple[str, str]) -> bytes:
    out = b"dex\n035\0" + b"\0" * 100
    for pub, cls in pairs:
        text = f"Error registering plugin {pub}, {cls}".encode()
        out += bytes([len(text)]) + text + b"\0"
    return out


def test_android_snapshot_registrant_and_engine() -> None:
    files = MemoryFiles(
        {
            LIBAPP: snapshot(
                "package:shared_preferences/shared_preferences.dart",
                "package:sentry_flutter/sentry_flutter.dart",
                "package:my_app/main.dart",
                "package:my_app/src/home.dart",
                "package:flutter/material.dart",
                "package:flutter_gen/gen_l10n/app_localizations.dart",
            ),
            "lib/armeabi-v7a/libapp.so": snapshot("package:only_in_32_bit/x.dart"),
            LIBFLUTTER: _engine(),
            "classes.dex": _registrant(
                ("url_launcher_android", "io.flutter.plugins.urllauncher.UrlLauncherPlugin"),
                ("shared_preferences_android", "io.flutter.plugins.sharedpreferences.Plugin"),
            ),
            "classes2.dex": _registrant(),
        }
    )
    analyzer = FlutterAnalyzer()
    assert analyzer.detect(_app(), files)
    result = analyzer.analyze(_app(), files)
    assert dict(result.details) == {"dart_version": "3.13.7 (stable)", "snapshot": LIBAPP}
    assert result.version is None  # Flutter does not store its own version
    roles = {p.name: p.role for p in result.packages}
    assert roles == {
        "shared_preferences": "dependency",
        "sentry_flutter": "dependency",
        "my_app": "app",
        "flutter": "framework",
        "flutter_gen": "generated",
        "url_launcher_android": "dependency",
        "shared_preferences_android": "dependency",
    }
    url = next(p for p in result.packages if p.name == "url_launcher_android")
    assert url.strong
    assert url.evidence[0].kind is SignalKind.PUB_PACKAGE
    assert url.evidence[0].location == "classes.dex"
    assert "UrlLauncherPlugin" in (url.evidence[0].detail or "")
    assert result.notes == ()


def test_package_uri_across_a_chunk_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(framework, "SCAN_CHUNK", 64)
    # Both URIs cross a 64-byte chunk boundary (at 64 and at 128).
    data = b"x" * 50 + b"package:first_pkg/a.dart" + b"y" * 40 + b"package:second_pkg/b.dart"
    assert data.index(b"first") < 64 < data.index(b"/a.dart")
    assert data.index(b"second") < 128 < data.index(b"/b.dart")
    result = FlutterAnalyzer().analyze(_app(), MemoryFiles({LIBAPP: data}))
    assert {p.name for p in result.packages} == {"first_pkg", "second_pkg"}


def test_obfuscated_snapshot_says_not_visible() -> None:
    files = MemoryFiles({LIBAPP: snapshot("Bx.cA", "dart:core"), LIBFLUTTER: b""})
    result = FlutterAnalyzer().analyze(_app(), files)
    assert result.packages == ()
    assert "Dart package names not visible" in result.notes[0]
    assert "built with --obfuscate" in result.notes[0]


SEPARATOR = "-" * 80


def _notices(
    *entries: tuple[list[str], str], compress: Callable[[bytes], bytes] = gzip.compress
) -> bytes:
    text = f"\n{SEPARATOR}\n".join("\n".join(names) + "\n\n" + body for names, body in entries)
    return compress(text.encode())


NOTICES_ENTRIES = (
    (["adjust_sdk", "adjust_sdk_platform_interface"], "MIT License\n\nCopyright Adjust"),
    (["accessibility", "skia", "abseil-cpp"], "BSD license text\nsecond line"),
    (["Condition of use and distribution are the same than zlib :"], "text"),
    (["flutter"], "BSD"),
    (["mocktail"], "MIT"),
)


def test_obfuscated_snapshot_falls_back_to_the_license_notices() -> None:
    files = MemoryFiles(
        {
            LIBAPP: snapshot("Bx.cA", "dart:core"),
            LIBFLUTTER: b"",
            "assets/flutter_assets/NOTICES.Z": _notices(*NOTICES_ENTRIES),
        }
    )
    result = FlutterAnalyzer().analyze(_app(), files)
    roles = {p.name: p.role for p in result.packages}
    assert roles == {
        "adjust_sdk": PackageRole.DEPENDENCY,
        "adjust_sdk_platform_interface": PackageRole.DEPENDENCY,
        "mocktail": PackageRole.DEPENDENCY,
        "accessibility": PackageRole.FRAMEWORK,
        "skia": PackageRole.FRAMEWORK,
        "flutter": PackageRole.FRAMEWORK,
    }
    (signal,) = next(p for p in result.packages if p.name == "adjust_sdk").evidence
    assert (signal.kind, signal.location, signal.detail) == (
        SignalKind.PUB_PACKAGE,
        "assets/flutter_assets/NOTICES.Z",
        NOTICES_DETAIL,
    )
    assert FROM_NOTICES in result.notes[0]
    assert result.unreadable == ()


def test_notices_are_not_read_when_the_snapshot_names_packages() -> None:
    files = MemoryFiles(
        {
            LIBAPP: snapshot("package:adjust_sdk/adjust.dart"),
            "assets/flutter_assets/NOTICES.Z": _notices(*NOTICES_ENTRIES),
        }
    )
    result = FlutterAnalyzer().analyze(_app(), files)
    assert {p.name for p in result.packages} == {"adjust_sdk"}
    assert result.notes == ()


def test_encrypted_ios_app_framework_uses_zlib_notices() -> None:
    files = MemoryFiles(
        {
            "Frameworks/App.framework/App": bytes(range(256)) * 64,  # ciphertext, no URIs
            "Frameworks/App.framework/flutter_assets/NOTICES.Z": _notices(
                *NOTICES_ENTRIES, compress=zlib.compress
            ),
        }
    )
    result = FlutterAnalyzer().analyze(_app("ios"), files)
    assert "adjust_sdk" in {p.name for p in result.packages}


def test_unreadable_notices_are_reported() -> None:
    files = MemoryFiles(
        {LIBAPP: snapshot("Bx.cA"), "assets/flutter_assets/NOTICES.Z": b"not compressed"}
    )
    result = FlutterAnalyzer().analyze(_app(), files)
    assert result.packages == ()
    assert any("NOTICES.Z: not readable" in u for u in result.unreadable)
    assert "plugin registration only" in result.notes[0]


def test_ios_app_framework_and_plugin_frameworks() -> None:
    files = MemoryFiles(
        {
            "Frameworks/App.framework/App": snapshot("package:firebase_analytics/x.dart"),
            "Frameworks/Flutter.framework/Flutter": _engine(),
            "Frameworks/url_launcher_ios.framework/url_launcher_ios": b"",
            "Frameworks/url_launcher_ios.framework/Info.plist": b"",
            "Frameworks/FirebaseAnalytics.framework/FirebaseAnalytics": b"",
        }
    )
    result = FlutterAnalyzer().analyze(_app("ios"), files)
    by_name = {p.name: p for p in result.packages}
    assert set(by_name) == {"firebase_analytics", "url_launcher_ios"}
    plugin = by_name["url_launcher_ios"].evidence
    assert [(s.kind, s.location) for s in plugin] == [
        (SignalKind.PUB_PACKAGE, "Frameworks/url_launcher_ios.framework")
    ]


def test_not_flutter() -> None:
    assert not FlutterAnalyzer().detect(_app(), MemoryFiles({"lib/arm64-v8a/libfoo.so": b""}))


def test_no_snapshot_is_unreadable() -> None:
    result = FlutterAnalyzer().analyze(_app(), MemoryFiles({LIBFLUTTER: _engine()}))
    (message,) = result.unreadable
    assert message.startswith("Flutter detected (the Flutter engine), but the Dart code")
    assert "split APK" in message


@pytest.mark.parametrize(
    ("files", "packages", "why"),
    [
        # U6: a base APK of a split install has no lib/ at all
        ({"assets/flutter_assets/AssetManifest.json": b"{}"}, (), "flutter_assets"),
        ({}, ("io.flutter.embedding.android",), "io.flutter classes"),
        ({"lib/armeabi-v7a/libflutter.so": b"x"}, (), "the Flutter engine"),
        ({"lib/riscv64/libapp.so": b"x"}, (), "the Dart snapshot"),  # an ABI not in ABIS
    ],
)
def test_flutter_without_the_dart_code_is_detected_and_explained(
    files: dict[str, bytes], packages: tuple[str, ...], why: str
) -> None:
    app = AppSignals(
        AppIdentity("android", "org.example", None, None, InputKind.APK, ("base.apk",)),
        packages=tuple(CodePackage(p, 3, ("classes.dex",)) for p in packages),
    )
    memory = MemoryFiles(files)
    analyzer = FlutterAnalyzer()
    assert analyzer.detect(app, memory)
    result = analyzer.analyze(app, memory)
    if why == "the Dart snapshot":
        assert result.unreadable == ()  # the snapshot was found and read
    else:
        assert why in result.unreadable[0] and "Dart code" in result.unreadable[0]


def test_a_web_app_is_not_flutter() -> None:
    assert not FlutterAnalyzer().detect(_app(), MemoryFiles({"assets/www/index.html": b""}))
