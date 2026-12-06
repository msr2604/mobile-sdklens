# 🏗️ Design

> **In short:** sdklens lists the SDKs in a mobile app and links each to sourced owner facts.
> It is static, local, evidence-first and never legal advice. This page records the problem,
> goals, non-goals, users, architecture and risks behind those choices.

Why sdklens exists, what it does and does not do, and how it is built. For what changed in each release, see the [changelog](../CHANGELOG.md).

## 1. The problem

Mobile apps ship with code from other companies: SDKs for ads, analytics, attribution, push
messages, crash reports and more. Some US rules depend on who owns the companies that can
receive an app's data, or on what an app discloses to third parties:

- **28 CFR Part 202** (the Justice Department's Data Security Program, in force since April 8,
  2025; its due-diligence, audit and reporting duties since October 6, 2025). It limits giving
  "countries of concern" or "covered persons" (companies organized or based there, companies
  50% or more owned by them, and certain individuals) access to government-related data or
  bulk US sensitive personal data. For example, precise location data on more than 1,000 US
  devices at any point in the preceding 12 months counts as bulk (28 CFR 202.205). Its
  covered-person test includes ownership (50% or more) and place of organization or principal
  place of business (28 CFR 202.211), not where servers sit. One of the rule's own examples is
  an app whose maker knowingly installed SDKs that give such access for targeted advertising
  (28 CFR 202.214(b)(7)).
- **The amended COPPA Rule** (16 CFR Part 312; effective 2025-06-23, compliance required by
  2026-04-22). For operators covered by COPPA, it requires separate verifiable parental consent
  to disclose a child's personal information to third parties, unless the disclosure is
  integral to the service (16 CFR 312.5(a)(2)). Some uses of persistent identifiers for
  internal operations need no consent (312.5(c)(7)).
