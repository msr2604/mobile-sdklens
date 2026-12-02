# The sdklens registry

This folder is data, not code. It tells sdklens how to spot each SDK in an app, which settings
matter, and who owns it. Every ownership fact has a source link and the date it was read.

Check it with:

```
sdklens registry validate          # or: python -m sdklens.registry validate
```

It exits with 1 if there are errors. Facts older than 12 months show as warnings: re-check them,
then update the `retrieved` date.

## Files

- `sdks/<id>.toml`: one file per SDK. The file name must equal the `id`.
- `countries.toml`: countries, and the legal lists that name some of them.

## An SDK file

```toml
id = "example_ads"                  # lower case, digits and _; same as the file name
name = "Example Ads SDK"
category = "ads"                    # ads, analytics, attribution, push, crash, auth,
                                    # payments, social, platform or other
platforms = ["android", "ios"]
owner_unknown = true                # only when there is no owner fact yet

[signals]                           # at least one list must have something in it
android_packages = ["com.example.ads"]           # Java/Kotlin package prefixes
android_manifest = ["com.example.ads.AdActivity"] # manifest component names or <meta-data> names
android_native_libs = ["libexampleads.so"]
android_version_files = ["META-INF/com.example_ads.version"]  # or "example-ads.properties"
ios_frameworks = ["ExampleAds"]                  # framework names, without .framework
ios_bundles = ["ExampleAdsResources.bundle"]
ios_objc_prefixes = ["EXA"]                      # Objective-C class name prefixes
lockfile_names = ["maven:com.example:ads", "pod:ExampleAds", "spm:example-ads",
                  "pub:example_ads", "npm:example-ads"]   # ecosystem, a colon, the name

[[settings]]                        # optional; known settings such as child-safe flags
name = "Automatic event logging"
platform = "android"
where = "manifest meta-data in <application>"   # or "code: ..." for settings made in code
key = "com.example.ads.AutoLog"
safe_value = "false"                # the value that is safer for children's data
doc_url = "https://example.com/docs/settings"   # the vendor page that defines it

[[facts]]                           # ownership facts, one per statement
field = "owner"                     # owner, parent, ultimate_parent, country_incorporation,
                                    # country_hq, ownership_percent or lei
value = "Example Ads Inc."
statement = "Example Ads SDK is published by Example Ads Inc., per its developer terms."
source_url = "https://example.com/terms"        # must be https
source_type = "vendor_site"         # official_filing, lei_registry, vendor_site, government,
                                    # news or other
retrieved = 2026-12-01              # the day the source was read; not in the future
confidence = "medium"               # high, medium or low
```

Version files need not be listed when the SDK has `maven:` lockfile names: sdklens derives
`META-INF/<group>_<artifact>.version` from each, and also `<artifact>.properties` (a file at the
APK root with a `version=` line) for `com.google.*` groups, which ship their libraries that way.
List a version file only when its name does not follow from a Maven name.

When one SDK's package sits inside another's (`com.google.android.gms.ads.identifier` inside
`com.google.android.gms.ads`), give it its own entry: sdklens gives each package to the most
specific prefix, so the inner library is not counted as the outer SDK.

Rules the validator checks:

- Every SDK has at least one `owner` fact, or `owner_unknown = true`, never both.
- Every fact has all seven fields, an https link, and a date that is not in the future.
- `country_incorporation` and `country_hq` values are country codes from `countries.toml`.
- Ids are unique and match the file name. Unknown keys are errors, to catch typos.

Fact confidence follows REQUIREMENTS.md section 7: high for an official filing or registry such
as GLEIF checked within 12 months, medium for the company's own site, low for news or other
secondary sources.

Write facts as plain statements anyone can check against the source ("registered in X per
[filing]"), never as labels. A registered address is not proof of control: where they differ,
record both. Do not copy data from share-alike or non-commercial datasets.

## countries.toml

`[[country]]` entries give a two-letter ISO 3166-1 code and a name. Add a country here before a
fact uses it.

`[[list]]` entries are legal lists of countries. Each has an `id`, `name`, `countries` (codes),
a `note`, a `citation` (the legal reference), and the same `source_url`, `source_type`,
`retrieved` and `confidence` fields as a fact. The DOJ list (28 CFR 202.601) and the PADFA list
are kept apart because they differ.
