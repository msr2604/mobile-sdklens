# 📄 An SDK file

What goes in `sdks/<id>.toml`, what the validator checks, and how fact confidence works. Back to the [registry overview](README.md).

## An SDK file

```toml
id = "example_ads"                  # lower case, digits and _; same as the file name
name = "Example Ads SDK"
category = "ads"                    # ads, analytics, attribution, push, crash, auth,
                                    # payments, social, platform or other
platforms = ["android", "ios"]
owner_unknown = true                # only when there is no owner or publisher fact yet

[hosting]                           # optional: where the SDK can send data
modes = ["vendor_cloud", "self_hostable"]   # vendor_cloud, self_hostable, on_device
statement = "Runs as SaaS, or on a server the app maker runs."
source_url = "https://example.com/docs/self-host"
retrieved = 2026-12-01

[signals]                           # at least one list must have something in it
android_packages = ["com.example.ads"]           # Java/Kotlin package prefixes
android_manifest = ["com.example.ads.AdActivity"] # manifest component names or <meta-data> names
android_native_libs = ["libexampleads.so"]
android_version_files = ["META-INF/com.example_ads.version"]  # or "example-ads.properties"
ios_frameworks = ["ExampleAds"]                  # framework names, without .framework
ios_bundles = ["ExampleAdsResources.bundle"]
ios_objc_prefixes = ["EXAAd"]                    # Objective-C class name prefixes
ios_bundle_ids = ["com.example.ads."]            # the vendor frameworks' CFBundleIdentifier
lockfile_names = ["maven:com.example:ads", "pod:ExampleAds", "spm:example-ads",
                  "pub:example_ads", "npm:example-ads"]   # ecosystem, a colon, the name
# Info.plist clues (iOS): show the app is set up for the SDK, not that its code is there
skadnetwork_ids = ["abcd123456.skadnetwork"]     # the network's own SKAdNetwork ID(s)
ios_plist_keys = ["ExampleAdsAppID"]             # setup keys the vendor's guide adds
ios_url_schemes = ["exads{digits}"]              # CFBundleURLSchemes patterns
ios_query_schemes = ["exadsapi"]                 # LSApplicationQueriesSchemes patterns
ios_tracking_domains = ["example-ads.com"]       # from the vendor's own privacy manifest

[[settings]]                        # optional; documented settings of the SDK
name = "Automatic event logging"
platform = "android"
where = "manifest meta-data in <application>"   # or "code: ..." for settings made in code
key = "com.example.ads.AutoLog"
safe_value = "false"                # the more protective value, per the vendor's docs
purpose = "privacy"                 # optional: "child_directed" (the vendor documents it for
                                    # children or COPPA) or "privacy"; guessed from name, key
                                    # and doc_url when left out
default_value = "true"              # optional: the SDK's default when the key is absent
doc_url = "https://example.com/docs/settings"   # the vendor page that defines it

[[facts]]                           # one fact per checkable statement
field = "owner"                     # see "Fact fields" below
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
# entity_id = "5493001NTNQJDH60PM02" # the company, stable across files (see below)
# as_of = 2025-12-31                # the date the source describes (see below)
# control_type = "equity"           # parent and ultimate_parent only: equity,
#                                   # contractual_vie (control by contracts, not shares) or unknown
# lei_status = "lapsed"             # lei facts, or facts read from an LEI record: issued, lapsed,
#                                   # retired, annulled, merged, duplicate, pending_transfer or
#                                   # pending_archival (as GLEIF says)
# valid_from = 2019-01-01           # when the stated relation began, if a source dates it
# valid_to = 2024-07-15             # when it ended; a fact with valid_to is history, not current
# valid_to_approx = true            # valid_to is only the last day a source showed the relation
# conflicts_with = ["hq_news"]      # ids of facts in this file that disagree with this one
# note = "Not checked in the company registry."   # a caveat, in plain words
# reviewed_by = ["A. Person", "B. Person"]        # who checked it against the source
# reviewed = 2026-12-05                           # when they did; goes with reviewed_by
```

### Fact fields

