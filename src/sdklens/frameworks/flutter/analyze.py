"""The Flutter analyzer: lists the pub packages a Flutter app was built with.

Three sources, each naming the package exactly (PUB_PACKAGE evidence), and a fallback:

- `package:<name>/` URIs in the Dart AOT snapshot (`lib/<abi>/libapp.so` on Android,
  `Frameworks/App.framework/App` on iOS): every Dart library keeps its URI unless the app was
  built with `--obfuscate`. The snapshot is scanned in chunks, never loaded whole.
- Android: the generated plugin registrant. Flutter's GeneratedPluginRegistrant.java logs
  "Error registering plugin <pub name>, <plugin class>" for each plugin, so the DEX strings
  pair each plugin class with its pub package.
- iOS: plugin frameworks. CocoaPods builds each plugin as a framework named after its pod,
  which Flutter names after the pub package (`Frameworks/url_launcher_ios.framework`).
- Fallback, when the snapshot shows no third-party package (an App Store build, whose snapshot
  is encrypted, or a build made with `--obfuscate`): the license notices,
  `flutter_assets/NOTICES.Z`. Flutter writes one entry for every package the project resolved,
  headed by the package names, so the list survives encryption and obfuscation. It is wider
  than what was compiled in: dev and other-platform packages are there too, and the Flutter
  engine's own components (ENGINE_NOTICES, kept apart as the framework's).

Flutter's own version is not stored in the app; the Dart version that built the engine is,
as a string in libflutter.so or Flutter.framework, and is reported as a detail.
"""

from __future__ import annotations

import re
import zlib
from collections.abc import Sequence

from sdklens.core import (
    PUB,
    AppFiles,
    AppSignals,
    FrameworkPackage,
    FrameworkSignals,
    PackageRole,
    Signal,
    SignalKind,
    scan_file,
)

ID = "flutter"
NAME = "Flutter"

ABIS = ("arm64-v8a", "armeabi-v7a", "x86_64", "x86")  # the snapshot of the first one is read
IOS_SNAPSHOT = "Frameworks/App.framework/App"
IOS_ENGINE = "Frameworks/Flutter.framework/Flutter"
MAX_SCAN = 256 << 20  # bytes of one file scanned, at most
MAX_DEX_SCAN = 64 << 20

_PACKAGE_URI = re.compile(rb"package:([a-z][a-z0-9_]{0,63})/(main\.dart)?")
_REGISTRANT = re.compile(rb"Error registering plugin ([a-z][a-z0-9_]{0,63}), ([\w.$]{1,200})")
_DART_VERSION = re.compile(
    rb"(\d{1,2}\.\d{1,3}\.\d{1,3}(?:-[0-9A-Za-z.]{1,40})?) \((stable|beta|dev|main)\) \("
)
_DEX = re.compile(r"classes\d*\.dex")
_POD_NAME = re.compile(r"[a-z][a-z0-9_]*")

# Packages of the Flutter SDK itself, and the one the build generates for localizations.
FRAMEWORK_PACKAGES = frozenset(
    {
        "flutter",
        "flutter_localizations",
        "flutter_web_plugins",
        "flutter_driver",
        "flutter_test",
        "integration_test",
        "sky_engine",
    }
)
GENERATED_PACKAGES = frozenset({"flutter_gen"})

# The Flutter engine's third-party components, as the engine's LICENSE file (bundled into
# NOTICES.Z through the sky_engine package) heads them, checked against a Flutter 3 build.
# Only names that look like pub names are listed; others (abseil-cpp, libjpeg-turbo) are never
# read as packages. A component missing here is shown as a dependency: harmless, as no
# registry SDK is named after one.
ENGINE_NOTICES = frozenset(
    {
        "accessibility",
        "angle",
        "benchmark",
        "boringssl",
        "brotli",
        "ceval",
        "cpu_features",
        "dart",
        "dawn",
        "etc1",
        "etc_decoder",
        "expat",
        "ffx_spd",
        "fiat",
        "flatbuffers",
        "freetype2",
        "fuchsia_sdk",
        "glfw",
        "glslang",
        "harfbuzz",
        "icu",
        "include",
        "inja",
        "json",
        "khronos",
        "libcxx",
        "libcxxabi",
        "libjxl",
        "libpng",
        "libtess2",
        "libwebp",
        "llvm_libc",
        "perfetto",
        "rapidjson",
        "re2",
        "shaderc",
        "skia",
        "spring_animation",
        "sqlite",
        "swiftshader",
        "test_shaders",
        "tonic",
        "volk",
        "vulkan",
        "vulkan_memory_allocator",
        "web_locale_keymap",
        "web_test_fonts",
        "wuffs",
        "wycheproof_testvectors",
        "xxhash",
        "yapf",
        "yapf_diff",
        "zlib",
    }
)
NOTICES = "NOTICES.Z"
MAX_NOTICES = 16 << 20  # compressed bytes read, at most
MAX_NOTICES_TEXT = 64 << 20  # bytes of text inflated, at most
_NOTICE_SEPARATOR = "-" * 80
_PUB_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
NOTICES_DETAIL = (
    "named in the license notices (NOTICES.Z), which list every package the project resolved, "
    "dev and other-platform packages included"
)