- **FTC cases involving SDKs**, for example *US v. Apitor* (2025; the [complaint](https://www.ftc.gov/system/files/ftc_gov/pdf/Apitor-Complaint.pdf) alleged the app
  let the JPush SDK collect children's precise location) and *US v. Easy Healthcare* (Premom,
  2023; the [complaint](https://www.ftc.gov/system/files/ftc_gov/pdf/2023186easyhealthcarecomplaint.pdf)
  alleged that the app shared users' health information with Google and AppsFlyer; that it
  shared social media account information with Umeng; and that the SDKs of Umeng and Jiguang,
  which the complaint describes as Chinese analytics providers, collected device identifiers
  and precise location and sent them to those two companies). Both cases settled; the
  allegations concern the app makers.

App makers, agencies, schools and health teams often can't answer four simple questions about
a build:

1. Which SDKs are inside, and which versions?
2. Who legally owns each one, and in which country? Where does that fact come from?
3. What data can each SDK reach?
4. Are the SDK's child-safe settings turned on?

Tools today find trackers, but none links each SDK to its legal owner, parent company and
country with a cited source and date. That open, sourced ownership registry is the main new
contribution of this project.

## 2. Goals

- G1. List the third-party SDKs in a mobile app, with versions where possible.
- G2. Link each SDK to its owner, parent chain and country from an open registry where every
  fact has a source link and a "checked" date.
- G3. Show what each SDK can reach (location, contacts, device IDs, health data and so on).
- G4. Show whether known child-safe settings are on, and whether the app uses the platform
  age-signal APIs.
- G5. Give a confidence score and the evidence for every finding.
- G6. Produce reports people can act on: `origin` (countries of concern) and `kids` (children's
  privacy).
- G7. Run locally and in CI, on builds the user has the right to analyse, with no upload to any
  server.

## 3. Non-goals

- Not legal advice. Reports present evidence for review. They never say "this app is breaking
  the law".
- Not traffic analysis. sdklens says what an SDK *can* reach, never what it *sends*. Run-time
  checks may come later as a separate module.
- Not malware detection or app security scanning.
- No App Store decryption. sdklens never breaks or bypasses FairPlay or any other protection.
- No hosted service and no public lists that name other people's apps. The project does not
  publish findings about specific third-party apps; accuracy results are reported per SDK and
  per signal, not per named app.

## 4. Users

| User | What they need |
|---|---|
| App makers and their compliance teams | Know what is in their own build before release; answer due-diligence questions |
| Government app and security teams | Check apps they build, buy or are asked to approve, and their vendors, against ownership-based rules |
| Health and education organisations | Check apps they build or buy for tracking SDKs and kid-safe settings |
| Researchers | Measure SDK use across apps they have lawfully obtained, with a repeatable, sourced method. Findings about specific third-party apps go privately to their maintainers; the project does not publish them |

## 5. Inputs

Two kinds of input. Both are required in the long run.

**A. Finished app (MVP).**
- Android: `.apk`, split APKs, `.aab`. Later: `.apks`, `.xapk`.
- iOS: `.ipa`, `.app`. If parts of the binary are encrypted, sdklens says so and reports
  which signals it could not read.

**B. Source code (after MVP).**
- Step 1: read lock files and dependency files (`gradle.lockfile`, Gradle dependency tree output,
  `Podfile.lock`, `Package.resolved`, `pubspec.lock`, `package-lock.json`, `yarn.lock`).
- Step 2: build the app from source, then scan the result with input A's scanner. Builds run
  only in a sandbox (for example a container with no network after dependencies are fetched),
  because build scripts can run any code. iOS builds need macOS and Xcode.
- Source also reveals settings made in code, such as AdMob's child-directed tag.

When both A and B are given for the same app, sdklens compares them and reports anything found
in one but not the other.

## 6. Outputs

- JSON (stable, versioned schema), SARIF (for code-scanning tools) and Markdown.
- Each SDK finding includes: id, name, version (or "unknown"), owner chain with ownership
  percentages, countries, registry sources and checked dates, data it can reach, settings found,
  confidence level, and the list of evidence behind it.
- Unknowns are shown, never hidden: "owner unknown", "version unknown", "not readable
  (encrypted)".
- Every report carries the same limits note: static analysis, presence not activity, not legal
  advice.

## 7. Confidence score

There are two scales, and reports name them apart.

**Detection confidence** (how sure sdklens is that an SDK is in the app) counts independent
sources of evidence, not kinds of signal (`src/sdklens/core/confidence.py` has the details):
everything one Android library brings into a build (classes, manifest entries, native
libraries, version files) is one source; an iOS bundle is one source; the project's dependency
files are one source; a cross-platform framework's own package record is one source.

| Level | Meaning |
|---|---|
| High | Strong evidence from two or more independent sources, for example the app's classes and the project's lock file |
| Medium | Strong evidence from one source, however many signals it has (a binary scan of a native Android app is medium at most) |
| Low | Weak hints only, for example a name inside a string, a `<queries>` entry or an entitlement. Reports call these SDKs **possible**, never "found" |

**Fact confidence** (how strong the source of an ownership fact is): high = a regulator filing,
or a registry such as GLEIF whose record is current; medium = the company's own site, a lapsed
LEI record, or a negative LEI search; low = news or other secondary sources. Low-confidence and
news facts are shown as reported, not confirmed, and never set an owner-chain country status
(`src/sdklens/core/ownership.py`). Both scales are explained in plain words in every Markdown
report, and are checked against apps where the true answer is known (section 11).

## 8. Configuration

- Pick reports: `--reports origin`, `--reports kids`, or both (default). The shared core runs
  once, whichever reports are chosen.
- Same options in a config file kept in the project (`sdklens.toml`): reports, input type, output
  formats, minimum confidence to show, registry path or version, which country lists to apply.
- New reports plug in without changes to the core.

## 9. Architecture

Strict modules with small, written-down interfaces. No module reaches into another's internals.

```mermaid
flowchart TB
    CLI["cli<br/>command line and config"] --> REP["reports<br/>origin · kids · scan"]
    REP --> CORE["core<br/>evidence · matcher · confidence · data reach"]
    PLAT["platforms<br/>android · ios"] --> CORE
    FW["frameworks<br/>flutter · react_native · hybrid"] --> CORE
    IN["inputs<br/>binary · source"] --> CORE
    CORE --> REG[("registry<br/>schema · loader · validator · data")]
```

Arrows point from a module to what it may import. The test in `tests/test_architecture.py`
fails the build on any other import.

- Platforms and frameworks are two layers. A Flutter or React Native app is still an Android or
  iOS app on the outside. The platform module opens it; the framework module finds extra SDK
  signals inside the Dart or JavaScript code.
- Dependency direction: `cli → reports → core ← platforms/frameworks/inputs`; `registry` is used
  by `core` only. Platform modules never import each other. Framework modules use platform
  modules only through the core interface.
- Boundaries are checked by an automatic test (an AST import check like readytoship's
  `tests/test_architecture.py`) that runs in CI.
- Each module has its own tests and could later move to its own package.
- Reading app containers reuses **readytoship** (Apache-2.0, a tested version range in `pyproject.toml`). Gaps are filled
  in sdklens or sent upstream as small changes. Known gaps: DEX reading (sdklens), manifest
  `<meta-data>`, framework `Info.plist`, Mach-O load commands and encryption info.

## 10. Registry

The registry is a separate, versioned dataset in this repo.

- One file per SDK. Fields:
  - `id`, `name`;
  - detection signals (package prefixes, manifest components, native library names, iOS
    framework and bundle names, ObjC class prefixes, version files);
  - `data_reach` hints;
  - known settings (for example kid-safe flags), with the docs link that defines them;
  - `owner`: legal entity, LEI if any, parent chain with percentages, country of incorporation
    and of headquarters;
  - for every fact: `source_url`, `retrieved` date, `source_type`, `confidence`.
- Owner chains come first from **GLEIF** (CC0), then official filings and the vendor's own
  pages. Facts are written as checkable statements ("registered in X per [filing], retrieved
  [date]"), never as labels like "spyware".
- A registered address is not proof of control. Where address and control differ, record both.
- Country lists are data, not code: DOJ 28 CFR 202.601 and PADFA's list are kept separately,
  because they differ.
- Data licence: CC-BY-4.0 ([LICENSE-DATA](../LICENSE-DATA)). Code licence: Apache-2.0. No data is copied from
  share-alike or non-commercial sources (Exodus, Ghostery TrackerDB, DuckDuckGo Tracker Radar,
  OpenCorporates). They may be used only to cross-check.
- A validator runs in CI: every fact has a source and date, and facts older than 12 months are
  flagged for re-check.
- A public corrections process ([CORRECTIONS.md](../CORRECTIONS.md)): anyone, including SDK owners, can dispute a
  fact, publicly or privately; disputes are answered with sources.

## 11. Calibration before any public claim

- Ground-truth set: 20–30 open-source apps (for example from F-Droid) built with known
  dependencies, with and without R8, plus small test apps that include chosen SDKs on purpose.
- Measure precision and recall per signal and per SDK, and check that the confidence levels
  match reality. Published tables report results per SDK and per signal, not per named app.
- Cross-check against Exodus and MobSF on the same apps.
- Publish the accuracy table with each release. No public claim about detection quality without
  it.

## 12. First release scope

- Input A only: Android APK/AAB and iOS IPA (unencrypted parts).
- Registry of 50–100 SDKs: the most common ad, analytics, attribution and push SDKs, plus SDKs
  named in FTC cases and peer-reviewed studies.
- Android: DEX class names, manifest components and `<meta-data>`, native libraries, version
  files, permissions.
- iOS: frameworks and their Info.plist, privacy manifests, ObjC class names, imported symbols,
  encryption check.
- Both reports, thin versions. JSON + Markdown output.
- Confidence and evidence on every finding.

After that, in order (all now built): lock-file input and A-vs-B comparison; SARIF and a GitHub Action; React
Native and Flutter modules; sandboxed source builds.

## 13. Risks

| Risk | Mitigation |
|---|---|
| A wrong ownership claim harms a company | Sourced, dated facts; percentages, not labels; corrections process; legal review before the registry is public |
| Readers treat findings as proof of data sharing | "Can reach", never "sends"; limits note in every report |
| Missed or wrong SDKs (R8, merged iOS code) | Several signals per SDK; confidence levels; published accuracy |
| Owner facts go stale after acquisitions | Retrieval dates, 12-month re-check, CI warning |
| Copyright and anti-circumvention rules | No decryption; no redistribution of other people's apps |
| Licence contamination of the registry | Copy nothing from share-alike or non-commercial datasets |
| Running untrusted build scripts | Sandbox only; source builds come after MVP |
| readytoship API changes before 1.0 | Pin the version; small upstream changes; contract tests |

## 14. Ground rules

- Never upload other people's apps anywhere. Findings about a specific app go privately to its
  maintainers, never to public issues.
- Every legal or ownership claim in docs or data has a primary source. If none is found, leave
  it out.
