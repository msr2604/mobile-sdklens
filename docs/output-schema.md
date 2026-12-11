# sdklens scan output (JSON, schema version 5)

`sdklens scan APP --format json` prints one JSON object. Options are in
[configuration.md](configuration.md). This page describes every field.
Fields are never renamed or removed within a schema version. New fields may be added, and are
marked here as added; programs should ignore fields they do not know.
Programs reading the output should check `schema_version` first.

`--format markdown` prints the same content for people to read. The Markdown layout is not a
stable interface; use the JSON for tools. Every string in the JSON is the exact value seen;
C1 control characters and Unicode direction marks (U+061C, U+200E, U+200F, U+202A to U+202E,
U+2066 to U+2069) and U+2028/U+2029 are written as `\uXXXX` escapes (C0 controls already are),
so the raw text is safe to print in a terminal. A lone UTF-16 surrogate in a JSON file the app or
project holds (`"\ud800"`) is replaced by U+FFFD, so every output is valid UTF-8. The Markdown
escapes the same characters and all Markdown structure in values taken from the app.

## Changes in schema version 5

Version 5 changes what the origin report's `status` means. Programs that read
`reports.origin` must handle the new value.

- `reports.origin.sdks[].status`: new value `review`. A country on a chosen list is in the
  SDK's records, but not as a confirmed, undisputed country of the owner or its parents.
  `listed` now needs a confirmed owner and a listed country from a fact no other source
  disputes; in version 4 a disputed fact could set `listed`, and a listed parent country was
  dropped when no confirmed fact named the owner.
- `reports.origin.sdks[]`: added `review` (why the status is `review`). `lists` is now filled
  only when `status` is `listed` or `review`; in version 4 it could be filled with
  `owner_unknown`.
- `reports.origin.sdks[].rules[]`: `status` can be `review`; each `countries[]` item gained
  `disputed`.
- `reports.origin.sdks[].entities[]` and `owner_chain[]`: added `gleif_exception`. A value
  such as `No consolidating parent reported (GLEIF: NON_CONSOLIDATING)` is not a company: it
  no longer has a chain role, and `findings[].ownership.ultimate_parents` no longer lists it.
- `reports.origin.summary` (and `summary.owner_status`): added `review`.
- `reports.kids`: added `other_sdks` and `other_sdks_note` (registry SDKs found that are not
  ad, analytics or attribution SDKs, such as push or crash SDKs; version 4 left them out of
  the report), `summary.other_sdks`, `summary.child_directed_settings` and
  `summary.child_directed_checked`, and the rule `coppa_definitions`. The rules are now shown
  whenever any registry SDK is found.
- Setting texts: `not_found` no longer states that the SDK's default applies as a fact (the
  app may set it in code); `found_in_source` says sdklens does not judge the value.
- Detection: more cases give `low` (`possible`) instead of `medium`; see "Confidence".
- SARIF: new rules `sdklens/origin/country-list-review` and `sdklens/scan/coverage`;
  `sdklens/kids/setting-differs` is a warning only for a child-directed setting; each rule's
  default level now matches its results.

## Changes in schema version 4

Version 4 adds Info.plist clues for iOS apps: what an app is *set up for*, readable even in
App Store (FairPlay-encrypted) builds. No field was renamed or removed.

- New evidence kinds `plist_key`, `url_scheme`, `query_scheme` and `skadnetwork_id`
  (configuration clues; see "Info.plist clues" below).
- `findings[]`, `reports.origin.sdks[]` and `reports.kids.sdks[]`: added `set_up_only`.
- Added `ad_networks` (top level): ad networks whose SKAdNetwork ID the app lists. They are
  not findings.
- `summary`: added `set_up_only` and `ad_networks`; `reports.kids.summary` added
  `sdks_set_up_only`.
- `stats` (iOS): added `info_plist_keys`, `url_schemes`, `query_schemes`, `skadnetwork_ids`.
- SARIF: a `sdklens/kids/setting-differs` result for a `set_up_only` SDK is a note, not a
  warning; every result's `properties` gained `set_up_only`.

## Changes in schema version 3

Version 3 adds the US government lists that name companies; no field was renamed or removed.

