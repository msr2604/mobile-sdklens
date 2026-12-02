# sdklens scan output (JSON, schema version 1)

`sdklens scan APP --format json` prints one JSON object. Options are in
[configuration.md](configuration.md). This page describes every field.
Fields are never renamed or removed within a schema version. New fields may be added, and are
marked here as added; programs should ignore fields they do not know.
Programs reading the output should check `schema_version` first.

`--format markdown` prints the same content for people to read. The Markdown layout is not a
stable interface; use the JSON for tools.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | integer | `1` for this layout |
| `tool` | object | `name` (`"sdklens"`), `version`, and `registry_sdks` (how many SDKs the registry knew) |
| `app` | object | Which app was scanned; see below |
| `findings` | list | SDKs from the registry found in the app; see below |
| `settings` | list | Known settings of the SDKs found, and what the app sets; see below |
| `age_signals` | list | Platform age-signal APIs (Google Play Age Signals, Apple Declared Age Range) and whether each was found; see below |
| `permissions` | list | Permissions the app asks for: `name`, and `max_sdk` (only asked up to this API level) or `null`. On iOS, the Info.plist usage-description keys (`NSCameraUsageDescription`...), with `max_sdk` `null` |
| `data_reach` | object | Kinds of personal data the app can reach; see below |
| `queries` | list | Packages and providers the app asks to see in `<queries>`, as evidence items |
| `privacy_manifests` | list | iOS privacy manifests (`PrivacyInfo.xcprivacy`) and who each speaks for; see below. Empty on Android. Added within version 1 |
| `entitlements` | list | iOS entitlements from the main binary's code signature, as evidence items (`value` the key, `detail` the value). Empty on Android or when the binary is unsigned. Added within version 1 |
| `unmatched` | object | Things that look like third-party code but are not in the registry; see below |
| `unreadable` | list of strings | Parts of the app that could not be read, each with the reason |
| `notes` | list of strings | Other things that affect the result (renamed code, Flutter or React Native apps and what their analyzers could not see, no arm64 slice, how static iOS SDKs are found) |
| `stats` | object | Counts. Android: `dex_files`, `classes`, `packages`, `renamed_classes`, `manifest_components`, `native_libraries`, `version_files`. iOS: `binaries`, `encrypted_binaries`, `frameworks`, `resource_bundles`, `privacy_manifests`, `objc_classes`, `objc_classes_imported`, `linked_libraries`, `usage_descriptions` |
| `limits` | string | The limits of the scan, in plain words. Every output carries it |
| `display` | object | `min_confidence` (the `--min-confidence` level), `hidden_findings` (how many SDKs found were left out of `findings` and the reports because their confidence is lower) and `hidden_sdk_ids`. Added within version 1 |
| `reports` | object | One object per report chosen with `--reports`: `origin` and `kids`, described below. Empty when no report is chosen. Added within version 1 |
| `frameworks` | list | Cross-platform frameworks found (React Native, Flutter, Capacitor, Cordova) and the npm or pub packages seen in their files; see below. Empty for a fully native app. Added within version 1 |
| `source` | object or null | The project's dependency files and the SDKs they declare, with `--source` or `--gradle-deps`; `null` otherwise. See below. Added within version 1 |
| `comparison` | object or null | The app and its source side by side, when both were given; `null` otherwise. See below. Added within version 1 |

## `app`

| Field | Type | Meaning |
|---|---|---|
| `platform` | string | `android` or `ios` |
| `id` | string | The package name (Android) or bundle id (iOS) |
| `version_name` | string or null | The version shown to users |
| `version_code` | string or null | The internal version number |
| `input_kind` | string | `apk`, `apk_set` (a base APK and its splits), `aab`, `ipa`, `ios_app` (a .app folder), or `source` (no app: a project folder or Gradle report only; `id` is the `applicationId`, pubspec or package.json name, or the folder name; `files` is the folder name; added within version 1) |
| `files` | list of strings | The file names scanned (names only, never full paths) |
| `partial` | boolean | `true` when only part of the app was given, for example a split APK without its base |
| `own_namespaces` | list of strings | Android: package roots treated as the app's own code, from its package name, application class and launcher activities. iOS: the bundle id, the module names of the app's and its extensions' executables, and frameworks whose bundle id starts with the app's (`com.example` for `com.example.app`) |

