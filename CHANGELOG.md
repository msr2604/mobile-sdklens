# Changelog

All notable changes to sdklens are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Three things are versioned separately:

- the **tool** (this changelog, semver);
- the **JSON output** (`schema_version`; see [docs/output-schema.md](docs/output-schema.md));
- the **registry data** (each fact carries the date it was read).

## [Unreleased]

### Changed

- Docs: the accuracy pages now say that 200 of the 254 SDKs have no test app (not 23), that the
  result after R8 came after a Facebook fix found by the same test, and that most of the gap to
  Exodus-style matching comes from four outdated signatures. All tables were measured again with
  0.1.1; no count changed.
- Docs: `docs/why.md` describes the DOJ example, PADFA and COPPA more exactly.
- Docs: the 0.1.0 and 0.1.1 notes gave 1,982 registry facts; the right count is 1,970. The data did
  not change.

## [0.1.1] - 2026-12-22

Registry 2026.12.22 (254 SDKs, 1,970 facts).

### Changed

- BIGO Ads is now `review`, not `listed`: JOYY's LEI record puts its headquarters in China and
  its 2025 Form 20-F puts it in Singapore, so the two facts are marked as disagreeing.
- MMKV is now `review`, not `listed`: its only link to Tencent is a copyright line that names the
  brand ("a Tencent company"), so that fact is now low confidence.
- The release workflow publishes only a commit on `main` that passes lint, types, tests and the
  registry check.

## [0.1.0] - 2026-12-20

First public release. Registry 2026.12.20 (254 SDKs, 1,970 facts).

### Added

- Output: `--format cyclonedx`, a CycloneDX 1.6 SBOM with the app's SHA-256 and each SDK's
  owner and country.
- `sdklens diff OLD.json NEW.json`: SDKs added and removed, and changes in version, owner,
  country and origin status (exit 1 when something changed).
- `sdklens registry show <sdk>` and `sdklens registry list`.
- Batch: `summary.md`, one page per batch; findings.csv adds detection, owners, top parents,
  origin status, US lists and kids settings; apps.csv adds app and registry version.
- Markdown reports name each scanned file with its SHA-256.
- Batch: a folder holding several different apps is split into one app per base APK (by file
  name); a folder that cannot be read is skipped with a warning; an Android app one folder deeper
  (`com.example.app/com.example.app/*.apk`) is no longer read as an iOS app.
- Short report: a packed app says so on its first line; a US-list link is shown for possible
  SDKs too, marked "possible only". The terminal kids line says how many settings could not be read.
- Registry: a link basis for name-only lists, `same_name_as_linked_entry`, checked by the
  validator. Hikvision and CETC are linked to the Section 1260H list this way.
- Registry rules: a copyright line is a medium owner fact for every SDK; a listed company that
  files its own annual report and names no parent is its own top company. Top parents recorded
  for Akamai, FaceTec, Braze, Datadog, Salesforce, Mitek and ID R&D; Onfido Ltd is the owner of
  the Onfido SDK.
