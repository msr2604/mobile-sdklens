# sdklens plan

Status: draft, 2026-12-01; updated 2026-12-02. See REQUIREMENTS.md for the why and the what.

Done: phases 0 to 6 (6.4 as a documented recipe, docs/source-builds.md). Next: phase 7.

The plan has one shared track and four platform tracks. The shared track (registry, evidence
model, confidence, reports) is used by every platform. Platform work is split so each track can
move on its own.

## Key idea for cross-platform apps

Flutter and React Native apps are still Android or iOS apps on the outside. Most of their SDKs
are thin wrappers around the native Android or iOS SDK. For example, the Flutter
`google_mobile_ads` plugin ships the native Google Mobile Ads SDK inside the app. So:

- The **Android and iOS tracks already find most SDKs** in Flutter and React Native apps, through
  the native code those plugins bundle.
- The **Flutter and React Native tracks add** two things:
  - the plugin name and version (for example `google_mobile_ads 5.x`);
  - SDKs written purely in Dart or JavaScript, which have no native part.

That is why the Android and iOS tracks come first.

## Phase 0: foundations (shared)

| # | Step | Done when |
|---|---|---|
| 0.1 | Repo skeleton: modules from REQUIREMENTS.md section 9, an AST boundary test in CI, Apache-2.0, `pyproject.toml` with `readytoship~=0.5` | `pytest` passes, the boundary test fails on a planted bad import |
| 0.2 | Evidence model: `Signal` (kind, value, where found), `Finding` (sdk id, version, evidence list, confidence) | Unit tests |
| 0.3 | Registry schema + validator; first 10 SDKs with sourced owner facts | Validator in CI; every fact has a source and date |

## Phase 1: Android (first platform)

Status: 1.1 to 1.5 built. The scan pipeline (input detection, platform extractor interface,
matcher, JSON and Markdown output) is shared, so iOS and the framework modules plug into it.
The `kids` report itself is phase 3.2; phase 1 provides the settings and age-signal data it
needs.

| # | Step | Signals |
|---|---|---|
| 1.1 | **First buildable step:** minimal guarded DEX reader (header, strings, type names). `sdklens scan app.apk --json` lists the matched SDKs with their evidence on one sample APK. | Class and package names |
| 1.2 | Manifest signals: components, `<meta-data>`, permissions, `<queries>` | SDK activities, services, providers; kid flags |
| 1.3 | Native libraries and version files | `.so` names, `META-INF/*.version`, `*.properties` |
| 1.4 | Data reach: permission and API → data category map | Location, contacts, device IDs, … |
| 1.5 | Kid settings: AdMob, Firebase Analytics, Facebook SDK flags; Play Age Signals library | `kids` report v0 |

## Phase 2: iOS

Status: 2.1 to 2.5 built (`platforms/ios`): readytoship opens the app; a small guarded Mach-O
reader adds load commands, the encryption check, Objective-C class names and code-signature
entitlements. Registry iOS signals are proposed in `registry/proposed_ios_signals.toml`.

| # | Step | Signals |
|---|---|---|
| 2.1 | Load IPA/.app via readytoship; **encryption check** (`LC_ENCRYPTION_INFO`); say what could not be read | Encrypted or not |
| 2.2 | Embedded frameworks: name, bundle id, version from each framework's Info.plist | Dynamic frameworks |
| 2.3 | Privacy manifests: collected data types, tracking domains, required-reason APIs | Per-SDK data declarations |
| 2.4 | Merged static code: ObjC class names, linked libraries (`LC_LOAD_DYLIB`), imported symbols, SDK resource bundles | Static SDKs merged into the app |
| 2.5 | Data reach from usage descriptions, entitlements, imported APIs; Declared Age Range entitlement and framework | `kids` report on iOS |

Static libraries merged into the main binary are the hardest case. Expect lower confidence there,
and say so in the report. Scans of App Store downloads will be limited by encryption. The main
target is the developer's own unencrypted build.

## Phase 3: shared reports (after 1 and 2)

Status: 3.1 to 3.3 built. `reports/origin` and `reports/kids` import only the core; they plug
in through a small report interface (`core/reporting.py`) and a table in the command line.
Output as JSON (`reports.origin`, `reports.kids`), Markdown sections and SARIF 2.1.0. Rule
thresholds and citations are data files under `src/sdklens/reports/<name>/data/`. Options from
flags or `sdklens.toml` (docs/configuration.md). 3.4 (registry growth) is in progress.