## `findings[]`

| Field | Type | Meaning |
|---|---|---|
| `sdk_id` | string | The registry id |
| `name` | string | The SDK's name |
| `category` | string | `ads`, `analytics`, `attribution`, `push`, `crash`, `auth`, `payments`, `social`, `platform` or `other` |
| `version` | string or null | The version, from the SDK's version files (Android) or its framework's Info.plist `CFBundleShortVersionString` (iOS; the framework the registry lists first wins); `null` when unknown |
| `version_source` | string or null | The file the version was read from |
| `confidence` | string | `high`, `medium` or `low` (REQUIREMENTS.md section 7) |
| `owner_known` | boolean | `false` while the registry has no owner facts for this SDK |
| `ownership` | object | The registry's owner facts for this SDK; see below. Added within version 1 |
| `evidence` | list | What was seen; see below |

### `findings[].ownership`

Added to schema version 1 without breaking it: older readers can ignore it. All lists are empty
when `owner_known` is `false`.

| Field | Type | Meaning |
|---|---|---|
| `owners` | list of strings | Values of the current `owner` facts, without repeats. Several when the publishing company depends on the region |
| `ultimate_parents` | list of strings | Values of the current `ultimate_parent` facts |
| `countries` | list of strings | Country codes from the current `country_incorporation` and `country_hq` facts |
| `sources_disagree` | boolean | `true` when some facts are marked as disagreeing; both sides are in `facts` |
| `facts` | list | Every owner fact, history included, in registry order; see below |

Each fact has the registry's fields: `field` (`owner`, `parent`, `ultimate_parent`,
`country_incorporation`, `country_hq`, `ownership_percent`, `lei`), `value`, `statement`,
`source_url`, `source_type`, `retrieved` (YYYY-MM-DD) and `confidence`; and these, `null` or
empty when unused: `id`, `scope` (the entity or region the fact is about), `control_type`
(`equity`, `contractual_vie`, `unknown`), `lei_status` (as GLEIF gives it, for example
`lapsed`), `valid_from`, `valid_to`, `conflicts_with` (ids of facts that disagree), `note`.
`historical` is `true` when the fact has a `valid_to`: it is kept for the record and left out
of the summary lists. `disputed` is `true` when the fact is on either side of a disagreement.

The `origin` report adds the country-list checks on top of these facts (see `reports.origin`).

### Evidence items

Used in `findings[].evidence` and `queries`.

| Field | Type | Meaning |
|---|---|---|
| `kind` | string | Android: `class_prefix`, `manifest_component`, `meta_data`, `native_lib`, `version_file`, `manifest_query`. iOS: `framework_bundle`, `objc_class`, `swift_module`, `linked_library`, `entitlement`. Frameworks: `npm_package`, `pub_package`, `string` (see below). Source (`--source`, added within version 1): `lockfile` (a lock file entry or a resolved Gradle tree line; `location` is `file:line`, `detail` the configuration and version), `declared_dependency` (a build file, version catalog, pubspec.yaml, package.json or config.xml entry). Later: `privacy_manifest` |
| `value` | string | What was seen: a registry package prefix, a component class, a `<meta-data>` name, a library or file name |
| `location` | string | Where: `classes2.dex`, `AndroidManifest.xml <application>`, `lib/arm64-v8a/libfoo.so`. With several input files, the file name comes first: `split.apk!lib/...` |
| `detail` | string or null | Extra facts: the version a version file names, a `<meta-data>` value, `"412 classes in 37 packages"` for a package match, the ABIs of a native library |

How code matches: a package matches a registry prefix only on a package boundary
(`com.facebook.ads` matches `com.facebook.ads.internal`, not `com.facebook.adsx`), and each
package counts for the most specific prefix only. One `class_prefix` item sums all packages
under one prefix.

On iOS:

