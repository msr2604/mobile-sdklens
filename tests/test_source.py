"""The source input (inputs.source): dependency file parsers, the project walk, code settings.

Fixtures are small, written by hand after each format's documentation."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from sdklens.core import UnsupportedInputError
from sdklens.core.source import CodeQuery, Dependency, Ecosystem, Scope
from sdklens.inputs import source
from sdklens.inputs.source import code, dart, gradle, ios, js, tree, yamlish

FIXTURES = Path(__file__).parent / "fixtures" / "source"


def _by_name(deps: list[Dependency]) -> dict[str, Dependency]:
    return {d.name: d for d in deps}


# --- yamlish -------------------------------------------------------------------------------


def test_yamlish_reads_the_subset() -> None:
    text = """# comment
name: app  # trailing comment
quoted: "a: b # not a comment"
single: 'it''s'
empty_map: {}
flow: [a, "b c"]
nested:
  child:
    leaf: 1
list:
- one
- key: value
  other: x
indented:
  - "Name (1.0)":
    - Dep
  - Plain (2.0)
block: |
  line one
  line two
after: done
"""
    data = yamlish.loads(text)
    assert data["name"] == "app"
    assert data["quoted"] == "a: b # not a comment"
    assert data["single"] == "it's"
    assert data["empty_map"] == {}
    assert data["flow"] == ["a", "b c"]
    assert data["nested"] == {"child": {"leaf": "1"}}
    assert data["list"] == ["one", {"key": "value", "other": "x"}]
    assert data["indented"] == [{"Name (1.0)": ["Dep"]}, "Plain (2.0)"]
    assert data["block"] == "line one\nline two"
    assert data["after"] == "done"


def test_yamlish_rejects_bad_indentation() -> None:
    with pytest.raises(yamlish.YamlError):
        yamlish.loads("a: 1\n    b: 2\n")


# --- Gradle --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("configuration", "expected"),
    [
        ("implementation", (Scope.RUNTIME, None)),
        ("api", (Scope.RUNTIME, None)),
        ("runtimeOnly", (Scope.RUNTIME, None)),
        ("releaseImplementation", (Scope.RUNTIME, None)),
        ("fdroidImplementation", (Scope.RUNTIME, "fdroid")),
        ("playReleaseImplementation", (Scope.RUNTIME, "play")),
        ("debugImplementation", (Scope.DEBUG, None)),
        ("testImplementation", (Scope.TEST, None)),
        ("androidTestImplementation", (Scope.TEST, None)),
        ("testDebugImplementation", (Scope.TEST, None)),
        ("compileOnly", (Scope.BUILD, None)),
        ("kapt", (Scope.BUILD, None)),
        ("kaptTest", (Scope.BUILD, None)),
        ("ksp", (Scope.BUILD, None)),
        ("annotationProcessor", (Scope.BUILD, None)),
        ("classpath", (Scope.BUILD, None)),
        ("namespace", None),
        ("id", None),
        ("exclude", None),
    ],
)
def test_gradle_configurations(configuration: str, expected: object) -> None:
    assert gradle.classify(configuration) == expected


def test_gradle_classpath_configurations() -> None:
    assert gradle.classify_classpath("releaseRuntimeClasspath") == (Scope.TRANSITIVE, None)
    assert gradle.classify_classpath("fdroidReleaseRuntimeClasspath") == (
        Scope.TRANSITIVE,
        "fdroid",
    )
    assert gradle.classify_classpath("debugRuntimeClasspath")[0] is Scope.DEBUG
    assert gradle.classify_classpath("releaseUnitTestRuntimeClasspath")[0] is Scope.TEST
    assert gradle.classify_classpath("releaseCompileClasspath")[0] is Scope.BUILD


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "com.google.firebase:firebase-analytics:22.1.2",
            ("com.google.firebase:firebase-analytics", "22.1.2"),
        ),
        ("junit:junit:4.13.2", ("junit:junit", "4.13.2")),
        ("commons-io:commons-io:2.11.0", ("commons-io:commons-io", "2.11.0")),
        ("com.example:lib:1.0@aar", ("com.example:lib", "1.0")),
        ("com.example:lib", ("com.example:lib", None)),
        ("https://example.com/x:y", None),
        ("!.svn:!.git", None),
        ("plain text", None),
    ],
)
def test_maven_coordinates(text: str, expected: object) -> None:
    assert gradle.parse_coordinate(text) == expected


def test_strip_comments_keeps_offsets_and_masks_strings() -> None:
    text = "a // x { y\nb /* {\n} */ \"c { d\" 'e'"
    clean, masked = gradle.strip_comments(text)
    assert len(clean) == len(masked) == len(text)
    assert "{" not in clean.split("\n")[0]
    assert clean.count("\n") == text.count("\n")
    assert '"c { d"' in clean
    assert "{" not in masked


def _catalog() -> gradle.Catalog:
    text = (FIXTURES / "android_app" / "gradle" / "libs.versions.toml").read_text()
    return gradle.parse_catalog(text, "gradle/libs.versions.toml")


def test_version_catalog() -> None:
    catalog = _catalog()
    assert catalog.name == "libs"
    assert catalog.libraries["appsflyer"][:2] == ("com.appsflyer:af-android-sdk", "6.15.0")
    assert catalog.libraries["firebase.bom"][:2] == ("com.google.firebase:firebase-bom", "33.5.1")
    assert catalog.libraries["firebase.analytics"][:2] == (
        "com.google.firebase:firebase-analytics",
        None,
    )
    assert catalog.libraries["junit"][:2] == ("junit:junit", "4.13.2")
    assert catalog.libraries["appsflyer"][2] > 0  # the line, for the report
    assert catalog.bundles["firebase"] == ["firebase.analytics", "firebase.crashlytics"]


def test_kotlin_build_file() -> None:
    catalog = _catalog()
    text = (FIXTURES / "android_app" / "app" / "build.gradle.kts").read_text()
    values = {"okhttpVersion": "4.12.0"}
    gradle.variables(text, values)
    parsed = gradle.parse_build_file(text, "app/build.gradle.kts", {"libs": catalog}, values)
    deps = _by_name(parsed.dependencies)
    assert deps["com.google.android.gms:play-services-ads"].version == "23.4.0"
    assert deps["com.google.android.gms:play-services-ads"].location == "app/build.gradle.kts:19"
    assert deps["io.sentry:sentry-android"].version == "7.14.0"  # $sentryVersion
    assert deps["com.squareup.okhttp3:okhttp"].version == "4.12.0"  # ${okhttpVersion}
    assert deps["com.google.firebase:firebase-bom"].scope is Scope.BOM
    assert deps["com.google.firebase:firebase-analytics"].scope is Scope.RUNTIME  # bundle
    assert deps["com.google.firebase:firebase-crashlytics"].how == "build file, catalog libs"
    assert deps["com.appsflyer:af-android-sdk"].version == "6.15.0"
    assert deps["com.revenuecat.purchases:purchases"].flavor == "play"
    assert deps["com.squareup.leakcanary:leakcanary-android"].scope is Scope.DEBUG
    assert deps["junit:junit"].scope is Scope.TEST
    assert deps["com.google.dagger:dagger-compiler"].scope is Scope.BUILD
    assert deps["com.onesignal:OneSignal"].conditional
    assert not deps["com.appsflyer:af-android-sdk"].conditional
    assert "com.facebook.android:facebook-android-sdk" not in deps  # commented out
    assert parsed.local_files
    assert parsed.application_id == "com.example.app"
    assert parsed.version_name == "2.3.1"
    assert "mixpanel" in {k.split(".")[0] for k in catalog.libraries}
    assert "mixpanel" not in catalog.used
    leftovers = _by_name(gradle.catalog_leftovers([catalog]))
    assert leftovers["com.mixpanel.android:mixpanel-android"].scope is Scope.UNREFERENCED


def test_groovy_build_file_map_notation_and_buildscript() -> None:
    text = """
