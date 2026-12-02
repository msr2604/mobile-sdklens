"""The framework interface in core, its wiring, the Capacitor and Cordova analyzers, and the
Android file access the analyzers use."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from framework_helpers import MemoryFiles, hermes, snapshot
from helpers import aab, apk, dex, manifest_tree
from ios_helpers import framework_info, kids_game, write_app, write_ipa
from sdklens.cli.main import analyzers, extractors, main
from sdklens.core import (
    AppFiles,
    AppIdentity,
    AppSignals,
    CodePackage,
    Confidence,
    FrameworkPackage,
    FrameworkSignals,
    InputKind,
    Signal,
    SignalKind,
    analyze_frameworks,
    match,
    scan_file,
)
from sdklens.frameworks.hybrid import CapacitorAnalyzer, CordovaAnalyzer
from sdklens.inputs import binary
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.android.files import open_files
from sdklens.registry import load
from sdklens.registry.schema import Platform, Registry, Sdk, Signals


def _app(packages: tuple[str, ...] = ()) -> AppSignals:
    identity = AppIdentity("android", "com.example.app", None, None, InputKind.APK, ("a.apk",))
    return AppSignals(
        identity, packages=tuple(CodePackage(p, 3, ("classes.dex",)) for p in packages)
    )


def _registry() -> Registry:
    def sdk(sdk_id: str, packages: tuple[str, ...], lockfile: tuple[str, ...]) -> Sdk:
        return Sdk(
            id=sdk_id,
            name=sdk_id,
            category="analytics",
            platforms=(Platform.ANDROID, Platform.IOS),
            signals=Signals(android_packages=packages, lockfile_names=lockfile),
            settings=(),
            facts=(),
            owner_unknown=True,
        )

    return Registry(
        sdks=(
            sdk("sentry", ("io.sentry",), ("npm:@sentry/react-native", "pub:sentry_flutter")),
            sdk("jsonly", ("com.jsonly",), ("npm:jsonly-analytics",)),
        ),
        countries=(),
        country_lists=(),
    )


# --- scan_file ---------------------------------------------------------------------------------


def test_scan_file_limit_and_dedup() -> None:
    files = MemoryFiles({"f": b"package:a/ package:b/ package:a/" + b"z" * 100})
    pattern = re.compile(rb"package:([a-z]+)/")
    hits = scan_file(files, "f", pattern, 1000)
    assert hits.matches == ((b"a",), (b"b",))
    assert not hits.truncated
    cut = scan_file(files, "f", pattern, 12)
    assert cut.matches == ((b"a",),)
    assert cut.truncated


# --- matcher: framework packages as evidence ---------------------------------------------------


def _framework(*packages: FrameworkPackage) -> FrameworkSignals:
    return FrameworkSignals("react_native", "React Native", packages=packages)


def _npm(
    name: str, kind: SignalKind = SignalKind.NPM_PACKAGE, role: str = "dependency"
) -> FrameworkPackage:
    return FrameworkPackage("npm", name, (Signal(kind, name, "bundle"),), role=role)


def test_plugin_linked_to_native_sdk() -> None:
    fw = _framework(_npm("@sentry/react-native"), _npm("left-pad"))
    result = match(_app(("io.sentry.core",)), _registry(), [fw])
    (finding,) = result.findings
    assert finding.sdk_id == "sentry"
    assert finding.confidence is Confidence.HIGH  # classes and the npm package agree
    assert {s.kind for s in finding.evidence} == {SignalKind.CLASS_PREFIX, SignalKind.NPM_PACKAGE}
    (framework,) = result.frameworks
    links = {link.package.name: (link.sdk_id, link.native) for link in framework.links}
    assert links == {"@sentry/react-native": ("sentry", True), "left-pad": (None, False)}


def test_js_only_sdk_is_a_finding() -> None:
    result = match(_app(), _registry(), [_framework(_npm("jsonly-analytics"))])
    (finding,) = result.findings
    assert (finding.sdk_id, finding.confidence) == ("jsonly", Confidence.MEDIUM)
    assert result.frameworks[0].links[0].native is False


def test_weak_string_hit_is_low_and_framework_roles_are_not_findings() -> None:
    fw = _framework(
        _npm("jsonly-analytics", SignalKind.STRING),
        _npm("@sentry/react-native", role="framework"),
    )
    result = match(_app(), _registry(), [fw])
    assert [(f.sdk_id, f.confidence) for f in result.findings] == [("jsonly", Confidence.LOW)]
    assert result.frameworks[0].links[1].sdk_id is None


def test_framework_problems_reach_the_result() -> None:
    fw = FrameworkSignals("flutter", "Flutter", unreadable=("x: bad",), notes=("a note",))
    result = match(_app(), _registry(), [fw])
    assert "x: bad" in result.unreadable
    assert "a note" in result.notes


class _Broken:
    name = "broken"

    def detect(self, app: AppSignals, files: AppFiles) -> bool:
        return True

    def analyze(self, app: AppSignals, files: AppFiles) -> FrameworkSignals:
        raise OSError("disk on fire")


def test_a_failing_analyzer_is_unreadable_not_a_crash() -> None:
    (result,) = analyze_frameworks(_app(), MemoryFiles({}), [_Broken()])
    assert result.unreadable == ("broken files: unreadable (OSError: disk on fire)",)


# --- Capacitor and Cordova -----------------------------------------------------------------------

CAPACITOR_PLUGINS = json.dumps(
    [
        {"pkg": "@capacitor/app", "classpath": "com.capacitorjs.plugins.app.AppPlugin"},
        {"pkg": "capacitor-secure-storage", "classpath": "io.example.SecureStoragePlugin"},
        {"no": "pkg"},
    ]
).encode()

CORDOVA_PLUGINS = b"""cordova.define('cordova/plugin_list', function(require, exports, module) {
  module.exports = [
    {"id": "cordova-plugin-device.device", "file": "plugins/cordova-plugin-device/www/device.js",
     "pluginId": "cordova-plugin-device", "clobbers": ["device"]},
    {"id": "cordova-plugin-file.File", "file": "plugins/cordova-plugin-file/www/File.js",
     "pluginId": "cordova-plugin-file"}
  ];
  module.exports.metadata = {
    "cordova-plugin-device": "2.1.0",
    "cordova-plugin-file": "8.1.3",
    "cordova-plugin-whitelist": "1.3.5"
  };
});
"""


def test_capacitor_android() -> None:
    files = MemoryFiles(
        {
            "assets/capacitor.config.json": b"{}",
            "assets/capacitor.plugins.json": CAPACITOR_PLUGINS,
            "assets/public/cordova.js": b"",
            "assets/public/cordova_plugins.js": b"module.exports = [];",
        }
    )
    assert CapacitorAnalyzer().detect(_app(), files)
    assert not CordovaAnalyzer().detect(_app(), files)  # Capacitor's cordova.js is a shim
    result = CapacitorAnalyzer().analyze(_app(), files)
    assert [(p.name, p.strong) for p in result.packages] == [
        ("@capacitor/app", True),
        ("capacitor-secure-storage", True),
    ]
    assert "AppPlugin" in (result.packages[0].evidence[0].detail or "")


def test_cordova_ios_plugins_and_version() -> None:
    files = MemoryFiles(
        {
            "www/cordova.js": b"var PLATFORM_VERSION_BUILD_LABEL = '7.1.0';",
            "www/cordova_plugins.js": CORDOVA_PLUGINS,
        }
    )
    analyzer = CordovaAnalyzer()
    assert analyzer.detect(_app(), files)
    result = analyzer.analyze(_app(), files)
    assert (result.version, result.version_source) == ("7.1.0", "www/cordova.js")
    assert [(p.name, p.version) for p in result.packages] == [
        ("cordova-plugin-device", "2.1.0"),
        ("cordova-plugin-file", "8.1.3"),
        ("cordova-plugin-whitelist", "1.3.5"),
    ]


def test_capacitor_bad_json_is_unreadable() -> None:
    files = MemoryFiles({"assets/capacitor.plugins.json": b"[{"})
    result = CapacitorAnalyzer().analyze(_app(), files)
    assert result.packages == ()
    assert "not valid JSON" in result.unreadable[0]


# --- Android file access -----------------------------------------------------------------------


def test_apk_files_split_set_and_bundle(tmp_path: Path) -> None:
    base = apk(tmp_path / "base.apk", manifest_tree(), {"assets/index.android.bundle": b"js"})
    split = apk(
        tmp_path / "split_config.arm64_v8a.apk",
        manifest_tree(split="config.arm64_v8a"),
        {"lib/arm64-v8a/libapp.so": b"elf", "assets/index.android.bundle": b"other"},
    )
    with open_files([base, split], InputKind.APK_SET) as files:
        assert files.read("assets/index.android.bundle", 100) == b"js"  # the first file wins
        assert files.location("lib/arm64-v8a/libapp.so") == (
            "split_config.arm64_v8a.apk!lib/arm64-v8a/libapp.so"
        )
        assert files.read("lib/arm64-v8a/libapp.so", 2) is None  # over the limit
    bundle = aab(
        tmp_path / "app.aab",
        manifest_tree(),
        {
            "base/assets/index.android.bundle": b"js",
            "base/dex/classes.dex": b"dex",
            "base/root/META-INF/x.version": b"1",
            "feature/assets/index.android.bundle": b"feature",
        },
    )
    with open_files([bundle], InputKind.AAB) as files:
        assert {"assets/index.android.bundle", "classes.dex", "META-INF/x.version"} <= set(
            files.names
        )
        with files.open("assets/index.android.bundle") as f:
            assert f.read() == b"js"
        assert files.location("classes.dex") == "base/dex/classes.dex"


def test_extractor_hands_out_files(tmp_path: Path) -> None:
    path = apk(tmp_path / "a.apk", manifest_tree(), {"assets/x": b"1"})
    with AndroidExtractor().open_files([path], InputKind.APK) as files:
        assert files.size("assets/x") == 1


# --- end to end ----------------------------------------------------------------------------------


def _flutter_rn_apk(tmp_path: Path) -> Path:
    return apk(
        tmp_path / "app.apk",
        manifest_tree(),
        {
            "classes.dex": dex(["com.example.app.App", "io.sentry.Sentry"]),
            "assets/index.android.bundle": hermes(
                ["node_modules/@sentry/react-native/dist/assets", "hello"]
            ),
            "lib/arm64-v8a/libflutter.so": b"\0",
            "lib/arm64-v8a/libapp.so": snapshot("package:sentry_flutter/sentry_flutter.dart"),
        },
    )


def test_cli_json_and_markdown(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _flutter_rn_apk(tmp_path)
    # The shipped registry: Sentry lists io.sentry, npm:@sentry/react-native, pub:sentry_flutter.
    assert main(["scan", str(path), "--reports", ""]) == 0
    doc = json.loads(capsys.readouterr().out)
    frameworks = {f["id"]: f for f in doc["frameworks"]}
    assert set(frameworks) == {"react_native", "flutter"}
    rn = frameworks["react_native"]
    assert rn["details"]["hermes_bytecode_version"] == "96"
    (package,) = rn["packages"]
    assert package == {
        "ecosystem": "npm",
        "name": "@sentry/react-native",
        "version": None,
        "role": "dependency",
        "strength": "strong",
        "sdk_id": "sentry",
        "native_sdk_found": True,
        "evidence": [
            {
                "kind": "npm_package",
                "value": "@sentry/react-native",
                "location": "assets/index.android.bundle",
                "detail": "module path: node_modules/@sentry/react-native/dist/assets",
            }
        ],
    }
    (finding,) = [f for f in doc["findings"] if f["sdk_id"] == "sentry"]
    kinds = {e["kind"] for e in finding["evidence"]}
    assert kinds == {"class_prefix", "npm_package", "pub_package"}
    assert finding["confidence"] == "high"

    assert main(["scan", str(path), "--format", "markdown"]) == 0
    text = capsys.readouterr().out
    assert "### Framework: React Native" in text
    assert "### Framework: Flutter" in text
    assert "| `sentry_flutter` | strong | pub\\_package in `lib/arm64-v8a/libapp.so` |" in text


@pytest.mark.parametrize("as_ipa", [True, False])
def test_ios_app_through_the_whole_pipeline(tmp_path: Path, as_ipa: bool) -> None:
    files = kids_game()
    files["main.jsbundle"] = hermes(["node_modules/@sentry/react-native/x"], version=90)
    files["Frameworks/App.framework/App"] = snapshot("package:sentry_flutter/a.dart")
    files["Frameworks/App.framework/Info.plist"] = framework_info("io.flutter.app", "1.0", "App")
    if as_ipa:
        path = write_ipa(tmp_path / "KidsGame.ipa", files, "KidsGame.app")
    else:
        path = write_app(tmp_path / "KidsGame.app", files)
    app, frameworks = binary.scan_app([path], extractors(), analyzers())
    by_id = {f.id: f for f in frameworks}
    assert set(by_id) == {"react_native", "flutter"}
    assert dict(by_id["react_native"].details)["bundle"] == "main.jsbundle"
    assert [p.name for p in by_id["react_native"].packages] == ["@sentry/react-native"]
    assert [p.name for p in by_id["flutter"].packages] == ["sentry_flutter"]
    result = match(app, load(), frameworks)
    sentry = next(f for f in result.findings if f.sdk_id == "sentry")
    assert {s.kind for s in sentry.evidence} == {SignalKind.NPM_PACKAGE, SignalKind.PUB_PACKAGE}