- `framework_bundle`: an embedded framework (`value` is its name without `.framework`,
  `location` its folder, `detail` its bundle id and version), a loose `.dylib` in `Frameworks/`,
  or a resource bundle (`value` is the file name, `GoogleMobileAdsResources.bundle`). A resource
  bundle matches the registry's `ios_bundles`, or a registry framework `X` as `X.bundle`,
  `X_<target>.bundle`, `X_Privacy.bundle` or `XResources.bundle`.
- `linked_library`: a library a binary links (`LC_LOAD_DYLIB` and its weak, lazy, upward and
  re-export forms); `value` is the framework or library name, `detail` the install name and
  `(weak)` for a weak link.
- `objc_class`: one item per registry class prefix; `detail` counts the classes defined in the
  binaries' class-name sections and those referenced through imported `_OBJC_CLASS_$_` symbols.
  A prefix matches only at a word boundary (`GAD` matches `GADBannerView`, not `GADget`), and
  each class counts for the longest matching prefix.
- `swift_module`: a Swift module named by the mangled Swift class names a binary defines
  (`_TtC12FBSDKCoreKit...`), matched against the registry's framework names.

A privacy manifest is not a separate evidence item (it is part of the bundle already counted);
the `detail` of its bundle says "with a privacy manifest", and `privacy_manifests` lists what
it declares. The `privacy_manifest` kind is kept for later inputs.

From framework files (any platform), added within version 1:

- `npm_package`: an npm package named exactly by a structured source: a `node_modules/<name>/`
  module path in a React Native bundle, or a Capacitor or Cordova plugin list. Strong.
- `pub_package`: a pub package named exactly: a `package:<name>/` URI in the Dart snapshot,
  the plugin registrant's "Error registering plugin <name>, <class>" string (Android), or a
  plugin framework named after the package (iOS). Strong.
- `string`: a package name seen only inside another string of a React Native bundle (an error
  message, mostly). Weak: alone it gives a `low` finding.

A framework package whose name is one of a registry SDK's `npm:` or `pub:` `lockfile_names`
adds its evidence to that SDK's finding, like any other evidence.

Class names and Swift modules are not read from binaries encrypted by the App Store: that part
is ciphertext. Such binaries are listed in `unreadable`; their load commands, imported symbols
and code signature are still read.

## `settings[]`

One item per known setting (from the registry) of each SDK found.

| Field | Type | Meaning |
|---|---|---|
| `sdk_id` | string | The SDK the setting belongs to |
| `name` | string | The setting, in plain words |
| `where` | string | Where the setting is made, as the registry says (`manifest meta-data in <application>`, `code: ...`) |
| `key` | string | The `<meta-data>` name or the code call |
| `status` | string | See below |
| `value` | string or null | The value found in the manifest, if any |
| `safe_value` | string | The value that is safer for children's data |
| `location` | string or null | Where the value was found |
| `doc_url` | string | The vendor page that defines the setting |

`status` is one of:

- `safe`: set to the safer value;
- `not_safe`: set to another value;
- `not_set`: not in the manifest, so the SDK's default applies;
- `unresolved`: set from a resource (`@string/...`) that sdklens does not resolve yet;
- `not_visible`: made in code, which a manifest check cannot see (see `doc_url`);
- `not_checked`: a kind of setting sdklens does not check yet;
- `in_source`: made in code, and the call was found in the project's source (`--source`):
  `location` is `file:line` (with "and N more" when there are several), `value` the argument
  or assigned value when it is a literal (`called` for a call without one), else `null`.
  Added within version 1.

On iOS, a setting whose `where` starts with `Info.plist` is checked against the app's
Info.plist top-level values the same way as a `<meta-data>` entry on Android.

## `data_reach`

| Field | Type | Meaning |
|---|---|---|
| `note` | string | Where the data reach comes from, and what can and cannot be attributed |
| `categories` | list | One item per kind of data the app's permissions reach, and (iOS) per kind of data each privacy manifest declares |