buildscript {
    dependencies { classpath "com.google.gms:google-services:4.4.2" }
}
ext {
    countlyVersion = '24.7.0'
}
dependencies {
    implementation group: 'ly.count.android', name: 'sdk', version: "$countlyVersion"
    fdroidImplementation 'org.acra:acra-core:5.11.3'
    compileOnly 'com.google.android.wearable:wearable:2.9.0'
}
"""
    values: dict[str, str] = {}
    gradle.variables(text, values)
    deps = _by_name(gradle.parse_build_file(text, "app/build.gradle", {}, values).dependencies)
    assert deps["ly.count.android:sdk"].version == "24.7.0"
    assert deps["com.google.gms:google-services"].scope is Scope.BUILD
    assert deps["org.acra:acra-core"].flavor == "fdroid"
    assert deps["com.google.android.wearable:wearable"].scope is Scope.BUILD


def test_unknown_variable_leaves_the_version_out() -> None:
    text = 'dependencies { implementation "com.example:lib:$unknown" }'
    deps = gradle.parse_build_file(text, "b.gradle", {}, {}).dependencies
    assert [(d.name, d.version) for d in deps] == [("com.example:lib", None)]


def test_kotlin_multiplatform_source_sets() -> None:
    text = (FIXTURES / "android_app" / "shared" / "build.gradle.kts").read_text()
    deps = _by_name(gradle.parse_build_file(text, "shared/build.gradle.kts", {}, {}).dependencies)
    assert deps["io.ktor:ktor-client-core"].scope is Scope.RUNTIME
    assert deps["io.ktor:ktor-client-core"].platform == "android"
    assert deps["org.jetbrains.kotlin:kotlin-test"].scope is Scope.TEST
    assert deps["com.revenuecat.purchases:purchases-kmp-core"].platform == "ios"
    assert deps["com.mixpanel.android:mixpanel-android"].scope is Scope.OTHER_PLATFORM


def test_build_tool_folders_do_not_ship() -> None:
    text = 'dependencies { implementation("com.android.tools.build:gradle:8.7.0") }'
    deps = gradle.parse_build_file(text, "build-logic/convention/build.gradle.kts", {}, {})
    assert deps.dependencies[0].scope is Scope.BUILD


def test_gradle_lockfile() -> None:
    text = (FIXTURES / "android_app" / "app" / "gradle.lockfile").read_text()
    deps = _by_name(gradle.parse_lockfile(text, "app/gradle.lockfile"))
    ads = deps["com.google.android.gms:play-services-ads"]
    assert ads.locked and ads.version == "23.4.0" and ads.scope is Scope.TRANSITIVE
    assert ads.location == "app/gradle.lockfile:4"
    assert deps["com.squareup.leakcanary:leakcanary-android"].scope is Scope.DEBUG
    assert "empty" not in deps


def test_legacy_per_configuration_lockfile() -> None:
    deps = gradle.parse_lockfile(
        "# comment\ncom.example:a:1.0\n",
        "gradle/dependency-locks/releaseRuntimeClasspath.lockfile",
        configuration="releaseRuntimeClasspath",
    )
    assert [(d.name, d.scope) for d in deps] == [("com.example:a", Scope.TRANSITIVE)]


def test_buildscript_lockfile_is_build_tooling() -> None:
    deps = gradle.parse_lockfile(
        "com.android.tools.build:gradle:8.7.0=classpath\n", "buildscript-gradle.lockfile"
    )
    assert deps[0].scope is Scope.BUILD


def test_gradle_dependency_report() -> None:
    text = (FIXTURES / "gradle-dependencies.txt").read_text()
    deps, notes = tree.parse_tree(text, "deps.txt")
    by = _by_name(deps)
    ads = by["com.google.android.gms:play-services-ads"]
    assert ads.locked and ads.direct and ads.scope is Scope.RUNTIME
    assert ads.configuration == "releaseRuntimeClasspath"  # the resolved one wins over (n)
    ident = by["com.google.android.gms:play-services-ads-identifier"]
    assert ident.version == "18.1.0" and ident.scope is Scope.TRANSITIVE and not ident.direct
    assert by["org.jetbrains.kotlin:kotlin-stdlib"].version == "2.0.21"
    assert by["com.google.firebase:firebase-crashlytics"].version == "19.2.1"
    assert by["io.sentry:sentry-android"].version == "7.14.0"
    assert "com.google.firebase:firebase-analytics" not in by  # (c): a constraint only
    assert by["com.google.firebase:firebase-bom"].ships
    assert by["com.mixpanel.android:mixpanel-android"].scope is Scope.TEST
    assert by["com.example:missing"].version == "1.0"
    assert notes == []


def test_gradle_report_without_runtime_classpath_uses_compile_classpath() -> None:
    text = "releaseCompileClasspath - x\n\\--- com.example:a:1.0\n"
    deps, notes = tree.parse_tree(text, "deps.txt")
    assert deps[0].ships and notes


# --- iOS -----------------------------------------------------------------------------------

PODFILE_LOCK = """PODS:
  - Firebase/Analytics (10.29.0):
    - Firebase/Core
  - Firebase/Core (10.29.0):
    - FirebaseAnalytics (~> 10.29.0)
  - FirebaseAnalytics (10.29.0)
  - "GoogleUtilities/AppDelegateSwizzler (7.13.3)":
    - GoogleUtilities/Environment
  - Google-Mobile-Ads-SDK (11.10.0)

