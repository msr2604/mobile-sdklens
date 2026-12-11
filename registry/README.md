# 📚 The sdklens registry

> **In short:** one TOML file per SDK says how to spot it, which settings matter and who owns
> it. Every ownership fact is one checkable sentence with a source link, a source type, the day
> it was read and a confidence level. A validator in CI enforces the rules below.

```mermaid
flowchart LR
    SRC["🔗 Primary source<br/>filing · GLEIF · vendor terms"] --> F["📝 Fact<br/>one sentence + source + date"]
    F --> V{"✅ Validator<br/>(CI)"}
    V -->|ok| R["📚 Registry release"]
    R --> REP["📄 Every report prints<br/>the fact with its source"]
    REP -.wrong or stale?.-> C["✉️ Corrections"]
    C -.-> SRC
```

The registry is data, not code. It tells sdklens how to spot each SDK in an app, which settings
matter, who owns it, and where it can send data. Every ownership fact has a source link and the
date it was read.

**Where the files are.** The data ships inside the Python package, so a source checkout and an
installed wheel read the same files:

```
src/sdklens/registry/data/
  registry.toml       # version, build date, validator allow-lists
  countries.toml      # countries, and the legal lists that name some of them
  us_lists.toml       # US government lists that name companies, and reviewed links to them
  sdks/<id>.toml      # one file per SDK
```

`sdklens scan --registry DIR` and `sdklens registry validate --registry DIR` use another folder
with the same layout instead.

**Licence.** The registry data is licensed under CC-BY-4.0 (see [LICENSE-DATA](../LICENSE-DATA));
contributions to it are made under the same licence. Short quotations from third-party documents
remain their owners' and are included only to identify and verify facts. The code is Apache-2.0.

Check the data with:

```
sdklens registry validate          # or: python -m sdklens.registry validate
```

It exits with 1 if there are errors. Warnings ask for a re-check but do not fail it.

## Registry identity

`registry.toml` holds `version` (`YYYY.MM.N`, for example `2026.12.1`; raise it when the data
changes in a release) and `built` (the day that version was cut). The loader also computes a
**content hash**: SHA-256 over `"<relative path> NUL <sha256 of the file>"` lines for
`registry.toml`, `countries.toml`, `us_lists.toml` and every `sdks/*.toml`, in path order, with CRLF read as LF.
The same files give the same hash on any OS. Scans print all three (`Registry.version`,
`Registry.built`, `Registry.content_hash`), so a report says which registry it used.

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
| `ownership_percent` | a share as the source states it (equity or voting power) | yes |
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
- for country, `lei` and `ownership_percent` facts, the company in `scope` (for an `lei` fact,
  the LEI itself).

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
app's own Info.plist, which App Store encryption leaves readable. They show that the app is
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
  "Info.plist clues" (anything else, such as a regular expression, is an error). A scheme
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

Fact confidence follows docs/design.md section 7:

- **high**: a regulator filing (SEC, HKEX, CNINFO and the like), or a registry such as GLEIF
  whose record is current (issued, or updated within the last 12 months).
- **medium**: the company's own site, including an audited annual report published only on the
  issuer's site (an unlisted company's report is `vendor_site`, not `official_filing`); a
  lapsed GLEIF record that was last updated, or was due for renewal, more than 12 months
  ago; a negative GLEIF search (`lei =
  "not found"`), because a search depends on spelling and script.
- **low**: news or other secondary sources.

## How we state ownership

- **Facts, not labels.** Each fact is one sentence anyone can check against its source
  ("registered in X per [filing]"). We do not call a company "foreign-controlled", "risky" or
  similar, and we do not repeat a source's implications about a company's motives. A registered
  address is not proof of control.
- **Percentages as the source gives them.** Say what the number is: share of equity, or of
  voting power. If no source states a percentage, there is no `ownership_percent` fact.
- **Say how control works.** Control by shares is `equity`; control by contracts (a variable
  interest entity, or VIE) is `contractual_vie`. Scope a VIE fact to the entity the contracts
  cover; a VIE elsewhere in a group says nothing about an SDK operator held by shares.
- **Say who and where.** When the operating company depends on the customer's region, record
  each company with a `scope`, in the field the rule in "Owners, publishers and regional
  companies" gives it.
- **Sources disagree: show both.** Keep each side as its own fact with its own source, and link
  them with `conflicts_with`. Reports then say "sources disagree" instead of picking one. Do not
  link facts that agree on two different things: a company that states a head office in one
  place and a principal place of business in another has two offices, not a dispute. Say so in
  the notes.
- **Both sides of a dispute.** When news reports something the vendor denies, record the
  vendor's own statement as its own fact, scope each fact to the entity it is about, and give
  each its `as_of` date. News and low-confidence facts are "reported, not confirmed".
- **Court and agency complaints.** A complaint states allegations, not findings. A complaint
  against someone else (for example an app maker that used the SDK) is never an ownership source
  for the SDK's vendor: at most mention it in a `note`, worded "As alleged in the FTC's complaint
  against {defendant}, …". A complaint against the company itself may back an ownership fact
  only when it states the ownership and no filing by the company does; rate it `government` /
  medium.
- **A brand is not a company.** When a source names only a brand ("X is a ByteDance platform")
  and no legal entity, the statement says so, the fact is `medium` at most, and its `scope` is
  the brand. A passing mention (a biography, a press release about a launch) with no chain of
  companies to the SDK's owner is `low`: reported, not confirmed.
- **Two addresses: offices or a dispute?** An address the company itself gives in a current
  filing or a current LEI record is an office. Record each as its own `country_hq` fact and say
  "two offices, not a dispute" in the note. Use `conflicts_with` only when two sources make
  claims about the same thing at the same date that cannot both be true.
