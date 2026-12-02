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

# Optional keys, only when they apply:
# id = "hq_vendor"                  # names the fact, so another fact can point at it
# scope = "EEA customers"           # which entity or region the fact is about
# control_type = "equity"           # parent and ultimate_parent only: equity,
#                                   # contractual_vie (control by contracts, not shares) or unknown
# lei_status = "lapsed"             # lei only: issued, lapsed, retired, annulled, merged,
#                                   # duplicate, pending_transfer or pending_archival (as GLEIF says)
# valid_from = 2019-01-01           # when the stated relation began, if a source dates it
# valid_to = 2024-07-15             # when it ended; a fact with valid_to is history, not current
# conflicts_with = ["hq_news"]      # ids of facts in this file that disagree with this one
# note = "Not checked in the company registry."   # a caveat, in plain words
```

`lockfile_names` are matched exactly (ecosystem and name; the version is ignored) against the
dependencies `sdklens scan --source` reads. A Maven entry may end in `:*` to name every artifact
of a group (`maven:com.revenuecat.purchases:*`); use it only for a group that holds nothing
but the SDK. CocoaPods subspecs match their pod (`Firebase/Analytics` is `Firebase`); `spm:`
names are Swift package identities (the repository name, lower case) and also match Carthage
`github "owner/<name>"` entries.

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
  Put the entity or the state (`Google LLC (Delaware)`) in `scope`, and give one fact per country.
- Optional keys: `control_type` only on parent and ultimate_parent facts, `lei_status` only on lei
  facts, `valid_to` not before `valid_from`. Fact ids are unique in a file, and every id in
  `conflicts_with` must be another fact's id in the same file.
- Ids are unique and match the file name. Unknown keys are errors, to catch typos.

Fact confidence follows REQUIREMENTS.md section 7: high for an official filing or registry such
as GLEIF checked within 12 months, medium for the company's own site, low for news or other
secondary sources.

## How we state ownership

- **Facts, not labels.** Each fact is one sentence anyone can check against its source
  ("registered in X per [filing]"). We do not call a company "foreign-controlled", "risky" or
  similar. A registered address is not proof of control.
- **Percentages as the source gives them.** Say what the number is: share of equity, or of
  voting power. If no source states a percentage, there is no `ownership_percent` fact.
- **Say how control works.** Control by shares is `equity`; control by contracts (a variable
  interest entity, or VIE) is `contractual_vie`. They are not the same.
- **Say who and where.** When the publishing company depends on the customer's region, record
  each company with a `scope`.
- **Sources disagree: show both.** Keep each side as its own fact with its own source, and link
  them with `conflicts_with`. Reports then say "sources disagree" instead of picking one.
- **Dated.** Every fact has the day it was read. Former owners stay, with `valid_to`, so the
  history is visible and never shown as current.
- **Corrections.** If a fact is wrong or out of date, open an issue on this repository or email
  the maintainers. We reply with the sources we checked and change the fact if they support it.

Do not copy data from share-alike or non-commercial datasets.

## countries.toml

`[[country]]` entries give a two-letter ISO 3166-1 code and a name. Add a country here before a
fact uses it.

`[[list]]` entries are legal lists of countries. Each has an `id`, `name`, `countries` (codes),
a `note`, a `citation` (the legal reference), and the same `source_url`, `source_type`,
`retrieved` and `confidence` fields as a fact. The DOJ list (28 CFR 202.601) and the PADFA list
are kept apart because they differ.
