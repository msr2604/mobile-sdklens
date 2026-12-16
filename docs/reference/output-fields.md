# JSON output: every field

Reference for the JSON that `sdklens scan` prints. Start with the [short guide](../output-schema.md). The two reports have [their own page](output-reports.md).

## Top level

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | integer | `6` for this layout |
| `tool` | object | `name` (`"sdklens"`), `version`, `registry_sdks` (how many SDKs the registry knew), `data_license` (`"CC-BY-4.0"`) and `data_credit` (how to credit the registry data) |
| `app` | object | Which app was scanned; see below |
| `summary` | object | Counts and next steps for people and GRC tools; see below. Added in version 2 |
| `findings` | list | SDKs from the registry found in the app; see below |
| `ad_networks` | list | iOS: registry ad networks whose SKAdNetwork ID the app's Info.plist lists. Not findings: see "Info.plist clues" below. Added in version 4 |
| `settings` | list | Known settings of the SDKs found, and what the app sets; see below |
| `age_signals` | list | Platform age-signal APIs (Google Play Age Signals, Apple Declared Age Range) and whether each was found; see below |
| `permissions` | list | Permissions the app asks for: `name`, and `max_sdk` (only asked up to this API level) or `null`. On iOS, the Info.plist usage-description keys (`NSCameraUsageDescription`...), with `max_sdk` `null` |
| `data_reach` | object | Kinds of personal data the app can reach; see below |
| `queries` | list | Packages and providers the app asks to see in `<queries>`, as evidence items |
| `privacy_manifests` | list | iOS privacy manifests (`PrivacyInfo.xcprivacy`) and who each speaks for; see below. Empty on Android |
| `entitlements` | list | iOS entitlements from the main binary's code signature, as evidence items (`value` the key, `detail` the value). Empty on Android or when the binary is unsigned |
| `unmatched` | object | Things that look like third-party code but are not in the registry; see below |
| `unreadable` | list of strings | Parts of the app that could not be read, each with the reason |
| `notes` | list of strings | Other things that affect the result (renamed code, Flutter or React Native apps and what their analyzers could not see, no arm64 slice, how static iOS SDKs are found) |
| `stats` | object | Counts. Android: `dex_files`, `classes`, `packages`, `renamed_classes`, `manifest_components`, `components_without_code` (declared classes found in none of the code read), `looks_packed` (1 when that is nearly all of them), `native_libraries`, `version_files` (including SDK Index files). iOS: `binaries`, `encrypted_binaries`, `frameworks`, `resource_bundles`, `privacy_manifests`, `objc_classes`, `objc_classes_imported`, `linked_libraries`, `usage_descriptions`, and (added in version 4) `info_plist_keys`, `url_schemes`, `query_schemes`, `skadnetwork_ids` (Info.plist clues read) |
| `limits` | string | The limits of the scan, in plain words. Every output carries it |
| `display` | object | `min_confidence` (the `--min-confidence` level), `hidden_findings` (how many SDKs found were left out of `findings` and the reports because their confidence is lower) and `hidden_sdk_ids` |
| `reports` | object | One object per report chosen with `--reports`: `origin` and `kids`, described below. Empty when no report is chosen |
| `frameworks` | list | Cross-platform frameworks found (React Native, Flutter) and the npm or pub packages seen in their files; see below. Empty for a fully native app |
| `source` | object or null | The project's dependency files and the SDKs they declare, with `--source` or `--gradle-deps`; `null` otherwise. See below |
| `comparison` | object or null | The app and its source side by side, when both were given; `null` otherwise. See below |
| `run` | object or null | The run manifest: what produced this result; see below. `null` only for results built in code |

## `summary`

Added in version 2. The same counts as the Markdown "Summary".