Each category has `category` (an id such as `location_precise`), `label`, `permissions` (the
names that give it), `attributed_to` and `sources` (the pages that define the permissions or
data types). Added within version 1: `basis` (`permission`, `usage_description` or
`privacy_manifest`), `declared_types` (the privacy-manifest data types, else empty) and
`declared_in` (the manifest's path, else `null`). The mapping is in
`src/sdklens/core/data/data_reach.toml`.

For permissions and usage descriptions, `attributed_to` is `"app"`: the build merges every
library's permissions into one manifest (Android) and there is one Info.plist (iOS), so the
finished app does not show which SDK asked for which permission. For a privacy-manifest entry,
`attributed_to` is the SDK id when the manifest lives inside that SDK's bundle (the SDK's own
declaration), `"app"` for the app's own bundles, or `"bundle:<path>"` for a third-party bundle
the registry does not know. "Can reach" never means "sends".

## `age_signals[]`

| Field | Type | Meaning |
|---|---|---|
| `sdk_id` | string | The registry id (`google_play_age_signals`) or the platform API id (`apple_declared_age_range`) |
| `name` | string | Its name |
| `found` | boolean | Whether the app uses it |
| `kind` | string | `sdk` (a library found like any SDK) or `platform_api` (an operating-system API, seen through the system framework the app links or the entitlement it is signed with). Added within version 1 |
| `evidence` | list | For `platform_api`: the evidence items behind `found` (`linked_library` `DeclaredAgeRange`, `entitlement` `com.apple.developer.declared-age-range`). Added within version 1 |

## `privacy_manifests[]` (iOS)

One item per `PrivacyInfo.xcprivacy` in the app, its frameworks, extensions and resource
bundles.

| Field | Type | Meaning |
|---|---|---|
| `location` | string | The file's path in the app |
| `bundle` | string | The bundle it belongs to (`""` for the app). A manifest anywhere inside a framework belongs to the framework; one in a resource bundle at the top of the app or an extension belongs to that resource bundle (how static SDKs ship theirs) |
| `attributed_to` | string | As in `data_reach`: an SDK id, `"app"`, or `"bundle:<path>"` |
| `tracking` | boolean or null | `NSPrivacyTracking`; `null` when not stated |
| `tracking_domains` | list of strings | `NSPrivacyTrackingDomains` |
| `collected` | list | `NSPrivacyCollectedDataTypes`: `type`, `linked`, `tracking` (booleans or `null`), `purposes` |
| `accessed_apis` | list | `NSPrivacyAccessedAPITypes`: `type`, `reasons` |
| `error` | string or null | Why the file could not be read; the other fields are then empty |

## `unmatched`

Leads for growing the registry. These are not findings.

| Field | Type | Meaning |
|---|---|---|
| `package_roots` | list | Code package roots that are not the app's own, not platform code (`android`, `androidx`, `kotlin`...), not renamed by a shrinker, and not matched by the registry. Each has `root`, `classes`, `packages`, `locations`; largest first |
| `version_files` | list | Library version files not matched by the registry (platform libraries left out): `file`, `location`, `version` |
| `native_libraries` | list | Native libraries not matched by the registry: `name`, `location`, `detail` |
| `bundles` | list | iOS: framework and resource bundles, loose dylibs and Swift modules that are not the app's own and not matched by the registry, as evidence items. Added within version 1 |

A root has two segments (`io.sentry`), plus one more while it is a namespace shared by many
libraries (`com.google.android.gms.common`, `io.github.alice`). The lists are in
`src/sdklens/core/data/namespaces.toml`.

## `frameworks[]`

Added within version 1. One item per cross-platform framework the app is built with. A React
Native or Flutter app is still scanned as an Android or iOS app: native SDKs that plugins
bundle are found by the platform's evidence, and the framework adds its packages.

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `react_native`, `flutter`, `capacitor` or `cordova` |
| `name` | string | For people: `React Native` |
| `version` | string or null | The framework's version when the app states it: React Native from `ReactNativeVersion` in older plain bundles, Cordova from `cordova.js` (`PLATFORM_VERSION_BUILD_LABEL`, the cordova-android or cordova-ios version). `null` when not visible (Flutter does not store its own version) |
| `version_source` | string or null | The file the version was read from |
| `details` | object | Other facts, strings only. React Native: `bundle` (where), `bundle_format` (`hermes` or `plain_js`), `hermes_bytecode_version`, `strings` (how many in the Hermes string table). Flutter: `snapshot` (the Dart AOT snapshot read), `dart_version` (the Dart version string in libflutter.so or Flutter.framework, for example `3.13.7 (stable)`). Capacitor: `config` |
| `packages` | list | npm or pub packages seen; see below |