DEPENDENCIES:
  - Firebase/Analytics
  - Google-Mobile-Ads-SDK (~> 11.0)

SPEC REPOS:
  trunk:
    - Firebase
    - FirebaseAnalytics
    - Google-Mobile-Ads-SDK
    - GoogleUtilities

SPEC CHECKSUMS:
  Firebase: 98e6bf5278170668a7983e12971a66b2cd57fc8c

PODFILE CHECKSUM: 0b3c5c3e9b7e7f6a8d5c3b2a1f0e9d8c7b6a5f4e

COCOAPODS: 1.15.2
"""


def test_podfile_lock() -> None:
    deps = _by_name(ios.parse_podfile_lock(PODFILE_LOCK, "ios/Podfile.lock"))
    assert deps["Firebase/Analytics"].version == "10.29.0"
    assert deps["Firebase/Analytics"].direct
    assert deps["FirebaseAnalytics"].scope is Scope.TRANSITIVE
    assert deps["GoogleUtilities/AppDelegateSwizzler"].version == "7.13.3"
    assert deps["Google-Mobile-Ads-SDK"].scope is Scope.RUNTIME
    assert deps["Google-Mobile-Ads-SDK"].location == "ios/Podfile.lock:9"
    assert all(d.platform == "ios" and d.locked for d in deps.values())


def test_podfile_lock_without_pods_is_an_error() -> None:
    with pytest.raises(ValueError):
        ios.parse_podfile_lock("COCOAPODS: 1.15.2\n", "Podfile.lock")


PACKAGE_RESOLVED_V1 = {
    "object": {
        "pins": [
            {
                "package": "Sentry",
                "repositoryURL": "https://github.com/getsentry/sentry-cocoa.git",
                "state": {"branch": None, "revision": "abc", "version": "8.36.0"},
            }
        ]
    },
    "version": 1,
}
PACKAGE_RESOLVED_V2 = {
    "pins": [
        {
            "identity": "sentry-cocoa",
            "kind": "remoteSourceControl",
            "location": "https://github.com/getsentry/sentry-cocoa",
            "state": {"revision": "abc", "version": "8.36.0"},
        },
        {
            "identity": "local-branch",
            "kind": "remoteSourceControl",
            "location": "https://github.com/example/local-branch.git",
            "state": {"branch": "main", "revision": "def"},
        },
    ],
    "version": 2,
}


@pytest.mark.parametrize(
    "doc",
    [
        PACKAGE_RESOLVED_V1,
        PACKAGE_RESOLVED_V2,
        {"originHash": "123", **PACKAGE_RESOLVED_V2, "version": 3},
    ],
)
def test_package_resolved_versions(doc: dict[str, object]) -> None:
    text = json.dumps(doc, indent=2)
    deps = _by_name(ios.parse_package_resolved(text, "Package.resolved"))
    assert deps["sentry-cocoa"].version == "8.36.0"
    assert deps["sentry-cocoa"].ecosystem is Ecosystem.SPM
    if "local-branch" in deps:
        assert deps["local-branch"].version is None


def test_package_resolved_unknown_version() -> None:
    with pytest.raises(ValueError):
        ios.parse_package_resolved('{"version": 9, "pins": []}', "Package.resolved")


def test_cartfile_resolved() -> None:
    text = (
        'github "getsentry/sentry-cocoa" "8.36.0"\n'
        'git "https://example.com/team/Thing.git" "v1.2.0"\n'
        'binary "https://dl.google.com/x/GoogleMobileAds.json" "11.10.0"\n'
    )
    deps = ios.parse_cartfile_resolved(text, "Cartfile.resolved")
    assert [(d.name, d.version) for d in deps] == [
        ("getsentry/sentry-cocoa", "8.36.0"),
        ("Thing", "1.2.0"),
        ("GoogleMobileAds", "11.10.0"),
    ]


# --- Flutter -------------------------------------------------------------------------------

PUBSPEC_LOCK = """# Generated by pub
# See https://dart.dev/tools/pub/glossary#lockfile
packages:
  async:
    dependency: transitive
    description:
      name: async
      sha256: "947bfcf187f74dbc5e146c9eb9c0f10c9f8b30743e341481c1e2ed3ecc18c20c"
      url: "https://pub.dev"
    source: hosted
    version: "2.11.0"
  flutter:
    dependency: "direct main"
    description: flutter
    source: sdk
    version: "0.0.0"
  flutter_lints:
    dependency: "direct dev"
    description:
      name: flutter_lints
      url: "https://pub.dev"
    source: hosted
    version: "4.0.0"
  sentry_flutter:
    dependency: "direct main"
    description:
      name: sentry_flutter
      url: "https://pub.dev"
    source: hosted
    version: "8.9.0"