| Field | Type | Meaning |
|---|---|---|
| `sdks` | integer | SDKs in `findings` |
| `found`, `possible` | integer | Of those, with strong evidence (`detection` `found`) and with weak evidence only (`possible`) |
| `set_up_only` | integer | Of the `possible` SDKs, those known only from set-up clues (`findings[].set_up_only`). Added in version 4 |
| `ad_networks` | integer | Items in `ad_networks`. Added in version 4 |
| `by_category` | object | SDK count per registry category |
| `by_confidence` | object | SDK count per detection confidence level |
| `owner_status` | object or null | `reports.origin.summary`, or `null` when the origin report was not chosen |
| `kids` | object or null | `reports.kids.summary`, or `null` when the kids report was not chosen |
| `unreadable` | integer | Parts of the app that could not be read |
| `coverage_note` | string or null | Android: when 10% or more of the classes are in short or unnamed packages (renamed by a shrinker), how many: SDKs inside them cannot be named. iOS: for an App Store build (any encrypted binary), how many binaries are encrypted and what that hides |
| `next_steps` | list of strings | Concrete review steps generated from the findings (at most 8), most specific first: get unreadable parts, confirm `possible` SDKs, review ownership records with counsel, review US government list entries with counsel, ask vendors about unrecorded owners, check settings in source, check where self-hostable SDKs send data, run a traffic test, review vendor contracts |

## `app`

| Field | Type | Meaning |
|---|---|---|
| `platform` | string | `android` or `ios`; `unknown` for a source-only scan whose dependency files are not for Android or iOS in particular (a JavaScript or Dart project without native dependency files) |
| `id` | string or null | The package name (Android) or bundle id (iOS); `null` for a saved Gradle report scanned alone |
| `version_name` | string or null | The version shown to users |
| `version_code` | string or null | The internal version number |
| `input_kind` | string | `apk`, `apk_set` (a base APK and its splits), `aab`, `ipa`, `ios_app` (a .app folder), or `source` (no app: a project folder or Gradle report only; `id` is the `applicationId`, pubspec or package.json name, or the folder name; `files` is the folder name) |
| `files` | list of strings | The file names scanned (names only, never full paths) |
| `partial` | boolean | `true` when only part of the app was given, for example a split APK without its base |
| `own_namespaces` | list of strings | Android: package roots treated as the app's own code, from its package name, application class and launcher activities. iOS: the bundle id, the module names of the app's and its extensions' executables, and frameworks whose bundle id starts with the app's (`com.example` for `com.example.app`) |

## `findings[]`

| Field | Type | Meaning |
|---|---|---|
| `sdk_id` | string | The registry id |
| `name` | string | The SDK's name |
| `category` | string | `ads`, `analytics`, `attribution`, `push`, `crash`, `auth`, `payments`, `social`, `platform` or `other` |
| `version` | string or null | The version, from the SDK's version files (Android) or its framework's Info.plist `CFBundleShortVersionString` (iOS; the framework the registry lists first wins); `null` when not visible in the build |
| `version_source` | string or null | The file the version was read from |
| `confidence` | string | Detection confidence: `high`, `medium` or `low` (see "Confidence" below) |
| `detection` | string | `found` (high or medium: strong evidence) or `possible` (low: weak evidence only, such as a string or a `<queries>` entry). Reports never call a `possible` SDK found. Added in version 2 |
| `set_up_only` | boolean | `true` when the only evidence is set-up clues (Info.plist entries on iOS; on Android `<meta-data>` keys and `declared_component`s, whose class is in none of the code read): the app is set up for the SDK, but its code was not seen. Always `low`/`possible`. Reports say "the app is set up for <SDK>", never that its code is in the app. Added in version 4 |
| `same_name_as_app` | string or null | The name start the app's id shares with the SDK's own packages (`com.example`): the SDK may be the app maker's own code. A hint from names only. Added in version 6 |
| `independent_sources` | list of strings | The independent sources of strong evidence, sorted: `android_library` (everything one Android library brings into a build), `ios:<name>` (one iOS framework, dylib or resource bundle; all the bundles the registry gives one SDK count as one, named `ios:<name>+<name>...`; or `ios:binary:<path>` for code in another binary), `source` (the project's dependency files), `framework` (a cross-platform framework's package record). Two or more give `high` |
| `signal_counts` | object | How many evidence items of each kind (`{"class_prefix": 1, "meta_data": 2}`): the raw vector behind the level, for calibration |
| `owner_known` | boolean | `false` while the registry has no owner facts for this SDK |
| `ownership` | object | The registry's owner facts for this SDK, grouped by company; see below |
| `hosting` | list of strings | Where the SDK can send data, from the registry: `vendor_cloud`, `self_hostable`, `on_device`; empty when the registry does not say. Added in version 2 |
| `evidence` | list | What was seen; see below |