ANDROID_ASSETS = "assets/flutter_assets/"
IOS_ASSETS = "Frameworks/App.framework/flutter_assets/"
FLUTTER_PACKAGE = "io.flutter"  # Flutter's Java embedding, in every Flutter Android app
NO_SNAPSHOT = (
    "Flutter detected ({why}), but the Dart code (libapp.so or App.framework) is not in this "
    "file, so the Dart packages cannot be listed. On Android it is usually in a split APK "
    "(config.<abi>): pass the base APK with its split APKs, or the .aab."
)

OBFUSCATED_NOTE = (
    "Flutter: Dart package names not visible in {snapshot} (encrypted, or built with "
    "--obfuscate). {source}"
)
FROM_PLUGINS = (
    "Packages listed come from plugin registration only, so Dart-only packages can be missed."
)
FROM_NOTICES = (
    "Packages listed come from the license notices (NOTICES.Z) and plugin registration; the "
    "notices name every package the project resolved, so some (dev or other-platform "
    "packages) may not be compiled in."
)


class FlutterAnalyzer:
    """Implements sdklens.core.FrameworkAnalyzer for Flutter."""

    name = ID

    def detect(self, app: AppSignals, files: AppFiles) -> bool:
        return bool(_evidence(app, files))

    def analyze(self, app: AppSignals, files: AppFiles) -> FrameworkSignals:
        found: dict[str, list[Signal]] = {}
        details: list[tuple[str, str]] = []
        unreadable: list[str] = []
        notes: list[str] = []
        app_packages: set[str] = set()

        snapshot = _android_lib(files, "libapp.so") or (
            IOS_SNAPSHOT if IOS_SNAPSHOT in files.names else None
        )
        engine = _android_lib(files, "libflutter.so") or (
            IOS_ENGINE if IOS_ENGINE in files.names else None
        )
        if engine is not None:
            dart = _dart_version(files, engine)
            if dart:
                details.append(("dart_version", dart))
        if snapshot is None:
            unreadable.append(NO_SNAPSHOT.format(why=", ".join(_evidence(app, files))))
        else:
            where = files.location(snapshot)
            details.append(("snapshot", where))
            hits = scan_file(files, snapshot, _PACKAGE_URI, MAX_SCAN)
            if hits.truncated:
                unreadable.append(
                    f"{where}: only the first {MAX_SCAN >> 20} MiB were scanned for package names"
                )
            for name_b, main in hits.matches:
                name = name_b.decode("ascii")
                if main:
                    app_packages.add(name)
                found.setdefault(name, []).append(
                    Signal(SignalKind.PUB_PACKAGE, name, where, "package: URI in the Dart snapshot")
                )
            third_party = [n for n in found if _role(n, app_packages) is PackageRole.DEPENDENCY]
            if not third_party:
                notices = _notices(files, unreadable)
                for name, signal in notices:
                    found.setdefault(name, []).append(signal)
                source = FROM_NOTICES if notices else FROM_PLUGINS
                notes.append(OBFUSCATED_NOTE.format(snapshot=where, source=source))
        for name, signal in _registrant(files, unreadable):
            found.setdefault(name, []).append(signal)
        for name, signal in _plugin_frameworks(files):
            found.setdefault(name, []).append(signal)

        packages = tuple(
            FrameworkPackage(
                PUB, name, tuple(dict.fromkeys(signals)), role=_role(name, app_packages)
            )
            for name, signals in sorted(found.items())
        )
        return FrameworkSignals(
            ID,
            NAME,
            details=tuple(details),
            packages=packages,
            unreadable=tuple(unreadable),
            notes=tuple(notes),
        )


def _role(name: str, app_packages: set[str]) -> PackageRole:
    if name in FRAMEWORK_PACKAGES or name in ENGINE_NOTICES:
        return PackageRole.FRAMEWORK
    if name in GENERATED_PACKAGES:
        return PackageRole.GENERATED
    if name in app_packages:
        return PackageRole.APP
    return PackageRole.DEPENDENCY