sdks:
  dart: ">=3.4.0 <4.0.0"
  flutter: ">=3.22.0"
"""


def test_pubspec_lock() -> None:
    deps = _by_name(dart.parse_pubspec_lock(PUBSPEC_LOCK, "pubspec.lock"))
    assert "flutter" not in deps  # from the SDK
    assert deps["sentry_flutter"].version == "8.9.0"
    assert deps["sentry_flutter"].scope is Scope.RUNTIME and deps["sentry_flutter"].direct
    assert deps["sentry_flutter"].location == "pubspec.lock:24"
    assert deps["flutter_lints"].scope is Scope.DEV and not deps["flutter_lints"].ships
    assert deps["async"].scope is Scope.TRANSITIVE and deps["async"].ships


def test_pubspec_yaml() -> None:
    text = """name: example_app
description: An app.
version: 1.4.2+17

environment:
  sdk: ">=3.4.0 <4.0.0"

dependencies:
  flutter:
    sdk: flutter
  google_mobile_ads: ^5.1.0
  firebase_analytics:
    version: ^11.0.0
  local_thing:
    path: ../local_thing

dev_dependencies:
  flutter_test:
    sdk: flutter
  flutter_lints: ^4.0.0
"""
    deps, name, version = dart.parse_pubspec_yaml(text, "pubspec.yaml")
    by = _by_name(deps)
    assert name == "example_app" and version == "1.4.2"
    assert set(by) == {"google_mobile_ads", "firebase_analytics", "local_thing", "flutter_lints"}
    assert by["google_mobile_ads"].version == "^5.1.0" and not by["google_mobile_ads"].locked
    assert by["firebase_analytics"].version == "^11.0.0"
    assert by["flutter_lints"].scope is Scope.DEV


# --- JavaScript ----------------------------------------------------------------------------

PACKAGE_JSON = json.dumps(
    {
        "name": "rn-app",
        "version": "1.0.0",
        "dependencies": {"react-native": "0.75.0", "@sentry/react-native": "^5.30.0"},
        "devDependencies": {"jest": "^29.0.0", "react-native-appsflyer": "^6.15.0"},
    },
    indent=2,
)


def _root() -> js.PackageJson:
    return js.read_package_json(PACKAGE_JSON)


def test_package_json() -> None:
    deps = _by_name(js.package_json_dependencies(_root(), PACKAGE_JSON, "package.json"))
    assert deps["@sentry/react-native"].scope is Scope.RUNTIME
    assert deps["@sentry/react-native"].location == "package.json:6"
    assert deps["jest"].scope is Scope.DEV


def test_package_lock_v3() -> None:
    text = json.dumps(
        {
            "name": "rn-app",
            "lockfileVersion": 3,
            "requires": True,
            "packages": {
                "": {"name": "rn-app", "dependencies": {"@sentry/react-native": "^5.30.0"}},
                "node_modules/@sentry/react-native": {"version": "5.30.0"},
                "node_modules/@sentry/core": {"version": "8.30.0"},
                "node_modules/jest": {"version": "29.7.0", "dev": True},
                "node_modules/a/node_modules/@sentry/core": {"version": "7.0.0"},
                "packages/local": {"version": "1.0.0"},
                "node_modules/local": {"resolved": "packages/local", "link": True},
            },
        },
        indent=2,
    )
    deps = js.parse_package_lock(text, "package-lock.json", None)
    found = {(d.name, d.version): d for d in deps}
    assert found[("@sentry/react-native", "5.30.0")].scope is Scope.RUNTIME
    assert found[("@sentry/core", "8.30.0")].scope is Scope.TRANSITIVE
    assert ("@sentry/core", "7.0.0") in found
    assert found[("jest", "29.7.0")].scope is Scope.DEV
    assert not any(d.name == "local" for d in deps)


def test_package_lock_v1() -> None:
    text = json.dumps(
        {
            "name": "rn-app",
            "lockfileVersion": 1,
            "dependencies": {
                "@sentry/react-native": {
                    "version": "5.30.0",
                    "requires": {"@sentry/core": "8.30.0"},
                    "dependencies": {"@sentry/core": {"version": "8.30.0"}},
                },
                "jest": {"version": "29.7.0", "dev": True},
            },
        }
    )
    deps = {d.name: d for d in js.parse_package_lock(text, "package-lock.json", _root())}
    assert deps["@sentry/react-native"].scope is Scope.RUNTIME
    assert deps["@sentry/core"].scope is Scope.TRANSITIVE
    assert deps["jest"].scope is Scope.DEV


def test_yarn_lock_classic() -> None:
    text = """# THIS IS AN AUTOGENERATED FILE. DO NOT EDIT THIS FILE DIRECTLY.