### Confidence

Two scales, named apart everywhere. **Detection confidence** (`findings[].confidence`) counts
independent sources of evidence: `high` = strong evidence from two or more sources, `medium` =
from one source (a binary scan of a native Android app is `medium` at most), `low` = weak hints
only (`possible`). **Fact confidence** (`facts[].confidence`) rates an ownership fact's source:
`high` = a regulator filing or a current LEI record, `medium` = the company's own site, a
lapsed LEI record or a negative LEI search, `low` = news or other secondary sources.

Since version 5 a finding is also `low` when its only strong evidence is a name the app's own
code could carry: an iOS framework, Swift module or resource bundle with a common-word name
(Segment, Sentry) that no vendor bundle identifier confirms; or fewer than five Objective-C
classes under a prefix that is short (under 4 characters) or made of plain words (Sentry,
LevelPlay). Any other strong signal of the SDK restores the level. An iOS app's executable and
its extensions' executables count as one source. A `<queries>` entry or a settings key alone
never makes a finding unless the registry lists that exact name as a sign of the SDK.

### Info.plist clues

Added in version 4. An iOS app's own Info.plist can name SDKs it is set up for: a setup key
(`plist_key`, such as `GADApplicationIdentifier`; the key's value is never kept), a URL scheme
(`url_scheme`, such as `fb1234567890`), an `LSApplicationQueriesSchemes` entry
(`query_scheme`, such as `fbapi`) or an SKAdNetwork identifier (`skadnetwork_id`). App Store
builds encrypt the code but not the Info.plist, so these clues are often all that is left. The
app maker writes them, not the SDK, so:

- they never count as an independent source and never raise a finding: an SDK found by its
  code keeps the level its code gives;
- an SDK known only from them is `low` (`possible`) with `set_up_only` `true`;
- SKAdNetwork identifiers never make a finding. Apps list them for every ad network a
  mediation partner may buy from, so they go in `ad_networks` instead.

Each `ad_networks[]` item:

| Field | Type | Meaning |
|---|---|---|
| `sdk_id`, `name`, `category` | string | The registry SDK whose own SKAdNetwork ID it is |
| `sdk_found` | boolean | `true` when the SDK is also in `findings` by evidence other than Info.plist clues |
| `text` | string | The plain sentence reports show ("The app lists X's SKAdNetwork ID (often added for ad mediation partners)...") |
| `evidence` | list | Evidence items of kind `skadnetwork_id` (`value` as written in the app) |

### `findings[].ownership`

All lists are empty when `owner_known` is `false`. How facts are grouped and which count is in
`src/sdklens/core/ownership.py`.

| Field | Type | Meaning |
|---|---|---|
| `owners` | list of strings | Values of the current `owner` facts that count, without repeats. Several when the operating company depends on the region |
| `ultimate_parents` | list of strings | Values of the current `ultimate_parent` facts that count |
| `countries` | list of strings | Every country code named by a current `country_incorporation` or `country_hq` fact, about any company, at any confidence. A flat list for search and tables, not a status: use `reports.origin.sdks[].rules` |
| `sources_disagree` | boolean | `true` when some fact names another in `conflicts_with`; both sides are in `facts` |
| `hosting_caveat` | boolean | `true` when the SDK is `self_hostable` or `on_device`: the owner's country may not say where data goes. Added in version 2 |
| `entities` | list | The companies the facts name; see below. Added in version 2 |
| `facts` | list | Every owner fact, history included, in registry order; see below |

A fact **counts** (can set a status) when it is current (no `valid_to`), its confidence is not
`low` and its source is not `news`. Only counting `owner`, `parent` and `ultimate_parent` facts
put a company in the owner chain; `data_controller` and `publisher` facts never do. A parent
value that is a GLEIF reporting exception (`... (GLEIF: NON_CONSOLIDATING)`) names no company
and puts nothing in the chain.

Each `entities[]` item: `key` (the `entity_id`, or `name:<normalised name>` when the registry
gives none), `entity_id` (or `null`), `name`, `roles` (chain roles from counting facts:
`owner`, `parent`, `ultimate_parent`) and `other_roles` (`data_controller`, `publisher`, or
chain roles stated only by facts that do not count) and `gleif_exception` (the GLEIF code when
the item is not a company but GLEIF's reason for naming no parent, else `null`; added here in
version 6). Facts are grouped by `entity_id`; facts
without one are joined to a company by name (a role fact by its `value`, other facts by their
`scope`).

The country rules are judged in the origin report (`reports.origin.sdks[].rules`, see
[the reports](output-reports.md)), not here. The rules:

| Rule | Countries from |
|---|---|
| `owner_incorporation` | `country_incorporation` facts about owner companies |
| `owner_hq` | `country_hq` facts about owner companies |
| `parent_incorporation` | `country_incorporation` facts about parent companies |
| `parent_hq` | `country_hq` facts about parent companies |
| `ultimate_parent_incorporation` | `country_incorporation` facts about ultimate parents |
| `ultimate_parent_hq` | `country_hq` facts about ultimate parents |

The default rule set (used for `reports.origin` statuses) is all six. Every rule's result is
kept, so a reader can see how the answer changes with the rule.

Each fact has the registry's fields: `field` (`owner`, `parent`, `ultimate_parent`,
`country_incorporation`, `country_hq`, `ownership_percent`, `lei`, `data_controller`,
`publisher`), `value`, `statement`, `source_url`, `source_type`, `retrieved` (YYYY-MM-DD) and
`confidence`; and these, `null`, `false` or empty when unused: `id`, `scope` (the company or
region the fact is about), `entity_id`, `control_type` (`equity`, `contractual_vie`,
`unknown`), `lei_status` (as GLEIF gives it, for example `lapsed`), `valid_from`, `valid_to`,
`valid_to_approx` (`true` when `valid_to` is only the last day a source showed the relation:
shown as "last seen"), `as_of` (the date the source describes: shown as "reported as of"),
`conflicts_with` (ids of facts that disagree), `note`. Computed: `entity_key` (the
`entities[]` key the fact belongs to), `historical` (`true` with a `valid_to`), `counts` (see
above) and `disputed` (on either side of a disagreement).