- **Dated.** Every fact has the day it was read. Former owners stay, with `valid_to`, so the
  history is visible and never shown as current.
- **Corrections.** If a fact is wrong or out of date, see [CORRECTIONS.md](../CORRECTIONS.md).
  We reply with the sources we checked and change the fact if they support it.

Do not copy data from share-alike or non-commercial datasets.

## Review

**How the facts were gathered.** The maintainer collected the facts with the help of AI
research tools. Each fact was read from the source it cites on the `retrieved` date and written
as one checkable statement. The validator checks form (a source link, a date, the kind of
source a confidence level needs, LEI check digits, the same countries for one company in
every file); it cannot check that a source supports a statement.

**Review status today: no fact has been checked by a second person.** Each fact may record
who checked it against its source (`reviewed_by`) and when (`reviewed`); at present the field
is empty on every fact. Treat a fact as a sourced lead: open its link before you rely on it,
and tell us if it is wrong ([CORRECTIONS.md](../CORRECTIONS.md)).

**Goal: a two-person rule.** A fact that names a country on a list in `countries.toml`, every
high-confidence fact and every US-list link should be checked by two people, neither of them
its author. Write names in `reviewed_by` only after the check; never fill it in advance.
Reviews older than 12 months count as missing.

## countries.toml

`[[country]]` entries give a two-letter ISO 3166-1 code and a name. Add a country here before a
fact uses it. Being listed here says nothing about any legal list.

`[[list]]` entries are legal lists of countries. Each has an `id`, `name`, `countries` (codes),
a `note`, a `citation` (the legal reference), and the same `source_url`, `source_type`,
`retrieved` and `confidence` fields as a fact. The DOJ list (28 CFR 202.601) and the PADFA list
are kept apart because they differ.

## us_lists.toml

US government lists that name companies: the Commerce Entity List (15 CFR Part 744,
Supplement No. 4), the FCC Covered List (47 CFR 1.50002), the OFAC SDN List and OFAC's non-SDN
lists (31 CFR Chapter V). They are kept apart from the country lists in `countries.toml`, and
reports show them in their own section; they never change an SDK's owner-country status.

The file holds three kinds of table:

- `[[list]]`: one per list. `id`, `name`, `short_name` (used in report sentences),
  `authority` (`bis`, `fcc` or `ofac`), `legal_basis`, `about` (what the list is, in plain
  words), `source_url`, `source_type`, `retrieved`, and optional `as_of` (the list version read)
  and `note`.
- `[[entry]]`: one listed party, **only when a link points at it**; never copy a whole list.
  `id`, `lists` (one or more list ids from the same publisher), `listed_name` (exactly as
  published), `source_url` (where the entry's text was read: eCFR, the OFAC record, the FCC
  notice) and `retrieved`. Optional: `aliases`, `addresses`, `identifiers` (registration
  numbers, tax IDs, LEIs the entry gives), `listed_under` (the country heading), `as_of`,
  `listed_on` (a listing date the source gives) and `note`. An Entity List entry needs at least
  one `[[entry.citation]]` with `kind = "federal_register"`, `cite` (`84 FR 22961`, the rule's
  first page; the eCFR table cites the page of the entry, which may be later: say so in `note`), `date`, `document` (the FR document number, `2019-10616`) and a
  federalregister.gov or govinfo.gov `url`. An FCC entry needs a `fcc_public_notice` citation
  (`DA 26-870`). An OFAC entry needs `record_id` (OFAC's record number) and `programs` (its
  programme tags, `RUSSIA-EO14024`).
- `[[link]]`: the hand-written statement that registry companies are the listed party.
  `entry`, `entity_ids` (every registry `entity_id` used for that company), `basis`,
  `statement`, `source_urls` and `retrieved`.

### How to add a list link

1. Find the company in the registry and its `entity_id` (add one to its facts if they have
   none). Only owners, parents, ultimate parents, data controllers and publishers are checked.
2. Find the listed party in the list's own primary source: the current eCFR Supplement No. 4
   and the Federal Register rule that added it; the FCC's Covered List or its latest public
   notice; OFAC's [Sanctions List Search](https://sanctionssearch.ofac.treas.gov/) record or its
   published files.
3. Show they are the same company, with sources for both sides, and pick the `basis`:
   - `identifier`: the entry gives a registration number, tax ID or LEI that the company's own
     record (GLEIF or a filing) also gives. The strongest basis;
   - `name_and_address`: the listed name and a listed street address match the company's
     published name and registered address;
   - `name_and_city`: the listed name is the company's full legal name and the list gives only a
     city, which matches the company's published address.
4. **Never link on a similar name.** If the address or identifier differs, or the entry could
   be a parent, subsidiary or namesake, do not link; say so in a `note` on the SDK fact if it
   helps readers. A wrong link claims that a company is on a government list: that is worse
   than a missing one.
5. Write the `statement` as checkable facts: what the entry says, what the company's source
   says, and why they match. Then run `sdklens registry validate`.

The validator errors on: a missing required field or unknown key; an entry no link points at;
a link with no `statement` or `source_urls`, or to an `entity_id` no SDK fact uses; a list id
that is not defined; an entry on lists of different publishers; a malformed Federal Register
cite or document number, FCC notice number or OFAC record number or programme tag; a missing
citation, record number or programme tag; a link whose `basis` compares something the entry
does not give (`identifier` needs the entry's `identifiers`, `name_and_address` and
`name_and_city` its `addresses`); dates after `retrieved`. It warns when a list, entry
or link was read more than 12 months ago.