# yarn lockfile v1


"@sentry/react-native@^5.30.0":
  version "5.30.0"
  resolved "https://registry.yarnpkg.com/@sentry/react-native/-/react-native-5.30.0.tgz"
  integrity sha512-abc
  dependencies:
    "@sentry/core" "8.30.0"

react-native-appsflyer@^6.15.0, react-native-appsflyer@^6.0.0:
  version "6.15.1"
  resolved "https://registry.yarnpkg.com/react-native-appsflyer/-/x.tgz"
"""
    deps = _by_name(js.parse_yarn_lock(text, "yarn.lock", _root()))
    assert deps["@sentry/react-native"].version == "5.30.0"
    assert deps["@sentry/react-native"].scope is Scope.RUNTIME
    assert deps["@sentry/react-native"].location == "yarn.lock:5"
    assert deps["react-native-appsflyer"].version == "6.15.1"
    assert deps["react-native-appsflyer"].scope is Scope.DEV  # a devDependency


def test_yarn_lock_berry() -> None:
    text = """# This file is generated by running "yarn install" inside your project.
# Manual changes might be lost - proceed with caution!

__metadata:
  version: 8
  cacheKey: 10c0

"@sentry/react-native@npm:^5.30.0":
  version: 5.30.0
  resolution: "@sentry/react-native@npm:5.30.0"
  dependencies:
    "@sentry/core": "npm:8.30.0"
  checksum: 10c0/abc
  languageName: node
  linkType: hard