### Evidence items

Used in `findings[].evidence` and `queries`.

| Field | Type | Meaning |
|---|---|---|
| `kind` | string | Android: `class_prefix`, `manifest_component`, `meta_data`, `native_lib`, `version_file`, `maven_artifact` (a Google Play SDK Index file, `META-INF/<group path>/<artifact>/verification.properties`; `value` is `group:artifact`, no version), `manifest_query`. iOS: `framework_bundle`, `objc_class`, `swift_module`, `linked_library`, `entitlement`, and the Info.plist clues `plist_key`, `url_scheme`, `query_scheme`, `skadnetwork_id` (added in version 4; see "Info.plist clues"). Frameworks: `npm_package`, `pub_package`, `string` (see below). Source (`--source`): `lockfile` (a lock file entry or a resolved Gradle tree line; `location` is `file:line`, `detail` the configuration and version), `declared_dependency` (a build file, version catalog, pubspec.yaml, package.json or config.xml entry) |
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
it declares.

From framework files (any platform):

- `npm_package`: an npm package named exactly by a structured source: a `node_modules/<name>/`
  module path in a React Native bundle. Strong.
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
| `where` | string | Where the setting is made, as the registry says (`manifest meta-data in <application>`, `code: ...`, `server: ...`) |
| `key` | string | The `<meta-data>` name or the code call |
| `status` | string | See below |
| `status_text` | string | The status in plain words. Added in version 2 |
| `value` | string or null | The value found, if any |
| `documented_value` | string | The more protective value, as the SDK's documentation gives it. It is a child-directed value only when `purpose` is `child_directed`. Renamed from `safe_value` in version 2 |
| `purpose` | string | `child_directed` when the vendor documents the setting for children or COPPA (the registry's `purpose`, or else the setting's name, key or doc URL names children, COPPA, an age restriction or under-age users); `privacy` for a general data-collection switch, which no output calls child-directed. Added in version 2 |
| `default_value` | string or null | The SDK's default, when the registry records it; `null` otherwise. Added in version 2 |
| `location` | string or null | Where the value was found |
| `doc_url` | string | The vendor page that defines the setting |
| `note` | string or null | A caveat: for a setting that turns automatic start on or off, that the app may still start the SDK in its own code. Added in version 2 |