- `reports.origin`: added `us_lists` (the US lists applied) and `us_lists_note`; `summary`
  gained `us_lists` (so `summary.owner_status` has it too); each `sdks[]` item gained
  `us_lists` (the reviewed list matches for its companies). See "US government lists" below.
- SARIF: new rule `sdklens/origin/us-government-list`.

## Changes in schema version 2 (sdklens 0.1.0)

Version 2 renames and removes fields, so it is a new version. Changes from version 1:

- Added `summary` (top level): counts and next steps.
- `findings[]`: added `detection` (`found` or `possible`) and `hosting`.
- `findings[].ownership`: added `hosting_caveat`, `entities` and `country_rules`; each fact
  gained `entity_id`, `entity_key`, `as_of`, `valid_to_approx` and `counts`. `owners` and
  `ultimate_parents` now list only facts that count (current, not low confidence, not news).
- `settings[]`: `safe_value` renamed `documented_value`; `status` values renamed (`safe` to
  `at_documented_value`, `not_safe` to `differs_from_documented_value`, `not_set` to
  `not_found`, `not_visible` to `set_in_code`, `in_source` to `found_in_source`) and
  `server_side` added; added `status_text`, `note`, `purpose` and `default_value`.
- `reports.origin`: rebuilt on the entity view. `summary` gained `parent_unknown`, `possible`
  and a separate `sources_disagree` count (no longer a status); `sdks[]` gained
  `detection`, `status_text`, `status_short`, `rule_set`, `rules`, `entities`, `vie` (replaces
  `contractual_control`), `hosting`, `reported` and `other_entities`; `countries[]` and
  `historical[]` items use the fact layout below (`value` holds the country code; `code` is
  gone). `doj_context` is `null` unless an SDK found has a country on the DOJ list; its
  `categories[]` lost `applies_if`, and it gained `sdks`, `intro`, `counting`, `cannot_know`
  (replacing `note` and `window`). Added `rule_set`, `rules`, `determination_note` and
  `doj_not_shown`. `country_lists[]` take their `citation` and `note` from the report's own
  checked data, and gained `unnamed_regions` and `unnamed_region_note`.
- `reports.kids`: setting statuses as in `settings[]` (`found_safe` and `found_unsafe` are
  gone); `safe_value` renamed `documented_value`; `summary` gained `sdks_possible`,
  `sdks_without_documented_settings`, `settings`, `checked` and `not_visible`; `sdks[]` gained
  `detection` and `documented_settings`; added `rules_not_shown`; `age_signals[]` use `sdk_id`
  (was `id`) and carry `below_min_confidence`.
- `reports.origin`: added `corrections_url`; fact items gained `id` and `statement`; every
  `source` gained `stale`.
- `app.id` is `null` for a scan of a saved Gradle report alone (`--gradle-deps` without an app
  or project folder).
- `run.inputs[]`: a folder now has a `size` and a tree hash in `sha256`.
- The evidence kind `privacy_manifest`, reserved in version 1 and never emitted, is removed.
- SARIF: new rule ids (see "SARIF"), fewer results, `partialFingerprints`.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | integer | `5` for this layout |
| `tool` | object | `name` (`"sdklens"`), `version`, and `registry_sdks` (how many SDKs the registry knew) |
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
| `stats` | object | Counts. Android: `dex_files`, `classes`, `packages`, `renamed_classes`, `manifest_components`, `native_libraries`, `version_files` (including SDK Index files). iOS: `binaries`, `encrypted_binaries`, `frameworks`, `resource_bundles`, `privacy_manifests`, `objc_classes`, `objc_classes_imported`, `linked_libraries`, `usage_descriptions`, and (added in version 4) `info_plist_keys`, `url_schemes`, `query_schemes`, `skadnetwork_ids` (Info.plist clues read) |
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
| `set_up_only` | integer | Of the `possible` SDKs, those known only from Info.plist clues (`findings[].set_up_only`). Added in version 4 |
| `ad_networks` | integer | Items in `ad_networks`. Added in version 4 |
| `by_category` | object | SDK count per registry category |
| `by_confidence` | object | SDK count per detection confidence level |
| `owner_status` | object or null | `reports.origin.summary`, or `null` when the origin report was not chosen |
| `kids` | object or null | `reports.kids.summary`, or `null` when the kids report was not chosen |
| `unreadable` | integer | Parts of the app that could not be read |
| `coverage_note` | string or null | When 10% or more of the classes are in short or unnamed packages (renamed by a shrinker), how many: SDKs inside them cannot be named |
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
| `set_up_only` | boolean | `true` when the only evidence is Info.plist clues: the app is set up for the SDK, but its code was not seen. Always `low`/`possible`. Reports say "the app is set up for <SDK>", never that its code is in the app. Added in version 4 |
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
| `countries` | list of strings | Every country code named by a current `country_incorporation` or `country_hq` fact, about any company, at any confidence. A flat list for search and tables, not a status: use `country_rules` |
| `sources_disagree` | boolean | `true` when some fact names another in `conflicts_with`; both sides are in `facts` |
| `hosting_caveat` | boolean | `true` when the SDK is `self_hostable` or `on_device`: the owner's country may not say where data goes. Added in version 2 |
| `entities` | list | The companies the facts name; see below. Added in version 2 |
| `country_rules` | list | One item per named rule; see below. Added in version 2 |
| `facts` | list | Every owner fact, history included, in registry order; see below |