"rn-app@workspace:.":
  version: 0.0.0-use.local
  resolution: "rn-app@workspace:."
  languageName: unknown
  linkType: soft
"""
    deps = js.parse_yarn_lock(text, "yarn.lock", None)
    assert [(d.name, d.version) for d in deps] == [("@sentry/react-native", "5.30.0")]


def test_pnpm_lock_v9() -> None:
    text = """lockfileVersion: '9.0'

settings:
  autoInstallPeers: true

importers:

  .:
    dependencies:
      '@sentry/react-native':
        specifier: ^5.30.0
        version: 5.30.0(react@18.3.1)
    devDependencies:
      jest:
        specifier: ^29.0.0
        version: 29.7.0

packages:

  '@sentry/react-native@5.30.0':
    resolution: {integrity: sha512-abc}

  jest@29.7.0:
    resolution: {integrity: sha512-def}

  '@sentry/core@8.30.0':
    resolution: {integrity: sha512-ghi}

snapshots:

  '@sentry/react-native@5.30.0(react@18.3.1)':
    dependencies:
      '@sentry/core': 8.30.0
"""
    deps = _by_name(js.parse_pnpm_lock(text, "pnpm-lock.yaml", None))
    assert deps["@sentry/react-native"].version == "5.30.0"
    assert deps["@sentry/react-native"].scope is Scope.RUNTIME
    assert deps["jest"].scope is Scope.DEV
    assert deps["@sentry/core"].scope is Scope.TRANSITIVE


def test_pnpm_lock_v6() -> None:
    text = """lockfileVersion: '6.0'

dependencies:
  react-native-appsflyer:
    specifier: ^6.15.0
    version: 6.15.1

packages:

  /react-native-appsflyer@6.15.1:
    resolution: {integrity: sha512-abc}
    dev: false

  /@babel/core@7.25.2:
    resolution: {integrity: sha512-def}
    dev: true
"""
    deps = _by_name(js.parse_pnpm_lock(text, "pnpm-lock.yaml", None))
    assert deps["react-native-appsflyer"].scope is Scope.RUNTIME
    assert deps["@babel/core"].version == "7.25.2"
    assert deps["@babel/core"].scope is Scope.DEV


def test_cordova_config_and_plugin_xml() -> None:
    config = """<?xml version='1.0' encoding='utf-8'?>
<widget id="com.example.app" version="1.0.0" xmlns="http://www.w3.org/ns/widgets">
    <!-- <plugin name="cordova-plugin-old" spec="1.0.0" /> -->
    <plugin name="cordova-plugin-firebasex" spec="^16.5.0" />
</widget>
"""
    deps = js.parse_config_xml(config, "config.xml")
    assert [(d.name, d.version, d.location) for d in deps] == [
        ("cordova-plugin-firebasex", "^16.5.0", "config.xml:4")
    ]
    plugin = """<?xml version="1.0" encoding="UTF-8"?>