- Registry: top parents (or a parent's country) for 28 more SDKs, from SEC filings, GLEIF
  reporting exceptions, company disclosures and Companies House, so fewer show "parent not
  recorded".

- Android: packed apps are recognised without a list of packers: nearly every class the manifest
  declares is missing from the code. The scan then says it could not read the app's real code.
- Android: `.so` files are judged by content. DEX code under such a name is read, an archive is
  listed as not read, and a file that is not a library is no evidence.
- Short report: the largest code packages the registry does not know, how much code is renamed,
  and SDKs that may be the app maker's own code.
- Origin report: the Defense Department's Section 1260H list (`--us-lists 1260h`), with what each
  listed company says about its listing.
- Validator: two SDKs with the same owner company must record the same parents.
- Registry: Hikvision Device Network SDK, EZVIZ Open SDK, Mitek MiSnap, ID R&D, Socure, FaceTec,
  Onfido, Incognia, Akamai Bot Manager, iovation and Atomic Transact. Hikvision and its ultimate
  parent CETC are linked to their Entity List and OFAC entries. Dynatrace's newer package name.
- Docs: the first hand-check of store apps is no longer given as an accuracy figure; it was too
  quick and asked the wrong question ([why](docs/accuracy-details.md#real-store-apps-the-first-hand-check)).
- Registry: ownership stakes are structured. Each `ownership_percent` fact names the `holder`
  (company or person), the `held` company and its `held_id`, and gives `equity_percent` and/or
  `votes_percent`. The validator checks the numbers against the source wording, that `held_id`
  is in the file, and that a company in several owner chains has the same stakes in each.
- Origin report: a stake in the owner chain is followed up through companies that own a
  majority of its holder, with each holder's recorded countries. When the share reaches a
  chosen list's ownership test and a holder is recorded in a country on that list, the SDK is
  "review" with the new reason `stake` (never "listed"). Mintegral: Seamless Technology (BVI)
  holds 20.17% of Mobvista Inc. and is wholly owned by Guangzhou Mobvista (CN), so the stake
  meets PADFA's 20 percent test through a PADFA-country company.
- Reports and JSON carry the registry's licence and credit (`tool.data_license`,
  `tool.data_credit`; the last line of Markdown reports).
- Project: a CI check that every pull request commit is signed off (DCO), registry data terms
  for contributors, a naming policy ([TRADEMARKS.md](TRADEMARKS.md)), Zenodo metadata, ORCID in
  `CITATION.cff`, and a release checklist ([RELEASING.md](RELEASING.md)).
- Registry: Firebase Authentication, Cloud Firestore, reCAPTCHA Enterprise, Google Play
  Integrity, MMKV, Plaid Link, Auth0, IAB Open Measurement, LexisNexis ThreatMetrix, Weibo SDK,
  Tuya Smart and TopOn (AnyThink). On Android, Firebase Authentication brings Play Integrity and
  reCAPTCHA Enterprise with it, so apps with it show all three.
- Registry: more iOS framework names for Stripe, LaunchDarkly, Amplitude, Adjust, AMap, Mapbox
  and Zendesk.
- iOS: tracking domains in privacy manifests (`NSPrivacyTrackingDomains`) that the registry
  lists as a vendor's (`ios_tracking_domains`) are a clue, like Info.plist entries: on their own
  the SDK is "set up only" (low), and they never raise a code finding. New evidence kind
  `tracking_domain`.
- iOS: reports on an App Store build say once, at the top, that the code is encrypted and which
  SDKs that hides (`summary.coverage_note`; "🔒 App Store build" in Markdown). The "Not read"
  line for each encrypted binary is shorter.
- Flutter: when the Dart snapshot cannot be read (App Store builds, `--obfuscate`), package
  names come from the license notices Flutter writes (`flutter_assets/NOTICES.Z`).
- iOS: SwiftPM resource bundles named `<package>_<target>.bundle` match the target's framework
  name.
- Markdown reports are short by default and open with "In short": the SDKs by name under a
  plain status line, then what to do next, the SDKs to look at and the questions that fit.
  `--full` gives the full report (every fact's source, the evidence, the rule text).
- Docs: quickstart, how to read a report, glossary, limits, pages for developers, compliance
  and researchers, and a page for `sdklens batch`. The long pages are split into short guides
  plus reference pages. A test checks links, SDK counts and word budgets.
- React Native: Hermes bytecode versions 97 to 100 are read (12-byte function headers, checked
  against the Hermes commits that set each version). Before, apps built with recent React
  Native listed their bundle as unreadable.
- Registry: Google ML Kit, Google Sign-In and Google Ads On-Device Conversion (iOS; installed by
  default with Google Analytics for Firebase).
- Registry: SwiftPM resource bundle names for Firebase Crashlytics, Remote Config, Messaging and
  In-App Messaging, so iOS apps built with SwiftPM match them even when the binary is encrypted.
- Registry: GLEIF's parent reporting exceptions for Sentry, Intercom, Moloco and Iterable as
  parent facts, so reports say why no parent is named.
- `origin`: recorded ownership stakes at or above a chosen list's percentage (20 percent for
  PADFA, 50% for the DOJ rule) are shown as facts to check (`sdks[].stakes`). They are never
  added up and never set a status.
- `origin`: a "Questions to ask" section (`questions`) for what the scan found, each with its
  rule section: who you contract with, data brokerage with a foreign person (28 CFR 202.302),
  vendor agreements, the financial-services exemption, and who holds a recorded stake.
- `kids`: rule text for notices that name third parties (16 CFR 312.4), written assurances
  (312.8(c)) and retention (312.10).
- **Info.plist clues for iOS (JSON schema version 4, registry 2026.12.4).** App Store
  (FairPlay-encrypted) builds hide the code but not the Info.plist, so sdklens now reads its
  setup keys, URL schemes, `LSApplicationQueriesSchemes` and `SKAdNetworkItems`, without
  decrypting anything. They show the app is *set up for* an SDK, not that its code is there:
  an SDK known only from them is low confidence (*possible, set up only*), every report says
  "the app is set up for ...", and they never raise the confidence of an SDK found by its code.
  SKAdNetwork IDs are never findings: they are listed apart as "ad networks the app is set up
  for", because apps list them for their mediation partners too. New JSON: evidence kinds
  `plist_key`, `url_scheme`, `query_scheme`, `skadnetwork_id`; `set_up_only` on findings and
  report SDKs; top-level `ad_networks`; new summary and stats counts. A kids-report SARIF result
  for a set-up-only SDK is a note. Batch `findings.csv` gained `set_up_only`.
- Registry: new optional signal fields `skadnetwork_ids` (17 ad networks: each network's own ID
  from its own docs or published list), `ios_plist_keys` (7 SDKs), `ios_url_schemes` (8 SDKs)
  and `ios_query_schemes` (9 SDKs), from vendor setup guides read 2026-12-02. URL scheme
  patterns are literal text with at most one trailing placeholder (`fb{digits}`); the
  validator rejects anything else (so no regular expression can backtrack badly), checks
  formats, and treats an SKAdNetwork ID or overlapping scheme pattern claimed by two SDKs as an
  error unless `registry.toml` allows it with a reason.

- **Registry 2026.12.2: 234 SDKs (was 77).** 157 new SDK files: ad networks (for example
  Criteo, Moloco, BIGO Ads, Ogury, KIDOZ, SuperAwesome), attribution and engagement, analytics
  and session replay, crash and performance monitoring, support chat, consent (CMP), maps and
  location, login, payments, feature flags, identity checks, push, and more China- and
  Russia-linked SDKs (Tencent, Baidu, Huawei kits, Agora, NetEase, Honor, Meizu, Sber ID,
  YooKassa, RuStore, 2GIS). Signals were checked against published Maven artifacts,
  CocoaPods specs or vendor docs; every ownership fact has a source and the day it was read.
  Countries added: Estonia, Japan, South Korea, Spain, Sweden.
- **First Iranian SDKs and more high-risk SDKs:** Iranian ad, push, analytics and billing
  SDKs (Tapsell, Adivery, Pushe, Metrix, Chabok, Najva, AdTrace, Cafe Bazaar, Myket), Chinese
  device-risk, speech and face SDKs (GeeTest, Shumei, NetEase Yidun, Dingxiang, iFlytek, Megvii),
  more Russian SDKs (OK, Tinkoff ID, AppMetrica Push, Varioqub), and retired SDKs still found in
  older apps (MoPub, Twitter Kit, HockeyApp, Parse, Localytics).
- An iOS framework named only `SupportSDK` or `ConsentViewController` is treated as a common
  name: without the vendor's bundle id, a match is reported as possible.
- **US government lists in the origin report.** A separate section shows when a company in an
  SDK's records (owner, parent, ultimate parent, data controller or publisher) appears on the
  Commerce Entity List, the FCC Covered List, the OFAC SDN List or OFAC's non-SDN lists. Links
  are hand-written, each with sources and a written reason, in the new registry file
  `us_lists.toml`; names are never matched automatically. Each line gives the role's scope
  when it has one (for example "for Chinese-mainland accounts") and the source the role rests
  on. First links: Huawei Technologies, Huawei Software Technologies and iFLYTEK (Entity
  List), Huawei Investment & Holding and Huawei Technologies
  (OFAC non-SDN CMIC list), Sberbank and T-Bank (OFAC SDN List). Choose lists with
  `--us-lists` or `us_lists` in `sdklens.toml` (default: all). The validator checks the new
  file. JSON schema version 3 (new fields only) and a new SARIF rule,
  `sdklens/origin/us-government-list`.
- `sdklens.api.scan()`: scan from Python and get the JSON, Markdown or SARIF back. The command
  line is now a thin shell over it. See docs/for-developers.md.
- A JSON Schema file for the output, `src/sdklens/reports/scan/data/output.schema.json`
  (shipped in the package). The tests check every JSON document they make against it.

### Changed

- A skipped DEX file (over a size or count cap) no longer makes an app "look packed".
- "Maybe the app maker's own code" needs a company name of 4 or more letters (not `com.my`).
- Reports say SDKs outside the registry are "not named" (their largest packages are shown).

- **An Android SDK is "found" only when its code or files are.** A component the manifest declares
  but no code defines, or a `<meta-data>` key alone, now gives *possible* (low), never *found*.
- **One rule for headquarters.** A statutory "principal place of business in Hong Kong" is not a
  headquarters (Tencent, Kuaishou); two offices a company states itself are not a dispute (BIGO Ads
  is now listed). GLEIF's `NON_CONSOLIDATING` code no longer stands for "no company above", so
  AppLovin, Braze, Datadog, Microsoft Clarity, Mixpanel and Singular are "parent not recorded".
- MMKV has an owner and a group (listed), shown on its own line as an on-device library. Verve
  moved from Sweden to Ireland; Smaato and HyBid have their Verve parent.
- `sdklens batch` looks in subfolders, and an Android folder named like `com.example.app` is no
  longer taken for an iOS app.

- Origin report: only the share owned is compared with an ownership test. Votes no longer
  count (JPush's founder holds 76.2% of the votes but not of the shares, and was shown at or
  above the DOJ rule's 50%); a majority of the votes is shown as a question of control.
- Registry: GameAnalytics gets the Mobvista stake facts that Mintegral has (status `review`),
  Easemob gets Agora's, and the Getui stake fact is split into one per holder.
- JSON schema version 6: ownership is written once. `findings[].ownership.country_rules` and
  `reports.origin.sdks[].entities` are removed (the origin report's `rules` and
  `findings[].ownership.entities` hold the same data); `findings[].ownership.entities` gained
  `gleif_exception`. See docs/reference/output-changes.md.
- Inside the code: the origin and kids reports return typed results, and the scan output reads
  them instead of re-reading Markdown; every readytoship import is in one adapter file
  (`platforms/_rts.py`) and readytoship is pinned to `~=0.6.2`; Markdown escaping and shared
  wording moved from `core` to `reports/common`, and outside `core` code imports only
  `sdklens.core` (the architecture test fails on deeper imports).

- `origin`: when no SDK has a DOJ-listed country, the report now says this is not a finding
  that the DOJ rule does not apply, and why.
- PADFA text gives the data-broker definition (15 U.S.C. 9901(c)(3)(A)).
- The short status "no listed country recorded" now ends "(not a clearance)".
- Registry: Umeng's Alibaba fact and TrustDecision's Tongdun country are `low` (reported, not
  confirmed), so TrustDecision is now "owner not recorded". BIGO Ads' JOYY fact is `medium`.
  ByteDance brand-page facts and the TikTok Supreme Court fact say what the source does not
  state. Agora, Inc. has its Santa Clara headquarters on file next to Shanghai.
- `origin` summary has `listed_possible` and `review_possible`: how many of the listed and review
  SDKs rest on weak evidence only. The Markdown summary, next steps and SARIF messages say so.
- `scan -o FILE` prints a short summary on standard error; `--quiet` turns it off.
- A text `"true"` or `"false"` in Android meta-data is shown as "text, not a boolean: the SDK
  may not read it as true".
- **Registry 2026.12.7:** facts sourced only to news reports or to enforcement cases against
  app makers were replaced or removed. Kochava's owner and countries now come from the Idaho
  Secretary of State's business record. One SDK's former buyer is described by role, not by
  name. A US-list link no longer cites an expired certificate.
- The GitHub Action's job summary always says the results are evidence for review, not legal
  advice.
- Documentation: a shorter README organised by audience, with diagrams; new pages
  [How it works](docs/how-it-works.md) and [Why it matters](docs/why.md); a "pick your path"
  [documentation index](docs/index.md); short summaries and diagrams at the top of the longer
  pages. The design notes moved to [docs/design.md](docs/design.md) and the plan to a short
  [roadmap](docs/roadmap.md). The licence of the non-registry data files is stated.
- **Origin report: new status `review` (JSON schema version 5).** A disputed fact, or a
  listed country recorded for a company whose ownership is not confirmed, no longer gives a
  plain yes or no: the SDK is marked *review* with the reason (`sources_disagree`,
  `owner_not_confirmed`, `outside_owner_chain`, `unnamed_region`). Hong Kong and Macau under
  the PADFA list alone are *review*, because that list does not name them separately. `listed`
  now needs a confirmed owner and an undisputed fact. News and low-confidence facts still never
  set a status. The column is now called "Owner-chain country status". New SARIF rule
  `sdklens/origin/country-list-review`.
- A GLEIF reporting exception (for example NON_CONSOLIDATING) is no longer treated as a parent
  company.
- **Registry validator:** `high` confidence only for official filings, LEI records and
  government sources; news and other sources only `low`; LEI facts must cite the GLEIF API and
  pass the ISO 17442 check digits; a company named in several SDK files must have the same
  country facts in each.
- **Detection:** fewer findings from weak or borrowed evidence. On iOS, an app and its
  extensions are one source; a short Objective-C prefix needs five or more classes; a
  common-word framework name needs the vendor's bundle id; `<queries>` match exactly; a
  settings key alone is not a finding. Code-settings search skips strings, comments and
  imports. Android settings are read as Android reads them (application-level meta-data, the
  last one wins).
- **Coverage notes:** the scan says when it may have missed code (unreadable class names,
  non-standard DEX or JAR files, packers, missing splits, size caps), in the text report and
  as the SARIF result `sdklens/scan/coverage`.
- **Kids report:** lists every registry SDK found (not only ad and tracking SDKs) and says
  which child-directed settings were checked.
- **GitHub Action:** the coverage note is shown as a notice and never counts towards
  `fail-on`; new input `fail-on-incomplete` (default off). The Action no longer reads a
  `sdklens.toml` from the workspace on its own: pass `config: sdklens.toml`.
- Registry: owner and country facts corrected and added for many SDKs; facts from lapsed LEI
  records are `medium`; four signals that caused wrong findings removed or narrowed
  (Firebase Remote Config, Firebase Performance, Google Maps for React Native, CleverTap's
  ad ID setting).

- **Registry 2026.12.6:** owners or countries from primary sources for 30 SDKs that had
  none (filings, GLEIF, company registers, the vendors' own terms). Six SDKs whose owner no
  primary source names were removed: ACRA, Najva, Onfido, Parse, Pushe and Twitter Kit.

### Fixed

- Registry sources, after every cited source was re-read: the Yandex ID companies for
  Kazakhstan, Turkey, Uzbekistan and Serbia (and ID Tech LLC) now cite the Yandex ID terms of
  use that name them, not the API terms; the UK and Irish TikTok companies' countries now cite
  Companies House and the Irish Data Protection Commission, not a "(UK)" or "(Ireland)" label;
  Kuaishou's founder stakes are dated 2026-04-15 (the report's latest practicable date), not
  the year end. Alibaba's Hangzhou head-office fact is medium confidence (the address is for
  the group's major businesses; the registrant's offices are in Hong Kong), and Tuya Smart
  Inc.'s US address is low (a postal address). Notes on ByteDance's head office, Yandex Mobile
  Ads, GrowingIO and Getui say more plainly what each source does not show. No status changes.

- GitHub Action: every Python step runs with `-I`, so files in the workspace (which a pull
  request controls) can no longer be imported in place of the standard library.
- Android: a manifest whose string pool does not fit its own chunk is refused. A crafted 130 KB
  app could otherwise take minutes and gigabytes to scan.
- `sdklens batch`: CSV cells that start with `=`, `+`, `-` or `@` get a leading apostrophe, so a
  spreadsheet does not run them as formulas. Apps whose names collide keep separate result files.
- A computer whose clock is behind the registry's dates can scan. "Date in the future" stays an
  error for `sdklens registry validate`.
- Kids summary line: it now says how many settings of the other SDKs were checked and differ.
- Hermes bytecode reading is capped at 64 MiB; package-prefix and DEX name handling is
  capped, so a crafted app cannot make a scan very slow.

### Removed

- Capacitor and Cordova plugin lists (built apps and `config.xml` / `plugin.xml` in source). The
  native SDKs of such apps are still found by the Android and iOS scan.
- `contrib/android-build` and `docs/source-builds.md`.
- `bench/`: the accuracy benchmark moved to its own repository, mobile-sdklens-bench.

### Security

- `sdklens batch` passes app paths after `--` and as absolute paths, so a file named like an
  option (for example `--config=x.apk`) can no longer change how the batch scans.
- `sdklens scan` no longer reads a `sdklens.toml` that sits inside a folder being scanned
  (for example `sdklens scan .` in an untrusted project). Pass `--config` to use one.
- Markdown output breaks up bare URLs (`https\://`, `www\.`) in app-controlled text, so GitHub
  does not turn them into links. The GitHub Action's job summary now uses the same escaping.
- An app's DEX entries are capped by count whether or not they can be read.
- The release workflow pins `build` and `twine`; CI jobs have time limits. The benchmark's
  Maven resolver accepts only plain coordinates from downloaded POMs.

### The first build

What the first build held, before the review rounds above.

#### Added

- **Foundations.** Package skeleton with strict module boundaries checked by a test in CI; an
  evidence model (signals, findings, confidence); the registry format and its validator
  (`sdklens registry validate`).
- **Android.** Scan an APK, a base APK with its split APKs, or an App Bundle. Signals from DEX
  class names, manifest components and `<meta-data>`, permissions, `<queries>`, native libraries
  and library version files. Data the app can reach, from permissions. SDK settings found in
  the manifest.
- **iOS.** Scan an `.ipa` or a `.app` folder. Embedded frameworks and their `Info.plist`,
  privacy manifests, Objective-C class names, linked libraries, entitlements and usage
  descriptions. An encryption check that reports what could not be read; nothing is
  decrypted.
- **Reports.** The `origin` report (owner, parent chain, countries, and the DOJ 28 CFR 202.601
  and PADFA country lists) and the `kids` report (ad and tracking SDKs, settings that relate to children,
  age-signal APIs). Output as JSON (versioned schema), Markdown and SARIF 2.1.0.
  `--reports`, `--min-confidence`, `--country-lists` and a `sdklens.toml` config file. Every
  country fact is printed with its own source; sources last read more than 12 months before
  the scan are marked; every report says how to report a wrong fact. Settings are called
  child-directed only when the vendor documents them for children or COPPA.
- **Batch.** `sdklens batch` scans many apps with per-app time and memory limits, and records
  the registry version and hash.
- **Registry.** 77 SDKs with detection signals and settings, and sourced, dated ownership facts
  or an explicit `owner_unknown`.
- **React Native.** Module paths from plain JS bundles and the string table of Hermes bytecode
  (versions 59 to 96), linked to the native SDKs found.
- **Flutter.** `package:` URIs from the Dart snapshot, the generated plugin registrant and iOS
  plugin frameworks.
- **Capacitor and Cordova.** Their plugin lists.
- **Source input.** `--source` reads Gradle lock files, version catalogs and build files, a saved
  Gradle dependency tree (`--gradle-deps`), `Podfile.lock`, `Package.resolved`,
  `Cartfile.resolved`, `pubspec.lock` and npm, yarn and pnpm lock files, plus some settings made
  in code. With an app as well, it reports what is in one but not the other. A documented
  container recipe for building from source safely.
- **Project.** Registry data licensed CC-BY-4.0; a corrections process; CONTRIBUTING, SECURITY
  and Code of Conduct; issue forms; a GitHub Action that uploads SARIF to code scanning; a
  release workflow for PyPI trusted publishing; example reports.

[Unreleased]: https://github.com/msr2604/mobile-sdklens/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/msr2604/mobile-sdklens/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/msr2604/mobile-sdklens/releases/tag/v0.1.0