A fact **counts** (can set a status) when it is current (no `valid_to`), its confidence is not
`low` and its source is not `news`. Only counting `owner`, `parent` and `ultimate_parent` facts
put a company in the owner chain; `data_controller` and `publisher` facts never do. A parent
value that is a GLEIF reporting exception (`... (GLEIF: NON_CONSOLIDATING)`) names no company
and puts nothing in the chain.

Each `entities[]` item: `key` (the `entity_id`, or `name:<normalised name>` when the registry
gives none), `entity_id` (or `null`), `name`, `roles` (chain roles from counting facts:
`owner`, `parent`, `ultimate_parent`) and `other_roles` (`data_controller`, `publisher`, or
chain roles stated only by facts that do not count). Facts are grouped by `entity_id`; facts
without one are joined to a company by name (a role fact by its `value`, other facts by their
`scope`).

Each `country_rules[]` item: `rule`, `entities` (keys of the companies at the rule's level),
`countries` (codes from counting facts) and `state` (`countries`, `no_entity` when no counting
fact puts a company at that level, or `no_country` when there are companies but no counting
country fact for them). The rules:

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

## `reports.origin`

For each SDK found: the companies its ownership records name, the countries each named rule
picks from the owner chain, and which chosen country lists name them. Not legal advice;
evidence for review. It never says whether a rule applies, whether a threshold is met or
whether a company is a covered person.

| Field | Type | Meaning |
|---|---|---|
| `limits` | string | The report's limits note |
| `corrections_url` | string | Where to report a wrong or outdated fact (CORRECTIONS.md); every Markdown report ends with it |
| `min_confidence`, `hidden_below_min_confidence` | string, integer | As in `display` |
| `rule_set` | object | The rules behind `status`: `id` (`default`), `rules` (rule ids), `text` |
| `rules` | list | Every named rule: `id`, `text` (see `findings[].ownership`) |
| `country_lists` | list | The lists applied: `id`, `label` (`DOJ 28 CFR 202.601 list`, `PADFA list`), `citation`, `countries`, `note`, `source_url`, `retrieved`, `unnamed_regions` and `unnamed_region_note` (codes a list does not name separately, such as Hong Kong for PADFA, and what to say instead of "not on the list") |
| `ownership_tests` | list | The ownership test behind each list applied: `list`, `percent` (50 for the DOJ rule, 20 for PADFA), `text`, `citation`, `source_url`, `retrieved`. The Markdown shows them only when an SDK has a country on a list |
| `determination_note` | string | Percentages are not a covered-person determination; consult counsel |
| `us_lists` | list | The US government lists applied (`--us-lists`): `id`, `name`, `short_name`, `authority` (`bis`, `fcc` or `ofac`), `legal_basis`, `about` (what the list is, in plain words), `source_url`, `retrieved`, `as_of`, `note`. Added in version 3 |
| `us_lists_note` | string | What the list results mean and do not mean. Added in version 3 |
| `summary` | object | How many SDKs have each `status` (`listed`, `review` (added in version 5), `not_listed`, `parent_unknown`, `owner_unknown`), how many have `sources_disagree`, how many are `possible`, how many of the listed and review SDKs rest on weak evidence only (`listed_possible`, `review_possible`), how many have a company linked to an entry on a chosen US list (`us_lists`, added in version 3), how many have an owner recorded outside the United States (`owner_outside_us`) and how many have a recorded stake at or above a list's percentage (`stakes`) |
| `questions` | list | Questions for counsel and vendors that follow from what the scan found, never findings: `when` (`listed`, `foreign_owner`, `vendor`, `payments` or `stake`), `sdks` (ids), `names`, `text`, `citation`, `source_url`, `retrieved` |
| `stake_note` | string | What sdklens does not do with a recorded stake (add up, follow through other companies, place the holder) |
| `sdks` | list | One item per SDK found; see below |
| `doj_context` | object or null | The DOJ rule's definition of "bulk" and its thresholds, only when the DOJ list is applied and an SDK found has a country on it under the default rules; else `null`. See below |
| `doj_not_shown` | string or null | The text shown instead of `doj_context` when the DOJ list is applied but no SDK is on it. It says this is not a finding that the DOJ rule does not apply, and names 28 CFR 202.302 |

Each `sdks[]` item:

| Field | Type | Meaning |
|---|---|---|
| `sdk_id`, `name`, `category`, `confidence`, `detection` | string | As in `findings` |
| `set_up_only` | boolean | As in `findings`. The ownership facts are about the SDK's vendor; the app is only set up for it. Added in version 4 |
| `status` | string | Under the default rules, from counting facts only, the first that applies: `listed` when a confirmed owner is recorded and a rule picks a country on a chosen list from a fact no other source disputes; `review` (added in version 5) when a counting country fact in the SDK's records names a listed country but could not set `listed` (see `review`); `owner_unknown` when there is no owner or no owner country; `parent_unknown` when the owner's countries are on no list but no parent, or no parent country, is recorded (a parent may exist); `not_listed` otherwise. `not_listed` describes the recorded facts only: it is not a finding that the SDK or its owner is outside any rule |
| `status_text`, `status_short` | string | The status in plain words |
| `rule_set` | list of strings | The rules behind `status` |
| `lists` | list of strings | Ids of the chosen lists behind the status: for `listed`, the lists naming the undisputed countries the rules picked; for `review`, the lists naming the countries to review; empty for every other status |
| `review` | list | Only with status `review`: one item per listed country fact that could not set `listed`: `reason`, `text` (the reason in plain words), `country`, `name`, `entity` (the company it is recorded for) and `lists`. `reason` is `sources_disagree` (another source disputes the fact), `owner_not_confirmed` (recorded for a parent, but no counting fact names the owner), `outside_owner_chain` (recorded for a company that no counting fact makes owner or parent, such as a publisher or data controller) or `unnamed_region` (the country is not on a chosen list, but that list does not name the region separately: Hong Kong or Macau under PADFA; `lists` then names that list). Added in version 5 |
| `owner_known` | boolean | `false` when the registry marks the owner as unknown |
| `sources_disagree` | boolean | Some facts are linked by `conflicts_with`; both sides are listed |
| `owner_outside_us` | boolean | A recorded country of the owner (incorporation or headquarters) is not the United States |
| `stakes` | list | Current ownership stakes on file at or above the percentage of a chosen list's test: `percent` (the first percentage in the fact), `value` and `scope` as the source states them, `at_or_above` (list ids), `source`. Shown to check; never added up, never a status |
| `vie` | list | Each `parent` that controls the owner company by contracts (VIE), with the `scope` the contracts cover; only from current counting parent facts whose scope is an owner company |
| `hosting` | object or null | The registry's hosting entry (`modes`, `statement`, `source_url`, `retrieved`) and `caveat`, set when the SDK is self-hostable or on-device: "This SDK can send data to a server the app maker runs; the owner's country may not say where data goes." |
| `rules` | list | One item per named rule: `rule`, `text`, `entities` (company names), `countries` (each `code`, `name`, `lists` and, since version 5, `disputed`: every fact giving this country at this level is disputed by another source) and `status`: `listed`, `review` (a listed country, but only from disputed facts; added in version 5), `not_listed`, `no_entity` or `no_country`. This is the sensitivity view: how the answer changes with the rule |
| `entities` | list | As in `findings[].ownership.entities`, plus `gleif_exception` (added in version 5): the GLEIF code when the item is not a company but GLEIF's reason for naming no parent, else `null` |
| `owner_chain` | list | Current counting `owner`, `parent`, `ultimate_parent` and `ownership_percent` facts, in that order, grouped when several sources state the same: `role`, `value`, `scope`, `entity`, `entity_id`, `gleif_exception` (as in `entities`; added in version 5), `control_type`, `note`, `disputed`, `sources` (each `url`, `source_type`, `retrieved`, `as_of`, `confidence`, `stale`) |
| `countries` | list | Current counting country facts (fact layout below), each with `name` and `lists` |
| `reported` | list | Current facts that do not count (news or low confidence): shown as reported, not confirmed |
| `other_entities` | list | Current `data_controller` and `publisher` facts: shown apart, never ownership |
| `historical` | list | Facts with a `valid_to`: never counted as current |
| `us_lists` | list | Companies in this SDK's records that a reviewed registry link ties to an entry on a chosen US government list; see below. Never changes `status`. Added in version 3 |

The fact layout used by `countries`, `reported`, `other_entities` and `historical`: `id` (the
registry's fact id, or `null`), `field`, `value` (for a country fact, the code), `statement`
(the registry's sentence for the fact), `scope`, `entity` (the company name it belongs to),
`entity_id`, `control_type`, `valid_from`, `valid_to`, `valid_to_approx`, `disputed`, `note`,
`source` (`url`, `source_type`, `retrieved`, `as_of`, `confidence`, and `stale`: `true` when the
source was last read more than 12 months before the scan); country facts add `name` and
`lists`. The Markdown prints each country fact under its company with its own source (and its
statement where sources disagree), and marks stale sources.

`doj_context`: `sdks` (the SDKs on the DOJ list that bring it in), `intro` (what the rule
regulates: certain covered data transactions by U.S. persons, 202.210, 202.301, 202.401),
`counting` (the rule's definition of "bulk": per covered data transaction, or aggregated across
covered data transactions involving the same U.S. person and the same foreign person or
covered person, over the preceding 12 months, 202.205), `cannot_know` (sdklens cannot see
transactions, counterparties or volumes; consult counsel), `citation`, `source_url`,
`retrieved`; `categories` (each `id`, `label`, `more_than`, `counted` (`U.S. devices` or `U.S.
persons`), `app_can_reach`, `reach` (the `data_reach` categories behind it: `category`,
`label`, `attributed_to`), `note`, `definition`, `definition_url`); and `other` (combined data
202.205(g), government-related data 202.222, 'omic data, and the kinds of transactions: `id`,
`text`, `citation`, `source_url`, `retrieved`). The covered personal identifiers row always
notes that networked SDKs typically receive IP addresses and device identifiers, which are
listed identifiers (202.234). The thresholds and texts are data, in
`src/sdklens/reports/origin/data/doj_rule.toml`.

### US government lists (`reports.origin.sdks[].us_lists[]`)

Added in version 3. A company counts when a current counting fact names it as the SDK's
owner, parent, ultimate parent, data controller or publisher, and a link in the registry's
`us_lists.toml` ties its `entity_id` to a list entry. Names are never matched. Each item:

| Field | Type | Meaning |
|---|---|---|
| `entity`, `entity_id` | string | The company, as the registry names it, and its registry id |
| `role` | string | Its most senior role in this SDK: `owner`, `parent`, `ultimate_parent`, `data_controller` or `publisher`; `roles` lists all |
| `lists` | list of strings | The chosen lists the entry is on |
| `role_scope` | string or null | When every fact giving the role is scoped, the scope: a region for an owner ("Chinese-mainland accounts"), or the company a parent fact is about. `null` when the role is unscoped |
| `role_sources` | list | The facts the role rests on: `source_url`, `retrieved`, `as_of`, `old` (true when `as_of`, or `retrieved` if there is none, is more than 12 months before the scan) |
| `text` | string | One neutral sentence: "The owner's parent, X, as parent of Z, appears on the OFAC SDN List as 'Y' (OFAC record 1; programs ...)." (the scope clause only when `role_scope` is set) |
| `entry` | object | The entry as published: `id`, `listed_name`, `aliases`, `addresses`, `identifiers`, `listed_under`, `citations` (each `kind` (`federal_register` or `fcc_public_notice`), `cite` (`84 FR 22961`), `date`, `document` (FR document number), `url`), `record_id` and `programs` (OFAC), `listed_on`, `note`, `source` (`url`, `retrieved`, `as_of`, `stale`) |
| `link` | object | Why the registry treats them as the same company: `basis` (`identifier`, `name_and_address` or `name_and_city`), `basis_text`, `statement`, `source_urls`, `retrieved`, `stale` |

## `reports.kids`

Ad, analytics, attribution and tracking SDKs and their settings that matter for children's
data: child-directed or COPPA settings, and general data-collection switches (told apart by
`purpose`). Every other registry SDK found (push, crash, login and so on) is listed apart in
`other_sdks`, because it is also another company's code in the app; sdklens does not see what
any SDK collects. The report does not decide whether an app is directed to children, who is a
"third party" under COPPA, or whether a rule applies. With `--min-confidence`, a report that lists no SDK says how many were hidden instead
of "none found".

| Field | Type | Meaning |
|---|---|---|
| `scope_note`, `limits` | string | What the report does and does not do |
| `min_confidence`, `hidden_below_min_confidence` | string, integer | As in `display` |
| `summary` | object | `sdks` (how many are listed), `sdks_possible`, `sdks_set_up_only` (added in version 4), `sdks_without_documented_settings` (SDKs for which the registry lists no settings: unknown, not zero), `settings` (settings listed), `checked` (read in the build: at or differing from the documented value), `not_visible` (`set_in_code`, `server_side`, `unresolved`, `not_checked`), a count per setting `status`, and, since version 5, `other_sdks` (how many are in `other_sdks`), `other_settings_checked` and `other_settings_differ` (settings of those other SDKs, kept out of the counts before), `child_directed_settings` (settings whose `purpose` is child-directed, in the registry for the SDKs listed) and `child_directed_checked` (how many of those were read in the build) |
| `sdks` | list | SDKs whose registry category is `ads`, `analytics` or `attribution`, or whose own privacy manifest says `NSPrivacyTracking` is true: `sdk_id`, `name`, `category`, `confidence`, `detection`, `set_up_only` (added in version 4), `reasons`, `documented_settings` (`false` when the registry lists none), `settings`, `privacy_manifests` (`location`, `tracking`, `tracking_domains`, `error`) |
| `other_sdks`, `other_sdks_note` | list, string | Every other registry SDK found, in the same layout as `sdks`, and the note shown with them: sdklens does not see what they collect; check each vendor's documentation. Added in version 5 |
| `age_signals` | list | `sdk_id`, `name`, `found`, `kind`, `below_min_confidence`, as in the top-level `age_signals` |
| `data_reach` | list | Data-reach categories that matter for children (location, contacts, camera, microphone, advertising ID): `category`, `label`, `attributed_to`, `basis` |
| `rules` | list | The rule text cited: `id`, `text`, `citation`, `source_url`, `retrieved` (from `src/sdklens/reports/kids/data/coppa.toml`): who COPPA binds (16 CFR 312.3), separate consent for disclosure to third parties (312.5(a)(2); compliance by 2026-04-22), the internal-operations exception (312.5(c)(7)) and, since version 5, the rule's definitions (`coppa_definitions`, 312.2). The Markdown shows them when `sdks` or `other_sdks` lists an SDK |
| `rules_not_shown` | string or null | The one line shown instead of the rules when neither list has an SDK |

Each setting has the fields of `settings[]` except `sdk_id`.

## `source`

Present with `--source DIR`, `--gradle-deps FILE`, or the config keys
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

## SARIF

`--format sarif` prints a SARIF 2.1.0 log with one run. Rules and results come from the reports
chosen; every result's location is the scanned file (its path relative to the current folder,
or its name, as a relative URI with spaces, `#`, `%` and non-ASCII characters
percent-encoded). Results are emitted only where there is something to review; an SDK whose
recorded countries are on no chosen list, or that is merely listed by the kids report, gets no
result. Levels are `note` or `warning`, never `error`. Few or no results do not show that an
app has no third-party SDKs: when parts could not be read, SDKs were hidden by
`--min-confidence`, or the scan made notes, one `sdklens/scan/coverage` result says so.

| Rule id (stable) | Name | Level | One result per |
|---|---|---|---|
| `sdklens/origin/country-list-match` | `CountryListMatchInOwnershipRecord` | note | SDK with status `listed` |
| `sdklens/origin/country-list-review` | `ListedCountryInRecordsNeedsReview` | note | SDK with status `review` (properties add `lists` and `reasons`). Added in version 5 |
| `sdklens/origin/sources-disagree` | `OwnershipSourcesDisagree` | note | SDK whose ownership sources disagree |
| `sdklens/origin/owner-not-recorded` | `OwnerNotRecorded` | note | SDK with no owner, or no owner country, recorded |
| `sdklens/origin/us-government-list` | `CompanyInOwnershipRecordOnUsGovernmentList` | note | SDK with a company in its records linked to an entry on a chosen US government list (properties add `us_lists` and `entries`). Added in version 3 |
| `sdklens/kids/setting-differs` | `KidsSettingNotAtDocumentedValue` | warning for a child-directed setting; note for a general data-collection switch (since version 5) and for a `set_up_only` SDK (since version 4) | setting found with a value other than the more protective one the vendor documents (the message gives its `purpose`) |
| `sdklens/kids/setting-not-found` | `KidsSettingNotFound` | note | setting not found in the build |
| `sdklens/scan/coverage` | `ScanCoverage` | note | scan, at most one: what it could not read or did not show (properties: `incomplete`, `unreadable`, `hidden_below_min_confidence`, `notes`). Added in version 5 |

Each rule has `shortDescription`, `fullDescription`, `help` and `helpUri`. Each result has
`partialFingerprints` (`sdklens/v1`: a SHA-256 of the rule id, SDK id and setting key, stable
across runs) and `properties`: `report`, `sdk_id`, `confidence`, `set_up_only` (added in version 4; the message
then says the app is set up for the SDK) (and `setting` and `status` for
settings, `lists` for a list match). `runs[0].tool.driver` has `version`, `semanticVersion` and
`informationUri`; `runs[0].properties` has `app_id`, `limits` and `run` (the run manifest).

## Exit codes

`sdklens scan`:

| Code | Meaning |
|---|---|
| 0 | The scan ran (whether or not SDKs were found) |
| 2 | Usage error: bad arguments or config file (docs/configuration.md), a file that does not exist, an input kind sdklens does not read yet, or a registry with errors |
| 3 | The app could not be read (not a zip, no manifest or Info.plist, corrupt manifest, too large, no permission) |

`sdklens registry validate`: 0 when the registry has no errors (warnings allowed), 1 when it
has errors.

`sdklens batch LISTFILE|DIR --out DIR`: 0 when every app was scanned, 2 for a usage error (no
apps found, an unreadable list), 3 when at least one app failed (see `errors.jsonl`). Each app's
JSON in `apps/` is this document; `findings.csv` and `findings.jsonl` have one row per (app,
SDK): `app`, `input`, `sha256`, `app_id`, `platform`, `sdk_id`, `sdk_name`, `category`,
`version`, `confidence`, `set_up_only`, `independent_sources` (a count), `signal_kinds`, `countries` (from
`findings[].ownership.countries`); `apps.csv` has `app`, `input`, `sha256`, `app_id`,
`platform`, `status`, `findings`, `unreadable`, `exit_code`, `duration_seconds`,
`peak_rss_bytes`.

A part of the app that cannot be read (for example one malformed DEX file, or an iOS binary
encrypted by the App Store) does not stop the scan: it is listed in `unreadable` and the exit
code stays 0. The Markdown output lists these right after the summary.