`status` is one of:

- `at_documented_value`: found, at the documented value;
- `differs_from_documented_value`: found, with another value;
- `not_found`: not in the build; unless the app sets it in code, the SDK's default applies
  (`status_text` names the default when the registry records it, else says "default not
  recorded");
- `set_in_code`: made in code, which a built app does not show (see `doc_url`);
- `found_in_source`: made in code, and the call was found in the project's source
  (`--source`): `location` is `file:line` (with "and N more" when there are several), `value`
  the argument or assigned value when it is a literal (`called` for a call without one), else
  `null`;
- `server_side`: the registry says it is set on a server;
- `unresolved`: set from a resource (`@string/...`) that sdklens does not resolve yet;
- `not_checked`: a kind of setting sdklens does not check yet.

No output calls a setting "safe" or "unsafe": a documented value says what the vendor documents,
not whether an app is compliant. Only a `child_directed` setting is described as "the value the
vendor documents for child-directed use"; any other is "the more protective value per the
vendor's docs".

On iOS, a setting whose `where` starts with `Info.plist` is checked against the app's
Info.plist top-level values the same way as a `<meta-data>` entry on Android.

## `data_reach`

| Field | Type | Meaning |
|---|---|---|
| `note` | string | Where the data reach comes from, and what can and cannot be attributed |
| `categories` | list | One item per kind of data the app's permissions reach, and (iOS) per kind of data each privacy manifest declares |

Each category has `category` (an id such as `location_precise`), `label`, `permissions` (the
names that give it), `attributed_to` and `sources` (the pages that define the permissions or
data types), `basis` (`permission`, `usage_description` or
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
| `kind` | string | `sdk` (a library found like any SDK) or `platform_api` (an operating-system API, seen through the system framework the app links or the entitlement it is signed with) |
| `below_min_confidence` | boolean | `true` when the SDK was found only below `--min-confidence`, so `found` is shown as `false` |
| `evidence` | list | For `platform_api`: the evidence items behind `found` (`linked_library` `DeclaredAgeRange`, `entitlement` `com.apple.developer.declared-age-range`) |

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
| `bundles` | list | iOS: framework and resource bundles, loose dylibs and Swift modules that are not the app's own and not matched by the registry, as evidence items |

A root has two segments (`io.sentry`), plus one more while it is a namespace shared by many
libraries (`com.google.android.gms.common`, `io.github.alice`). The lists are in
`src/sdklens/core/data/namespaces.toml`.

## `frameworks[]`

One item per cross-platform framework the app is built with. A React
Native or Flutter app is still scanned as an Android or iOS app: native SDKs that plugins
bundle are found by the platform's evidence, and the framework adds its packages.

| Field | Type | Meaning |
|---|---|---|
| `id` | string | `react_native` or `flutter` |
| `name` | string | For people: `React Native` |
| `version` | string or null | The framework's version when the app states it: React Native from `ReactNativeVersion` in older plain bundles. `null` when not visible (Flutter does not store its own version) |
| `version_source` | string or null | The file the version was read from |
| `details` | object | Other facts, strings only. React Native: `bundle` (where), `bundle_format` (`hermes` or `plain_js`), `hermes_bytecode_version`, `strings` (how many in the Hermes string table). Flutter: `snapshot` (the Dart AOT snapshot read), `dart_version` (the Dart version string in libflutter.so or Flutter.framework, for example `3.13.7 (stable)`) |
| `packages` | list | npm or pub packages seen; see below |

Each package:

| Field | Type | Meaning |
|---|---|---|
| `ecosystem` | string | `npm` or `pub` |
| `name` | string | The package name |
| `version` | string or null | When the source states it |
| `role` | string | `dependency` (third-party), `framework` (the framework itself: `flutter`, `react-native`, `@react-native/...`), `app` (the Dart package holding `main.dart`), `generated` (`flutter_gen`) |
| `strength` | string | `strong` when some evidence names the package exactly (`npm_package`, `pub_package`); `weak` when it was seen only inside other strings |
| `sdk_id` | string or null | The registry SDK whose `npm:` or `pub:` lockfile name this package is; `null` when none (or the role is not `dependency`) |
| `native_sdk_found` | boolean | `true` when that SDK was also found by the platform's own evidence (classes, frameworks, libraries): the plugin and the native SDK it wraps are both there. `false` for an SDK seen only through its package (JavaScript or Dart only, or a native part the scan did not see) |
| `evidence` | list | Evidence items (`npm_package`, `pub_package` or `string`) |

What is not visible: release React Native bundles drop most module paths, so npm packages are
found mostly through asset paths and error messages, and many are missed. Hermes files are
read for bytecode versions whose layout was checked against Hermes' source (59, 62, 71, 74,
76, 83 to 90, 96 to 100); others are listed in `unreadable` as unsupported. A Flutter app built with
`--obfuscate` hides `package:` URIs: the notes say "Dart package names not visible (possibly
obfuscated)" rather than "none".