| field | means | counts as ownership |
|---|---|---|
| `owner` | the company that provides or operates the SDK (developer terms, the vendor's own privacy policy, a filing); see the rule below for regional companies | yes |
| `parent`, `ultimate_parent` | a company above the owner; say how in `control_type` | yes |
| `ownership_percent` | a share as the source states it, with `holder`, `holder_type`, `held`, `held_id` and the numbers (below) | yes |
| `country_incorporation`, `country_hq` | a country code from `countries.toml`; the entity goes in `scope` | – |
| `lei` | an LEI, or `not found` after a GLEIF search | – |
| `data_controller` | a company a privacy notice names as controller or processor for a region or service | no |
| `publisher` | a company named only in a copyright line, licence or footer, or only as the provider of the SDK service in one region in an SDK privacy policy (see below) | no |

`data_controller` and `publisher` facts are shown apart and never count as ownership: a data
controller in a privacy notice or a name in a copyright footer is not proof of who owns the
SDK. An SDK needs at least one `owner` or `publisher` fact, or `owner_unknown = true`.

### Owners, publishers and regional companies

One rule decides the field for every company a vendor names, so two vendors with the same kind
of evidence get the same treatment:

1. **Contracting entities are owners.** A company the app maker contracts with for the SDK
   (developer terms, licence, platform offer) is an `owner`. When the terms name a different
   company per region, record each as an `owner` with the region in `scope`.
2. **The SDK's provider is an owner.** A company an SDK privacy policy or a filing names as the
   provider or operator of the SDK, with no region (or as the group that runs the SDK), is an
   `owner`.
3. **A regional provider named in an SDK privacy policy is a publisher.** When an SDK privacy
   policy (a notice to end users, not a contract) names a company only as the provider of the
   SDK service in one region or market, and another company provides the SDK elsewhere, that
   company is a `publisher` with the region in `scope` (for example the mainland-China operator
   of 穿山甲 CSJ in `pangle`).
4. **A company named only for processing personal data is a data controller.** When a privacy
   notice or entity list names a company only as controller, processor or the party "responsible
   for processing" the personal data of people in a region (个人信息处理者 and the like), it is a
   `data_controller` with the region in `scope` (for example the PRC companies in `mintegral`).
   Name one company per fact, each with its own `entity_id`, so each keeps its own country.

A report's status rests only on `owner`, `parent` and `ultimate_parent` facts; the group above
a company comes from filings or registries (`parent`, `ultimate_parent`), never from a regional
company named in a privacy policy. A shareholder that holds a stake without control (the filing
does not call it a controlling shareholder or parent) is an `ownership_percent` fact, not a
`parent`; a former controlling shareholder stays as a `parent` with `valid_to`.

### Stakes

An `ownership_percent` fact keeps `value` as the source words it and adds:

| key | means |
|---|---|
| `holder` | who holds the stake, as the source names them |
| `holder_type` | `company` (a company, fund or partnership) or `person` |
| `held` | the company the stake is in |
| `held_id` | that company's `entity_id` in this file, when it has one; reports use it to tie the stake to the owner chain |
| `equity_percent` | share of the shares or registered capital owned |
| `votes_percent` | share of the votes |

Give `equity_percent`, `votes_percent` or both, as numbers that appear in `value`. One fact per
holder. `entity_id` is the holder's. To show a stake held through another company, record that
company's own stake in the holder (`held_id` = the holder's `entity_id`) with its country
facts. Where a person lives is never recorded. A company in the owner chain of several files
has the same stakes in each; the validator checks this.

### `as_of` and dates

`retrieved` is when we read the source; `as_of` is the date the source content describes: a
filing's period end, a news report's date, the last update of a registry record. `as_of` may
not be after `retrieved`. Give `as_of`:

- for every `lei_registry` fact read from a GLEIF record: the record's
  `registration.lastUpdateDate`; for a parent relationship, the relationship record's
  `lastUpdateDate`; for a reporting exception, the child record's. (A GLEIF search has none.)
  Set `lei_status` too when the record is not ISSUED. The staleness warning below runs only on
  facts that have both;
- for every high-confidence `official_filing` fact: the period end of an annual or interim
  report, or the date of an announcement or 8-K;
- for news, and for any other source that dates what it says.

`valid_to` turns a fact into history. When the source only shows the relation was still true on
some day (an archive copy, the date of a news report, the day a record lapsed), set
`valid_to_approx = true` and say so in the note: reports then print "last seen {date}", not an
end date.

### `entity_id`

The company a fact is about, so reports can group facts by company across SDK files:

- for `owner`, `publisher`, `data_controller`, `parent` and `ultimate_parent` facts, the company
  named in `value`;
- for country and `lei` facts, the company in `scope` (for an `lei` fact, the LEI itself);
- for `ownership_percent` facts, the holder (a company; none for a person).

Use the company's LEI when it has one (from GLEIF), else a stable lower-case slug
(`startdt-hangzhou`). Use one spelling of each company's `value` across files (for example
`Alibaba Group Holding Limited`, `ByteDance Ltd.`), the legal name the best source gives. When a
source names only a brand, keep the legal name in `value` and say what the source said in
`note`.