def _evidence(app: AppSignals, files: AppFiles) -> list[str]:
    """What shows the app is built with Flutter, in plain words; empty when nothing does.
    The engine or the Dart snapshot in any ABI folder (of any split APK given), the Flutter
    assets folder, or Flutter's Java classes in the DEX code."""
    found = []
    if _android_lib(files, "libflutter.so") or IOS_ENGINE in files.names:
        found.append("the Flutter engine")
    if _android_lib(files, "libapp.so") or IOS_SNAPSHOT in files.names:
        found.append("the Dart snapshot")
    if any(n.startswith((ANDROID_ASSETS, IOS_ASSETS)) for n in files.names):
        found.append("flutter_assets")
    if any(
        p.name == FLUTTER_PACKAGE or p.name.startswith(FLUTTER_PACKAGE + ".") for p in app.packages
    ):
        found.append("io.flutter classes")
    return found


def _android_lib(files: AppFiles, lib: str) -> str | None:
    """lib/<abi>/<lib>, the first ABI of ABIS, else any other ABI folder."""
    for abi in ABIS:
        name = f"lib/{abi}/{lib}"
        if name in files.names:
            return name
    for name in sorted(files.names):
        parts = name.split("/")
        if len(parts) == 3 and parts[0] == "lib" and parts[2] == lib:
            return name
    return None


def _dart_version(files: AppFiles, engine: str) -> str | None:
    hits = scan_file(files, engine, _DART_VERSION, MAX_SCAN)
    versions = sorted({f"{v.decode()} ({channel.decode()})" for v, channel in hits.matches})
    return versions[0] if len(versions) == 1 else None


def _registrant(files: AppFiles, unreadable: list[str]) -> list[tuple[str, Signal]]:
    out = []
    dex_files: Sequence[str] = sorted(n for n in files.names if _DEX.fullmatch(n))
    for dex in dex_files:
        hits = scan_file(files, dex, _REGISTRANT, MAX_DEX_SCAN)
        if hits.truncated:
            unreadable.append(f"{files.location(dex)}: larger than {MAX_DEX_SCAN >> 20} MiB")
        for name_b, cls in hits.matches:
            name = name_b.decode("ascii")
            detail = f"GeneratedPluginRegistrant registers {cls.decode('ascii')}"
            out.append((name, Signal(SignalKind.PUB_PACKAGE, name, files.location(dex), detail)))
    return out


def _notices(files: AppFiles, unreadable: list[str]) -> list[tuple[str, Signal]]:
    """The package names heading the entries of flutter_assets/NOTICES.Z (gzip or zlib text,
    entries split by a line of 80 hyphens, each headed by its package names, one a line, up to
    a blank line). Only names that look like pub package names are kept."""
    name = next(
        (p + NOTICES for p in (ANDROID_ASSETS, IOS_ASSETS) if p + NOTICES in files.names), None
    )
    if name is None:
        return []
    where = files.location(name)
    data = files.read(name, MAX_NOTICES)
    if data is None:
        unreadable.append(f"{where}: larger than {MAX_NOTICES >> 20} MiB; not read")
        return []
    inflate = zlib.decompressobj(zlib.MAX_WBITS | 32)  # gzip or zlib header
    try:
        text = inflate.decompress(data, MAX_NOTICES_TEXT)
    except zlib.error as e:
        unreadable.append(f"{where}: not readable ({e})")
        return []
    if inflate.unconsumed_tail:
        unreadable.append(f"{where}: only the first {MAX_NOTICES_TEXT >> 20} MiB of text read")
    names: list[str] = []
    entries = text.decode("utf-8", "replace").replace("\r\n", "\n").split(_NOTICE_SEPARATOR)
    for entry in entries:
        for line in entry.lstrip("\n").split("\n"):
            line = line.strip()
            if not line:
                break
            if _PUB_NAME.fullmatch(line):
                names.append(line)
    return [
        (n, Signal(SignalKind.PUB_PACKAGE, n, where, NOTICES_DETAIL)) for n in dict.fromkeys(names)
    ]


def _plugin_frameworks(files: AppFiles) -> list[tuple[str, Signal]]:
    """iOS plugin frameworks: Frameworks/<pub name>.framework, lower case with underscores
    (frameworks of native SDKs and Apple's are named in CamelCase)."""
    out = []
    seen = set()
    for name in files.names:
        parts = name.split("/")
        if len(parts) < 3 or parts[0] != "Frameworks" or not parts[1].endswith(".framework"):
            continue
        stem = parts[1].removesuffix(".framework")
        if stem in seen or not _POD_NAME.fullmatch(stem):
            continue
        seen.add(stem)
        signal = Signal(
            SignalKind.PUB_PACKAGE,
            stem,
            f"Frameworks/{parts[1]}",
            "plugin framework, named after its pub package",
        )
        out.append((stem, signal))
    return sorted(out, key=lambda x: x[0])