## `source`

Present with `--source DIR`, `--gradle-deps FILE`, or the config keys
`source` and `gradle_deps` ([configuration.md](../configuration.md)); `null` otherwise. How the files
are read, and their limits, are in [source.md](../source.md).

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
(`platform(...)`), `unreferenced` (a version catalog entry no build file read uses) or `other_platform` (a Kotlin
Multiplatform source set for a target other than Android and iOS).

When an app is scanned too, the SDKs found in both get the source's evidence items added to
`findings[].evidence`; an app finding and a source entry are independent, so such findings are
`high` confidence. A lock file and a build file are one source: a source-only finding is
`medium` at most. When the app states no version, `findings[].version` is the source's.

## `comparison`

Present when an app and its source were both given.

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

## `run`

The run manifest (`src/sdklens/core/run.py`): `sdklens_version`, `python_version`,
`platform` (operating system and machine), `readytoship_version`, `registry_path`,
`registry_version`, `registry_content_hash` (`sha256:<hex>` over the registry's files),
`registry_sdks`, `config_path` and `config_sha256` (or `null`), `inputs` (each `name`, `kind`
(`file`, `folder`, `other`, `missing`), `size`, `sha256`; for a folder, `size` is the bytes of
every file in it and `sha256` a tree hash over each file's relative path and SHA-256 in sorted
order, symbolic links not followed, or both `null` above 20,000 files or 1 GiB), `started_at` (UTC, ISO 8601),
`duration_seconds`, `peak_rss_bytes` (or `null`), `status` (`complete`, or `incomplete` when
something is in `unreadable`), `findings` (SDKs found before `--min-confidence`) and
`unreadable` (a count). The Markdown footer shows the versions, the registry hash prefix and
the scan time, and the last line says how to report a wrong or outdated fact.

`sdklens batch` writes `batch.json` with the same `registry_version`, `registry_content_hash`
and `registry_sdks`; `--resume` scans again any app whose JSON was made with another registry.