Each package:

| Field | Type | Meaning |
|---|---|---|
| `ecosystem` | string | `npm` or `pub` (Cordova plugin ids are given as `npm`) |
| `name` | string | The package name |
| `version` | string or null | When the source states it (Cordova's plugin metadata) |
| `role` | string | `dependency` (third-party), `framework` (the framework itself: `flutter`, `react-native`, `@react-native/...`), `app` (the Dart package holding `main.dart`), `generated` (`flutter_gen`) |
| `strength` | string | `strong` when some evidence names the package exactly (`npm_package`, `pub_package`); `weak` when it was seen only inside other strings |
| `sdk_id` | string or null | The registry SDK whose `npm:` or `pub:` lockfile name this package is; `null` when none (or the role is not `dependency`) |
| `native_sdk_found` | boolean | `true` when that SDK was also found by the platform's own evidence (classes, frameworks, libraries): the plugin and the native SDK it wraps are both there. `false` for an SDK seen only through its package (JavaScript or Dart only, or a native part the scan did not see) |
| `evidence` | list | Evidence items (`npm_package`, `pub_package` or `string`) |

What is not visible: release React Native bundles drop most module paths, so npm packages are
found mostly through asset paths and error messages, and many are missed. Hermes files are
read for bytecode versions whose layout was checked against Hermes' source (59, 62, 71, 74,
76, 83 to 90, 96); others are listed in `unreadable` as unsupported. A Flutter app built with
`--obfuscate` hides `package:` URIs: the notes say "Dart package names not visible (possibly
obfuscated)" rather than "none".

## `reports.origin`

Added within version 1. For each SDK found: its current owner chain, the countries the registry
names for it, and which chosen country lists name those countries. Evidence for review, not
legal advice; it never says whether a rule applies.

| Field | Type | Meaning |
|---|---|---|
| `limits` | string | The report's limits note |
| `min_confidence`, `hidden_below_min_confidence` | string, integer | As in `display` |
| `country_lists` | list | The lists applied: `id`, `label` (`DOJ 28 CFR 202.601 list`, `PADFA list`), `citation`, `countries`, `note`, `source_url`, `source_type`, `retrieved`, `confidence` |
| `ownership_tests` | list | The ownership test behind each list applied: `list`, `percent` (50 for the DOJ rule, 20 for PADFA), `text`, `citation`, `source_url`, `retrieved` |
| `summary` | object | How many SDKs have each `status`: `listed`, `not_listed`, `owner_unknown`, `sources_disagree` |
| `sdks` | list | One item per SDK found; see below |
| `doj_context` | object or null | The DOJ rule's sensitive-data categories and bulk thresholds; `null` when the DOJ list is not applied; see below |

Each `sdks[]` item:

| Field | Type | Meaning |
|---|---|---|
| `sdk_id`, `name`, `category`, `confidence` | string | As in `findings` |
| `status` | string | `sources_disagree` when some facts disagree; else `listed` when a current country fact names a country on a chosen list; `not_listed` when none does; `owner_unknown` when the registry has no owner or country facts |
| `owner_known` | boolean | `false` when the registry marks the owner as unknown |
| `sources_disagree` | boolean | Some facts are marked as disagreeing; both sides are listed |
| `contractual_control` | boolean | A parent in the current chain controls by contracts (VIE), not shares |
| `lists` | list of strings | Ids of the chosen lists that name one of the SDK's current countries |
| `owner_chain` | list | Current `owner`, `parent`, `ultimate_parent` and `ownership_percent` facts, in that order, grouped when several sources state the same: `role`, `value`, `scope`, `control_type`, `note`, `disputed`, `sources` (each `url`, `source_type`, `retrieved`, `confidence`) |
| `countries` | list | Current country facts: `field` (`country_incorporation` or `country_hq`), `code`, `name`, `scope`, `lists` (each `id`, `label`, `citation`, `source_url`, `retrieved`), `disputed`, `note`, `source` |
| `historical` | list | Facts with a `valid_to` (former owners and parents): `field`, `value`, `scope`, `valid_from`, `valid_to`, `note`, `source`. Never counted as current |

