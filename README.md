# sdklens

**Find the third-party SDKs in a mobile app, who owns them, and how they are set up.**

[![CI](https://github.com/msr2604/mobile-sdklens/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-sdklens/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue)
![Data: CC--BY--4.0](https://img.shields.io/badge/data-CC--BY--4.0-lightgrey)

sdklens reads an Android or iOS app (or its project's lock files) on your machine or in CI. It
lists the SDKs inside, links each one to its owner, parent company and countries from an open,
sourced registry, and shows the settings that matter for children's data. Nothing is uploaded.

## Why

Some US rules depend on who owns the companies that can receive data from an app, or on
what an app discloses to third parties:

- **DOJ Data Security Program** ([28 CFR Part 202](https://www.ecfr.gov/current/title-28/chapter-I/part-202),
  in effect since April 8, 2025). It limits some transactions that give access to bulk US
  sensitive personal data to "covered persons", which include entities 50% or more owned by a
  listed country of concern. Ownership, not server location, is part of the test.
- **PADFA** ([15 U.S.C. 9901](https://www.law.cornell.edu/uscode/text/15/9901)). It limits data
  brokers making sensitive data of US individuals available to entities controlled by listed
  foreign adversary countries.
- **COPPA Rule** ([16 CFR Part 312](https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312)).
  For operators it covers, the amended rule requires separate verifiable parental consent before
  a child's personal information is disclosed to third parties, unless the disclosure is
  integral to the service (16 CFR 312.5(a)(2)).

To answer questions under these rules you first need to know which SDKs are in a build and who
owns them. sdklens gives you that evidence, with a source for every fact. It does not tell you
whether a rule applies to your app. **It is not legal advice.**

## Install

sdklens needs Python 3.12 or newer.

```sh
# Until the first release is on PyPI: install from GitHub
pipx install git+https://github.com/msr2604/mobile-sdklens
# or
pip install git+https://github.com/msr2604/mobile-sdklens
```

Once it is published to PyPI:

```sh
pipx install sdklens      # or: pip install sdklens   or: uv tool install sdklens
```

It depends on [readytoship](https://pypi.org/project/readytoship/) (same author, Apache-2.0),
which opens APK and IPA files. Everything else is the Python standard library.

## Quick start

```sh
sdklens scan app.apk --format markdown -o report.md     # read it
sdklens scan app.ipa                                    # JSON on standard output
sdklens scan app.aab --source ~/code/my-app             # compare the app with its lock files
sdklens scan app.apk --format sarif -o sdklens.sarif    # for code scanning
```

Inputs: `.apk`, a base APK with its split APKs, `.aab`, `.ipa`, a `.app` folder, or a project
folder (lock files only). Exit codes: `0` scan ran, `1` registry errors (`sdklens registry
validate`), `2` usage error, `3` the app could not be read.

## What you get

An excerpt from the Markdown report for a small synthetic test app (full output in
[docs/examples](docs/examples/)):

```text
## SDKs found

| SDK                                                 | Category | Version | Confidence | Owner                     |
|-----------------------------------------------------|----------|---------|------------|---------------------------|
| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads      | unknown | high       | Google LLC; Google         |
| Sentry SDK (`sentry`)                               | crash    | unknown | high       | Functional Software, Inc. |

### Sentry SDK
- class_prefix: `io.sentry` in classes.dex (1 classes in 1 packages)
- manifest_component: `io.sentry.android.core.SentryInitProvider` in AndroidManifest.xml (<provider>)

## Settings
| SDK    | Setting                                                    | Key                          | Status                      | Value | Safer value |
|--------|------------------------------------------------------------|------------------------------|-----------------------------|-------|-------------|
| sentry | Send default PII (deprecated; replaced by Data Collection) | `io.sentry.send-default-pii` | set, not to the safer value | true  | false       |
```

Every finding carries its evidence and a confidence level. Every ownership fact carries a
source link, a source type and the day it was read.

## What it covers

Accuracy has not been measured on a public ground-truth set yet; treat the levels below as the
design intent, not a measured result.

| Input | What sdklens reads | Coverage |
|---|---|---|
| Android APK, split APKs, App Bundle | DEX class names, manifest components and `<meta-data>`, permissions, `<queries>`, native libraries, library version files | Good. Code renamed by R8/ProGuard can be missed |
| iOS `.ipa` / `.app` (your own build) | Embedded frameworks and their `Info.plist`, privacy manifests, Objective-C class names, linked libraries, entitlements, usage descriptions | Good for unencrypted builds |
| iOS app downloaded from the App Store | Same, but the encrypted main binary is skipped and reported as unreadable | Partial. sdklens never decrypts |
| Flutter (inside Android or iOS) | `package:` URIs in the Dart snapshot, the generated plugin registrant, plugin frameworks | Partial. `--obfuscate` hides package names |
| React Native (inside Android or iOS) | Module paths in plain JS bundles; the string table of Hermes bytecode (versions 59 to 96) | Basic. Release bundles keep few module paths |
| Capacitor and Cordova | Their plugin lists (plain files in the app) | Good for plugins; web code is not analysed |
| Project source (no build) | `gradle.lockfile`, a saved Gradle dependency tree, version catalogs, `Podfile.lock`, `Package.resolved`, `Cartfile.resolved`, `pubspec.lock`, npm/yarn/pnpm lock files; some settings made in code | Good for lock files; build files are best effort. Nothing is built or run |

With an app and its source together, sdklens reports what is in one but not the other
([docs/source.md](docs/source.md)).

## Reports and formats

Two reports follow the scan summary. Pick them with `--reports origin,kids` (default: both).

- **origin**: the owner, parent chain and countries of each SDK, as the sources state them, and
  whether the DOJ list (28 CFR 202.601) or the PADFA list names those countries. It explains the
  DOJ data thresholds in plain words but never says whether one is met.
- **kids**: ad, analytics, attribution and tracking SDKs, their known settings that relate to children
  (safer value, other value, not found, set in code), the platform age-signal APIs, and the data
  the app can reach that matters for children. It does not decide whether an app is directed to
  children.

| Format | Use | Flag |
|---|---|---|
| JSON | Tools and pipelines; versioned schema ([docs/output-schema.md](docs/output-schema.md)) | `--format json` (default) |
| Markdown | People | `--format markdown` |
| SARIF 2.1.0 | GitHub code scanning and other SARIF viewers | `--format sarif` |

Options can live in a `sdklens.toml` file ([docs/configuration.md](docs/configuration.md)).

## Use in CI

A GitHub Action scans your build and uploads the results to code scanning:

```yaml
permissions:
  contents: read
  security-events: write    # to upload SARIF

steps:
  - uses: actions/checkout@v7
  - run: ./gradlew assembleRelease
  - uses: msr2604/mobile-sdklens@v0.1.0     # pin a tag or a commit SHA
    with:
      path: app/build/outputs/apk/release/app-release.apk
```

Inputs, outputs and a non-GitHub example are in [docs/github-action.md](docs/github-action.md).

## The registry

The [registry](src/sdklens/registry/data/) is the data behind the reports: one TOML file per SDK with detection
signals, known settings, and ownership facts. It covers 77 SDKs today.

- **Sourced and dated.** Every fact has a source link, a source type (official filing, LEI
  registry, vendor site, government, news, other), the day it was read, and a confidence level.
- **Facts, not labels.** Each fact is one checkable sentence ("registered in X per [filing]").
  Percentages appear only where a source states them. When sources disagree, both are kept.
- **Open data.** The registry is licensed CC-BY-4.0 ([LICENSE-DATA](LICENSE-DATA)). Nothing is
  copied from share-alike or non-commercial datasets.
- **Corrections.** If a fact is wrong or out of date, see [CORRECTIONS.md](CORRECTIONS.md). You
  can use a public issue form or a private channel.

The format and the validator rules are in [registry/README.md](registry/README.md).

## Limits

- **Static only.** sdklens reads the app's files and never runs the app.
- **Presence, not activity.** It shows that an SDK is in the build and what the app *can*
  reach, not what any SDK actually collects or sends.
- **Shrinkers and dynamic code.** Code renamed by R8 or ProGuard, or loaded at run time, can
  be missed. The report says how much of the code it could not name.
- **iOS App Store encryption.** App Store downloads are encrypted. sdklens reports what it
  could not read and never decrypts or bypasses any protection. Scan your own build instead.
- **Settings made in code** are visible only with `--source`, and only for known patterns.
- **The registry can be out of date.** Facts older than 12 months are flagged for re-checking.
- **Not legal advice.** Reports are evidence for review by people who know your app and your
  obligations.

**Acceptable use.** Scan builds you have the right to analyse. The project does not publish
findings about specific third-party apps, and asks users not to publish findings that name a
third-party app without giving its maintainers a chance to respond.

sdklens is not affiliated with or endorsed by any SDK vendor or government. Product and company
names are trademarks of their owners and are used only to identify the SDKs.

## Documentation

- [Overview](docs/index.md) and [FAQ](docs/faq.md) (confidence levels, "can reach", iOS
  encryption, disputing a fact)
- [GitHub Action](docs/github-action.md)
- [Configuration](docs/configuration.md)
- [Source and lock files](docs/source.md) and [building from source safely](docs/source-builds.md)
- [JSON output schema](docs/output-schema.md)
- [Example reports](docs/examples/)
- [Changelog](CHANGELOG.md)

## Contributing

Bug reports, detection problems, new SDKs and fact corrections are all welcome. Start with
[CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately as described in
[SECURITY.md](SECURITY.md). This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md).

## Licence

- Code: [Apache-2.0](LICENSE). Keep the [NOTICE](NOTICE) file in copies and derived works.
- Registry data (`src/sdklens/registry/data/`): [CC-BY-4.0](LICENSE-DATA). Short quotations from third-party
  documents remain their owners' and are included to identify and verify facts.

## How to cite

If you use sdklens or its registry in research, please cite it. GitHub shows a "Cite this
repository" button built from [CITATION.cff](CITATION.cff).
