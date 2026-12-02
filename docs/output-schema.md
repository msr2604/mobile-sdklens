# sdklens scan output (JSON, schema version 1)

`sdklens scan APP --format json` prints one JSON object. This page describes every field.
Fields are only added in a new version of the schema, never renamed or removed within one.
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
| `age_signals` | list | Platform age-signal libraries (Google Play Age Signals) and whether each was found |
| `permissions` | list | Permissions the app asks for: `name`, and `max_sdk` (only asked up to this API level) or `null` |
| `data_reach` | object | Kinds of personal data the app can reach; see below |
| `queries` | list | Packages and providers the app asks to see in `<queries>`, as evidence items |
| `unmatched` | object | Things that look like third-party code but are not in the registry; see below |
| `unreadable` | list of strings | Parts of the app that could not be read, each with the reason |
| `notes` | list of strings | Other things that affect the result (renamed code, Flutter or React Native code not read yet) |
| `stats` | object | Counts: `dex_files`, `classes`, `packages`, `renamed_classes`, `manifest_components`, `native_libraries`, `version_files` |
| `limits` | string | The limits of the scan, in plain words. Every output carries it |

## `app`

| Field | Type | Meaning |
|---|---|---|
| `platform` | string | `android` (later also `ios`) |
| `id` | string | The package name (Android) or bundle id (iOS) |
| `version_name` | string or null | The version shown to users |
| `version_code` | string or null | The internal version number |
| `input_kind` | string | `apk`, `apk_set` (a base APK and its splits), `aab` |
| `files` | list of strings | The file names scanned (names only, never full paths) |
| `partial` | boolean | `true` when only part of the app was given, for example a split APK without its base |
| `own_namespaces` | list of strings | Package roots treated as the app's own code, from its package name, application class and launcher activities |

## `findings[]`

| Field | Type | Meaning |
|---|---|---|
| `sdk_id` | string | The registry id |
| `name` | string | The SDK's name |
| `category` | string | `ads`, `analytics`, `attribution`, `push`, `crash`, `auth`, `payments`, `social`, `platform` or `other` |
| `version` | string or null | The version, from the SDK's version files; `null` when unknown |
| `version_source` | string or null | The file the version was read from |
| `confidence` | string | `high`, `medium` or `low` (REQUIREMENTS.md section 7) |
| `owner_known` | boolean | `false` while the registry has no owner facts for this SDK |
| `evidence` | list | What was seen; see below |

Owner facts, parent chains and countries are added to the output by the `origin` report
(phase 3). They are not part of schema version 1.

### Evidence items

Used in `findings[].evidence` and `queries`.

| Field | Type | Meaning |
|---|---|---|
| `kind` | string | `class_prefix`, `manifest_component`, `meta_data`, `native_lib`, `version_file`, `manifest_query` (and for later platforms `framework_bundle`, `objc_class`, `privacy_manifest`, `lockfile`, `string`) |
| `value` | string | What was seen: a registry package prefix, a component class, a `<meta-data>` name, a library or file name |
| `location` | string | Where: `classes2.dex`, `AndroidManifest.xml <application>`, `lib/arm64-v8a/libfoo.so`. With several input files, the file name comes first: `split.apk!lib/...` |
| `detail` | string or null | Extra facts: the version a version file names, a `<meta-data>` value, `"412 classes in 37 packages"` for a package match, the ABIs of a native library |

How code matches: a package matches a registry prefix only on a package boundary
(`com.facebook.ads` matches `com.facebook.ads.internal`, not `com.facebook.adsx`), and each
package counts for the most specific prefix only. One `class_prefix` item sums all packages
under one prefix.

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
- `not_checked`: a kind of setting sdklens does not check yet.

## `data_reach`

| Field | Type | Meaning |
|---|---|---|
| `note` | string | Why data reach is given for the whole app |
| `categories` | list | One item per kind of data the app's permissions reach |

Each category has `category` (an id such as `location_precise`), `label`, `permissions` (the
names that give it), `attributed_to` (`"app"`) and `sources` (the pages that define the
permissions). The mapping is in `src/sdklens/core/data/data_reach.toml`.

`attributed_to` is always `"app"` in version 1: the build merges every library's permissions
into one manifest, so the finished app does not show which SDK asked for which permission.
"Can reach" never means "sends".

## `unmatched`

Leads for growing the registry. These are not findings.

| Field | Type | Meaning |
|---|---|---|
| `package_roots` | list | Code package roots that are not the app's own, not platform code (`android`, `androidx`, `kotlin`...), not renamed by a shrinker, and not matched by the registry. Each has `root`, `classes`, `packages`, `locations`; largest first |
| `version_files` | list | Library version files not matched by the registry (platform libraries left out): `file`, `location`, `version` |
| `native_libraries` | list | Native libraries not matched by the registry: `name`, `location`, `detail` |

A root has two segments (`io.sentry`), plus one more while it is a namespace shared by many
libraries (`com.google.android.gms.common`, `io.github.alice`). The lists are in
`src/sdklens/core/data/namespaces.toml`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scan ran (whether or not SDKs were found) |
| 2 | Usage error: bad arguments, a file that does not exist, an input kind sdklens does not read yet, or a registry with errors |
| 3 | The app could not be read (not a zip, no manifest, corrupt manifest) |

A part of the app that cannot be read (for example one malformed DEX file) does not stop the
scan: it is listed in `unreadable` and the exit code stays 0.