`doj_context`: `note`, `window` (`at any point in the preceding 12 months`), `citation`,
`source_url`, `retrieved`; `categories` (each `id`, `label`, `more_than`, `counted` (`US devices`
or `US persons`), `applies_if` (the threshold in plain words), `app_can_reach`, `reach` (the
`data_reach` categories behind it: `category`, `label`, `attributed_to`), `note`, `definition`,
`definition_url`); and `other` (kinds of data with no threshold check: `id`, `text`, `citation`,
`source_url`, `retrieved`). sdklens cannot know how many users an app has, so it never says
whether a threshold is met. The thresholds are data, in
`src/sdklens/reports/origin/data/doj_rule.toml`.

## `reports.kids`

Added within version 1. Ad, analytics, attribution and tracking SDKs, their child-safety
settings, the age-signal APIs and the data that matters for children. It does not decide
whether an app is directed to children.

| Field | Type | Meaning |
|---|---|---|
| `scope_note`, `limits` | string | What the report does and does not do |
| `min_confidence`, `hidden_below_min_confidence` | string, integer | As in `display` |
| `summary` | object | `sdks` (how many are listed) and a count per setting `status` |
| `sdks` | list | SDKs whose registry category is `ads`, `analytics` or `attribution`, or whose own privacy manifest says `NSPrivacyTracking` is true: `sdk_id`, `name`, `category`, `confidence`, `reasons`, `settings`, `privacy_manifests` (`location`, `tracking`, `tracking_domains`, `error`) |
| `age_signals` | list | `id`, `name`, `found`, `kind`, as in the top-level `age_signals` |
| `data_reach` | list | Data-reach categories that matter for children (location, contacts, camera, microphone, advertising ID): `category`, `label`, `attributed_to`, `basis` |
| `rules` | list | The rules cited: `id`, `text`, `citation`, `source_url`, `retrieved` (from `src/sdklens/reports/kids/data/coppa.toml`) |