| # | Step |
|---|---|
| 3.1 | `origin` report: owner chain, percentages, both DOJ and PADFA country lists, the DOJ thresholds explained in plain words, "evidence for review, not legal advice" |
| 3.2 | `kids` report: ad and tracking SDKs, flags found / not found / not visible statically, age-signal API use |
| 3.3 | Config file and `--reports` choice; JSON + Markdown output (SARIF added early) |
| 3.4 | Grow the registry to 50–100 SDKs |

**MVP = phases 0–3.**

## Phase 4: React Native

Status: 4.1 to 4.4 built (`frameworks/react_native`). Framework analyzers plug in through
`core/framework.py` (`FrameworkAnalyzer`, and `AppFiles`, the read-only file access each
platform provides) and a table in the command line. Hermes string tables are read for bytecode
versions whose layout was checked against Hermes' source (59 to 96); others fail closed.
Release bundles keep few module paths, so recall is low; names seen only in messages are weak.

| # | Step | Signals |
|---|---|---|
| 4.1 | Detect React Native (readytoship already labels it) and find the JS bundle (`index.android.bundle`, `main.jsbundle`) | Plain JS or Hermes bytecode |
| 4.2 | Plain JS bundles: module names and paths (for example `node_modules/@react-native-firebase/...`) | npm package names |
| 4.3 | Hermes bytecode: read its string table (no decompiling needed) for package names and SDK strings | npm package names, endpoints |
| 4.4 | Link to the native side: map RN packages to the native SDKs already found in phases 1 and 2; flag JS-only SDKs | Plugin ↔ native SDK |

## Phase 5: Flutter

Status: 5.1 to 5.4 built (`frameworks/flutter`): `package:` URIs streamed from the snapshot,
the Android registrant's "Error registering plugin <pub>, <class>" strings, iOS plugin
frameworks, and the Dart version from the engine. Capacitor and Cordova plugin lists are read
too (`frameworks/hybrid`).

| # | Step | Signals |
|---|---|---|
| 5.1 | Detect Flutter and find `libapp.so` (Android) or `App.framework` (iOS) | Dart AOT snapshot |
| 5.2 | Plugin registration: Flutter's generated plugin registrant names every plugin, in Java (Android) and ObjC/Swift (iOS) | Plugin class names |
| 5.3 | Dart snapshot strings: `package:` URIs and SDK strings, when not obfuscated (`--obfuscate` hides them; report that) | Pub package names |
| 5.4 | Link plugins to native SDKs; flag Dart-only SDKs | Plugin ↔ native SDK |

Flutter has no published research on SDK detection. Done well and measured, this part is new.

## Phase 6: source input

Status: 6.1 to 6.3 built (`inputs/source`, `core/compare.py`). 6.4 is a documented container
recipe (`docs/source-builds.md`, `contrib/android-build/`); sdklens itself never builds or runs
project code.

| # | Step |
|---|---|
| 6.1 | Lock files: Gradle (lockfile or dependency tree output), `Podfile.lock`, `Package.resolved`, `pubspec.lock`, `package-lock.json` / `yarn.lock` |
| 6.2 | Compare the source list with the binary scan; report what is in one but not the other |
| 6.3 | Settings in code: for example AdMob `setTagForChildDirectedTreatment`, Facebook auto-logging calls |
| 6.4 | Sandboxed builds from source (Android in a container; iOS on macOS with Xcode), then scan the built app |

Lock files (6.1) are cheap and useful early. They can move before phases 4–5 if they help calibration.

## Phase 7: calibration and release

| # | Step |
|---|---|
| 7.1 | Ground-truth set per platform: F-Droid apps built with and without R8; small test apps for iOS, React Native and Flutter that include chosen SDKs on purpose. Results are published per SDK and per signal, not per named app |
| 7.2 | Precision and recall per platform, per signal, per SDK; check that the confidence levels hold |
| 7.3 | Cross-check against Exodus and MobSF (Android) |
| 7.4 | Legal review of the registry and the corrections policy (CORRECTIONS.md), then decide on going public |
| 7.5 | Release 0.1.0: project files (CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, CHANGELOG, issue forms), registry data licence (CC-BY-4.0), GitHub Action (`action.yml`), release workflow with PyPI trusted publishing. Files written; the owner configures PyPI and tags the release |

## Later

- More frameworks: Unity, Kotlin Multiplatform, .NET MAUI.
- More reports, for example health-data SDKs.
- An optional run-time module that watches real traffic, kept separate from static analysis.