### Hosting

`hosting.modes` lists where an SDK can send data: `vendor_cloud` (the vendor runs the server),
`self_hostable` (the app maker can run it; documented by the vendor or project) and `on_device`
(the SDK sends nothing itself). For a self-hostable SDK such as ACRA, Matomo, Countly, Sentry,
Glean or PostHog, **the owner's country says little about where an app's data goes**: that
depends on whose server the app is set up to use, which a static scan cannot see.

### Signals

`lockfile_names` are matched exactly (ecosystem and name; the version is ignored) against the
dependencies `sdklens scan --source` reads. A Maven entry is `maven:<group>:<artifact>`, or may
end in `:*` to name every artifact of a dotted group (`maven:com.revenuecat.purchases:*`); use
that only for a group that holds nothing but the SDK. CocoaPods subspecs match their pod
(`Firebase/Analytics` is `Firebase`). `spm:` names are Swift package identities (the repository
name, no `owner/`); pod and spm names are compared without regard to case, and also match
Carthage `github "owner/<name>"` entries.

Version files need not be listed when the SDK has `maven:` lockfile names: sdklens derives
`META-INF/<group>_<artifact>.version` from each, and also `<artifact>.properties` (a file at the
APK root with a `version=` line) for `com.google.*` groups, which ship their libraries that way.
List a version file only when its name does not follow from a Maven name. The `maven:` names also
match Google Play SDK Index files (`META-INF/<group path>/<artifact>/verification.properties`),
which name the artifact the vendor registered with the SDK Index; that can differ from the
Maven artifact (Pangle registers `com.pangle.global:pag-sdk` and publishes `pag-sdk-ad`), so
list the registered name too.

When one SDK's package sits inside another's (`com.google.android.gms.ads.identifier` inside
`com.google.android.gms.ads`), give it its own entry: sdklens gives each package to the most
specific prefix, so the inner library is not counted as the outer SDK. Do not list a package
that another vendor library ships too (Firebase Analytics lists no `com.google.android.gms.measurement`
prefix, because the Google Mobile Ads SDK depends on parts of it).

`ios_bundle_ids` are the CFBundleIdentifier values (or prefixes ending in `.`) of the vendor's
own built frameworks, from their Info.plist or Xcode project. When an SDK lists them, a
framework-name match whose bundle id is not one of them is weak evidence (a first-party module
can have the same name). Frameworks that CocoaPods builds get `org.cocoapods.<Name>` and are not
vendor-specific, so they cannot confirm a match either way.

### Info.plist clues