Each setting has `name`, `key`, `where`, `value`, `safe_value`, `location`, `doc_url`,
`status_text` and `status`, one of: `found_safe`, `found_unsafe`, `not_found` (not in the build,
so the SDK's default applies), `set_in_code` (not visible in a built app; see `doc_url`),
`server_side` (the registry says it is set on a server), `unresolved`, `not_checked`, or
`found_in_source` (the call was found in the source with `--source`; added within version 1).

## `source`

Added within version 1. Present with `--source DIR`, `--gradle-deps FILE`, or the config keys
`source` and `gradle_deps` ([configuration.md](configuration.md)); `null` otherwise. How the files
are read, and their limits, are in [source.md](source.md).

| Field | Type | Meaning |
|---|---|---|
| `root` | string | The project folder's name (never a full path), or the Gradle report's file name |
| `app_id`, `version_name` | string or null | From the app module's `applicationId` and `versionName`, else pubspec.yaml or package.json |
| `platform` | string or null | `android` when the project has Gradle files, `ios` when it has only iOS dependency files |
| `files` | list | The files read: `path` (relative to the project folder), `kind` (`gradle.lockfile`, `build.gradle.kts`, `Podfile.lock`...), `entries` (dependencies read from it) |
| `dependency_counts` | object | Distinct package names per ecosystem: `maven`, `pod`, `spm`, `carthage`, `pub`, `npm` |
| `dependencies` | list | Every dependency entry; see below |
| `sdks` | list | Registry SDKs the dependencies name: `sdk_id`, `name`, `category`, `version` (a lock file's or tree's version first), `version_source`, `ships` (some declaration ships in the app), `platforms`, `hints` (why it may not be in a build), `evidence` (evidence items of kind `lockfile` or `declared_dependency`, at most 8) |
| `code_settings` | list | Settings calls found in the code: `sdk_id`, `key`, `location` (`file:line`), `value` (a literal, or `null`) |
| `vendored` | list of strings | Library files kept in the project (`.aar`, `.jar`, `.xcframework`, `.framework`) |
| `unreadable`, `notes` | list of strings | Files that could not be read (with the reason), and things that affect the result |
| `stats` | object | `files_read`, `dependency_entries`, `dependencies_<ecosystem>`, `vendored_library_files`, `code_files_searched`, `code_setting_hits` |
| `limits` | string | The limits of reading source, in plain words |

Each `dependencies[]` item: `ecosystem`, `name` (Maven `group:artifact`; a pod, Swift package
identity, Carthage `owner/repo`, pub or npm name), `version` (a range when it comes from
pubspec.yaml or package.json without a lock file), `location` (`file:line`), `how` (the kind of
file), `scope`, `ships`, `locked` (the version is what the build resolved), `configuration`
(`implementation`, `releaseRuntimeClasspath`, `direct main`...), `direct` (`null` when the file
does not say), `flavor` (a Gradle product flavour the declaration is limited to), `platform`
(`android`, `ios`, or `null` for cross-platform packages) and `conditional` (inside an `if`
block of a build file).

`scope` is one of `runtime`, `transitive` (both ship: `ships` is `true`), `test`, `debug`, `dev`,
`build` (compileOnly, kapt, ksp, annotationProcessor, classpath, build-logic folders), `bom`
(`platform(...)`), `unreferenced` (a version catalog entry no build file read uses, or a Cordova
plugin kept in the repository that the app does not install) or `other_platform` (a Kotlin
Multiplatform source set for a target other than Android and iOS).

When an app is scanned too, the SDKs found in both get the source's evidence items added to
`findings[].evidence`; an app finding and a source entry are independent, so such findings are
`high` confidence. A lock file and a build file are one source: a source-only finding is
`medium` at most. When the app states no version, `findings[].version` is the source's.

## `comparison`

Added within version 1. Present when an app and its source were both given.

| Field | Type | Meaning |
|---|---|---|
| `summary` | object | `both`, `only_in_source`, `only_in_source_expected_in_build` (of those, how many the source declares to ship for the app's platform), `only_in_build`, `version_mismatches` |
| `explanations` | object | What each category means, in plain words: `both`, `only_in_source`, `only_in_build`, `version_mismatch` |
| `sdks` | list | One item per SDK in either; see below |

Each `sdks[]` item: `sdk_id`, `name`, `category`, `presence` (`both`, `only_in_source`,
`only_in_build`), `build_version` and `source_version` (or `null`), `version_mismatch`
(both versions known and different, ignoring a leading `v`), `source_ships` (`true` when the
source declares it to ship in a build for the app's platform, `false` when it is declared only
for tests, dev, build tools, unused, or another platform; `null` when the source does not name
it) and `hints` (likely reasons for the difference, in plain words). Items declared to ship
come first among `only_in_source`.

## SARIF

`--format sarif` prints a SARIF 2.1.0 log with one run. Rules and results come from the reports
chosen; every result's location is the scanned file (its path relative to the current folder,
or its name). Levels are `note` or `warning`, never `error`.

| Rule | Level | One result per |
|---|---|---|
| `sdklens/origin/listed-country` | warning | SDK whose owner's country is on a chosen list |
| `sdklens/origin/sources-disagree` | warning | SDK whose sources disagree |
| `sdklens/origin/owner-unknown` | note | SDK with no owner or country facts |
| `sdklens/origin/not-listed` | note | other SDK found |
| `sdklens/kids/third-party-sdk` | note | SDK listed by the kids report |
| `sdklens/kids/unsafe-setting` | warning | child-safety setting set to a value that is not the safer one |
| `sdklens/kids/missing-setting` | note | child-safety setting not found in the build |

Each result's `properties` has `report`, `sdk_id` and `confidence` (and `setting` and `status`
for settings).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scan ran (whether or not SDKs were found) |
| 2 | Usage error: bad arguments or config file (docs/configuration.md), a file that does not exist, an input kind sdklens does not read yet, or a registry with errors |
| 3 | The app could not be read (not a zip, no manifest or Info.plist, corrupt manifest) |

A part of the app that cannot be read (for example one malformed DEX file, or an iOS binary
encrypted by the App Store) does not stop the scan: it is listed in `unreadable` and the exit
code stays 0. The Markdown output lists these first.