<plugin xmlns="http://apache.org/cordova/ns/plugins/1.0" id="admob-plus-cordova" version="2.0.0">
  <platform name="android">
    <framework src="com.google.android.gms:play-services-ads:23.4.0" />
    <!-- <framework src="com.example:old:1.0" /> -->
    <framework src="src/android/build.gradle" custom="true" type="gradleReference" />
  </platform>
  <platform name="ios">
    <podspec>
      <pods use-frameworks="true">
        <pod name="Google-Mobile-Ads-SDK" spec="~> 11.10.0" />
      </pods>
    </podspec>
  </platform>
</plugin>
"""
    assert js.plugin_id(plugin) == "admob-plus-cordova"
    found = {(d.ecosystem, d.name, d.platform) for d in js.parse_plugin_xml(plugin, "plugin.xml")}
    assert found == {
        (Ecosystem.MAVEN, "com.google.android.gms:play-services-ads", "android"),
        (Ecosystem.POD, "Google-Mobile-Ads-SDK", "ios"),
    }


# --- code settings -------------------------------------------------------------------------

ADS_QUERY = CodeQuery(
    "google_mobile_ads", "setTagForChildDirectedTreatment", ("com.google.android.gms.ads",)
)


@pytest.mark.parametrize(
    ("line", "value"),
    [
        (
            ".setTagForChildDirectedTreatment(RequestConfiguration.TAG_TRUE)",
            "RequestConfiguration.TAG_TRUE",
        ),
        (".setTagForChildDirectedTreatment(1)", "1"),
        (".setTagForChildDirectedTreatment(true)", "true"),
        ('.setTagForChildDirectedTreatment("yes")', '"yes"'),
        (".setTagForChildDirectedTreatment(flag)", None),
        (".setTagForChildDirectedTreatment(compute(x), y)", None),
        (".setTagForChildDirectedTreatment()", code.CALLED),
        ("config.setTagForChildDirectedTreatment = false", "false"),
    ],
)
def test_code_values(line: str, value: str | None) -> None:
    text = f"import com.google.android.gms.ads.RequestConfiguration\n\nval c = x{line}\n"
    hits = code.search(text, "A.kt", [ADS_QUERY])
    assert [(h.location, h.value) for h in hits] == [("A.kt:3", value)]


def test_code_needs_an_anchor_and_skips_comments() -> None:
    assert code.search("x.setTagForChildDirectedTreatment(1)\n", "A.kt", [ADS_QUERY]) == []
    text = "import com.google.android.gms.ads.X\n// setTagForChildDirectedTreatment(1)\n"
    assert code.search(text, "A.kt", [ADS_QUERY]) == []
    text = "import com.google.android.gms.ads.X\nsetTagForChildDirectedTreatmentX(1)\n"
    assert code.search(text, "A.kt", [ADS_QUERY]) == []


@pytest.mark.parametrize(
    "line",
    [
        'val doc = "call setTagForChildDirectedTreatment(true) for kids"',
        "val c = 'x' // then setTagForChildDirectedTreatment(true)",
        "/* was: setTagForChildDirectedTreatment(true) */ val c = 1",
        "/* a block\n   setTagForChildDirectedTreatment(true)\n*/",
        'val doc = """\n  setTagForChildDirectedTreatment(true)\n"""',
        "const doc = `use setTagForChildDirectedTreatment(true)`;",
        'log("it\\"s setTagForChildDirectedTreatment(true)")',
        "import com.vendor.setTagForChildDirectedTreatment",
    ],
)
def test_code_in_strings_comments_and_imports_is_not_a_call(line: str) -> None:
    text = f"import com.google.android.gms.ads.X\n{line}\n"
    assert code.search(text, "A.kt", [ADS_QUERY]) == []


def test_code_after_a_string_or_comment_is_still_found_on_its_line() -> None:
    text = (
        "import 'package:google_mobile_ads/google_mobile_ads.dart'; // the SDK's name in a string\n"
        "/* two\n   lines */\n"
        "final url = \"https://example.com/a\"; x.setTagForChildDirectedTreatment(\"yes\");\n"
        "<Text>Don't</Text>\n"
        "x.setTagForChildDirectedTreatment(1) // set\n"
    )
    query = CodeQuery("ads", "setTagForChildDirectedTreatment", ("package:google_mobile_ads/",))
    hits = code.search(text, "a.dart", [query])
    assert [(h.location, h.value) for h in hits] == [("a.dart:4", '"yes"'), ("a.dart:6", "1")]
    assert len(code.code_only(text)) == len(text)


# --- the whole project ---------------------------------------------------------------------


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "android_app"
    shutil.copytree(FIXTURES / "android_app", root)
    # Folders that are never read.
    (root / "node_modules" / "x").mkdir(parents=True)
    (root / "node_modules" / "x" / "package.json").write_text(
        '{"dependencies": {"react-native-appsflyer": "6.0.0"}}'
    )
    (root / "app" / "build").mkdir()
    (root / "app" / "build" / "build.gradle").write_text(
        "dependencies { implementation 'com.flurry.android:analytics:14.0.0' }"
    )
    return root


def test_read_project(tmp_path: Path) -> None:
    signals = source.read(_project(tmp_path), None, [ADS_QUERY])
    names = {d.name for d in signals.dependencies}
    assert "com.google.android.gms:play-services-ads" in names
    assert "react-native-appsflyer" not in names  # node_modules is skipped
    assert "com.flurry.android:analytics" not in names  # build/ is skipped
    assert signals.root == "android_app"
    assert signals.app_id == "com.example.app"
    assert signals.version_name == "2.3.1"
    assert signals.platform == "android"
    assert signals.vendored == ("libs/vendor-sdk.aar",)
    kinds = {f.kind for f in signals.files}
    assert {"build.gradle", "build.gradle.kts", "gradle.lockfile", "version catalog"} <= kinds
    hits = [(h.location, h.value) for h in signals.code_hits]
    assert hits == [
        (
            "app/src/main/java/com/example/app/App.kt:10",
            "RequestConfiguration.TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE",
        )
    ]
    stats = dict(signals.stats)
    assert stats["code_files_searched"] == 2
    assert stats["dependencies_maven"] >= 10
    # The lock file is there, so no "build files only" note; the local libraries are noted.
    assert not any("only build files" in n for n in signals.notes)
    assert any("fileTree" in n for n in signals.notes)


def test_read_with_gradle_report_only() -> None:
    signals = source.read(None, FIXTURES / "gradle-dependencies.txt")
    assert signals.root == ""  # no project folder
    assert [f.path for f in signals.files] == ["gradle-dependencies.txt"]
    assert signals.platform == "android"
    assert all(d.how == tree.HOW for d in signals.dependencies)


def test_read_errors(tmp_path: Path) -> None:
    with pytest.raises(UnsupportedInputError):
        source.read(None, None)
    with pytest.raises(UnsupportedInputError):
        source.read(tmp_path / "missing")
    with pytest.raises(UnsupportedInputError):
        source.read(None, tmp_path / "missing.txt")


def test_bad_files_are_listed_and_the_rest_is_read(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text("{not json")
    (tmp_path / "pubspec.lock").write_text("packages:\n  a:\n      b: 1\n    c: 2\n")
    (tmp_path / "Podfile.lock").write_text(PODFILE_LOCK)
    signals = source.read(tmp_path)
    assert len(signals.unreadable) == 2
    assert any(u.startswith("package.json: not a readable") for u in signals.unreadable)
    assert signals.platform == "ios"
    assert any(d.name == "Google-Mobile-Ads-SDK" for d in signals.dependencies)


def test_size_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sdklens.inputs.source.files.MAX_BUILD_FILE", 10)
    (tmp_path / "pubspec.yaml").write_text("name: x\ndependencies:\n  a: ^1.0.0\n")
    signals = source.read(tmp_path)
    assert signals.unreadable and "too large" in signals.unreadable[0]


def test_uninstalled_cordova_plugin_does_not_ship(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "c", "cordova": {"plugins": {"cordova-plugin-file": {}}}})
    )
    plugin = tmp_path / "src" / "plugins" / "admob"
    plugin.mkdir(parents=True)
    (plugin / "plugin.xml").write_text(
        '<plugin id="admob-plus-cordova"><platform name="android">'
        '<framework src="com.google.android.gms:play-services-ads:23.4.0" /></platform></plugin>'
    )
    deps = _by_name(list(source.read(tmp_path).dependencies))
    assert deps["com.google.android.gms:play-services-ads"].scope is Scope.UNREFERENCED
    assert deps["cordova-plugin-file"].scope is Scope.RUNTIME


def test_looks_like_project(tmp_path: Path) -> None:
    assert not source.looks_like_project(tmp_path)
    (tmp_path / "android" / "app").mkdir(parents=True)
    (tmp_path / "android" / "app" / "build.gradle").write_text("")
    assert source.looks_like_project(tmp_path)
    assert source.looks_like_project(FIXTURES / "android_app")


def test_gradle_declaration_cap_is_noted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gradle, "MAX_DECLARATIONS", 3)
    lines = "\n".join(f'    implementation "com.example:lib{i}:1.0"' for i in range(10))
    (tmp_path / "build.gradle").write_text(f"dependencies {{\n{lines}\n}}\n")
    signals = source.read(tmp_path)
    assert any("only the first 3 dependency declarations" in n for n in signals.notes)
