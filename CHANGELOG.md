# Changelog

All notable changes to sdklens are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Three things are versioned separately:

- the **tool** (this changelog, semver);
- the **JSON output** (`schema_version`; see [docs/output-schema.md](docs/output-schema.md));
- the **registry data** (each fact carries the date it was read).

## [Unreleased]

### Added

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
  are hand-reviewed, each with sources and a written reason, in the new registry file
  `us_lists.toml`; names are never matched automatically. Each line gives the role's scope
  when it has one (for example "for Chinese-mainland accounts") and the source the role rests
  on. First links: Huawei Technologies, Huawei Software Technologies and iFLYTEK (Entity
  List), Huawei Investment & Holding and Huawei Technologies
  (OFAC non-SDN CMIC list), Sberbank and T-Bank (OFAC SDN List). Choose lists with
  `--us-lists` or `us_lists` in `sdklens.toml` (default: all). The validator checks the new
  file. JSON schema version 3 (new fields only) and a new SARIF rule,
  `sdklens/origin/us-government-list`.

## [0.1.0] - Unreleased

First public release.

### Added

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

[Unreleased]: https://github.com/msr2604/mobile-sdklens/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/msr2604/mobile-sdklens/releases/tag/v0.1.0