`skadnetwork_ids`, `ios_plist_keys`, `ios_url_schemes` and `ios_query_schemes` are read from the
app's own Info.plist, and `ios_tracking_domains` from its privacy manifests; App Store
encryption leaves both readable. They show that the app is
**set up for** an SDK, not that the SDK's code is in it: the app maker writes them, and they can
outlive the dependency. sdklens never counts them as an independent source, so they never raise
a finding that code supports; an SDK known only from them is low confidence ("possible, set up
only"); and an SKAdNetwork ID never makes a finding at all (it is listed under "ad networks the
app is set up for"). See `src/sdklens/core/confidence.py`.

What to list, from **primary sources only** (the vendor's own developer docs, its own published
`skadnetworkids.json`, or its official repository; not third-party aggregated SKAdNetwork lists),
with the source URL and the day it was read in a comment above the fields:

- `skadnetwork_ids`: only the network's **own** ID(s), in lower case. Many vendors ask apps to
  list dozens of partner IDs too; list only the one the vendor labels as its own. One ID belongs
  to one SDK: when two registry SDKs really share one (an acquired network still using the
  same ID), allow it in `registry.toml` `[[shared_signal_ok]]` with the reason.
- `ios_plist_keys`: top-level keys the vendor's setup guide tells the app to add to set the SDK
  up (app ids, client keys: `GADApplicationIdentifier`, `FacebookAppID`), as written (keys are
  case-sensitive). Not opt-out switches; those belong in `[[settings]]`. sdklens never keeps the
  key's value.
- `ios_url_schemes` and `ios_query_schemes`: patterns in lower case (schemes are compared
  without regard to case). A pattern is literal text (`a-z`, `0-9`, `.`, `+`, `-`, starting
  with a letter), optionally ending in **one** placeholder: `{digits}`, `{hex}`, `{alnum}` or
  `{any}` (letters, digits, `.`, `+`, `-`), each one or more characters, with at least two
  literal characters before it (`fb{digits}` for `fb<app id>`). Patterns are anchored at both
  ends. Regular expressions are not accepted, so no pattern can backtrack badly. Leave out
  queries any app may make for its own reasons (`twitter`, `snapchat`, `weixin`) and schemes
  two vendors use (TikTok's `snssdk*` are Douyin's too).

- `ios_tracking_domains`: domains from the `NSPrivacyTrackingDomains` list in the vendor's **own**
  `PrivacyInfo.xcprivacy` (in its official repository or release), lower case, without scheme or
  path. A listed domain also covers every name under it (`vendor.com` covers
  `att.vendor.com`), so list the vendor's own registrable domain only when the whole domain is
  the vendor's (`branch.io`); for a domain the company uses for many products, list the exact
  host (`ep1.facebook.com`). sdklens reads these from every privacy manifest in the app,
  including the app's own, so they are clues like the Info.plist entries above.

Resource bundles an SDK ships (`GoogleMobileAdsResources.bundle`) are not clues: they are the
SDK's own files and stay `ios_bundles` (strong evidence).

## Rules the validator checks

Errors:

- Every SDK has at least one `owner` or `publisher` fact, or `owner_unknown = true`, never both.
- Every fact has all seven required fields, an https link, and a date that is not in the
  future. Unknown keys are errors, to catch typos.
- `country_incorporation` and `country_hq` values are country codes from `countries.toml`; one
  fact per country, with the entity or state in `scope`.
- `control_type` only on parent and ultimate_parent facts; `lei_status` only on lei facts or
  facts read from an LEI record; `valid_to` not before `valid_from`; `valid_to_approx` needs
  `valid_to`; `as_of` not after `retrieved`; `reviewed` and `reviewed_by` go together.
- `entity_id` is an LEI or a lower-case slug; on an lei fact it is the LEI itself.
- Fact ids are unique in a file, and every id in `conflicts_with` is another fact's id there.
- SDK ids are unique and match the file name.
- **No signal value is claimed by two SDKs** (per signal field, compared case-folded and with pod
  subspecs folded into their pod), unless `registry.toml` lists it in `[[shared_signal_ok]]`
  with the SDKs and a reason.
- `lockfile_names` must be a form some index can match: `maven:` needs a group and an artifact
  (or `:*`); pub and npm names are lower case; pod and spm names have no spaces or `owner/`.
- `ios_bundle_ids` are reverse-DNS ids or prefixes.
- `skadnetwork_ids` are lower-case SKAdNetwork ids (`abcd123456.skadnetwork`); `ios_plist_keys`
  are plain key names; `ios_url_schemes` and `ios_query_schemes` follow the pattern form in
  "Info.plist clues" (anything else, such as a regular expression, is an error);
  `ios_tracking_domains` are lower-case domain names with no scheme, path or wildcard. A scheme
  pattern that matches another SDK's pattern (`fb{digits}` and `fb123`) counts as a value two
  SDKs claim.
- `hosting` has non-empty, known `modes`, a statement, an https source and a date.
- `registry.toml`, when present, has a `YYYY.MM.N` version and a `built` date not in the future.

- `us_lists.toml`, when present: see "us_lists.toml" below for its checks.

Warnings:

- A fact, list, list entry, list link or hosting entry read more than 12 months ago: re-check it and update `retrieved`.
- An Objective-C prefix shorter than 4 characters, unless `registry.toml` lists it in
  `[[short_objc_prefix_ok]]` with a reason that cites real vendor class names and says no
  collision was found. Prefer a longer class stem (`LPMBannerAdView`, not `LPM`).
- An iOS framework name that is a single common word (`Segment`, `Heap`, `Clarity`), unless the
  SDK lists `ios_bundle_ids`.
- A high-confidence fact read from a lapsed or retired LEI record whose `as_of` is more than 12
  months old.
- An allow-list entry in `registry.toml` that no longer applies.

## Confidence

Fact confidence follows [the design notes](../docs/design.md#confidence):

- **high**: a regulator filing (SEC, HKEX, CNINFO and the like), or a registry such as GLEIF
  whose record is current (issued, or updated within the last 12 months).
- **medium**: the company's own site, including an audited annual report published only on the
  issuer's site (an unlisted company's report is `vendor_site`, not `official_filing`); a
  lapsed GLEIF record that was last updated, or was due for renewal, more than 12 months
  ago; a negative GLEIF search (`lei =
  "not found"`), because a search depends on spelling and script.
- **low**: news or other secondary sources.
