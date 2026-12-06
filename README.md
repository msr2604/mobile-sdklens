# sdklens

**Find the third-party SDKs in a mobile app, who owns them, and how they are set up.**

[![CI](https://github.com/msr2604/mobile-sdklens/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-sdklens/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![Code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue)
![Data: CC--BY--4.0](https://img.shields.io/badge/data-CC--BY--4.0-lightgrey)

sdklens reads an Android or iOS app on your machine or in CI. It lists the SDKs inside, links
each one to its owner, parent company and countries from an open registry where **every fact has
a source and a date**, and shows the settings that matter for children's data.
🔒 Nothing is uploaded.

```mermaid
flowchart LR
    A["📱 Your app<br/>APK · AAB · IPA · .app"] --> S
    L["📄 Lock files<br/>Gradle · CocoaPods · SPM · pub · npm"] -.optional.-> S
    subgraph S["sdklens (runs locally)"]
        direction TB
        D["🔍 Detect SDKs<br/>with evidence + confidence"] --> M["📚 Match the open registry<br/>owners · countries · settings"]
    end
    S --> O["🌍 origin report<br/>owners and country lists"]
    S --> K["🧒 kids report<br/>ad/tracking SDKs and their settings"]
    O & K --> F["JSON · Markdown · SARIF"]
```

## 👥 Who it is for

| You are | sdklens helps you | Start with |
|---|---|---|
| 📱 **App developer** | Know exactly what ships in your build, and catch SDK settings that collect more than you meant | [Quick start](#-quick-start) |
| ⚖️ **Privacy or compliance reviewer** | Get sourced owner and country facts for each SDK, ready for due diligence | [Why it matters](docs/why.md) |
| 🏛️ **Security team** (government, health, education) | Check apps you build, buy or approve, in CI, with SARIF in code scanning | [GitHub Action](docs/github-action.md) |
| 🎓 **Researcher** | Measure SDK use with a repeatable, sourced, open method | [How it works](docs/how-it-works.md) · [Accuracy](docs/accuracy.md) |

## 🚀 Quick start

Needs Python 3.12 or newer.

```sh
pipx install git+https://github.com/msr2604/mobile-sdklens   # `pipx install sdklens` once on PyPI

sdklens scan app.apk --format markdown -o report.md      # a report for people
sdklens scan app.ipa                                     # JSON on standard output
sdklens scan app.aab --source ~/code/my-app              # compare the app with its lock files
sdklens scan app.apk --format sarif -o sdklens.sarif     # for GitHub code scanning
```

In CI, use the GitHub Action:

```yaml
- uses: msr2604/mobile-sdklens@v0.1.0      # pin a tag or a commit SHA
  with:
    path: app/build/outputs/apk/release/app-release.apk
```

## 🔎 What you get

An excerpt from the report on a small synthetic test app ([full examples](docs/examples/)):

```text
## SDKs

| SDK | Category | Detection | Owner (owner's countries) | Owner-chain country status | Settings |
|---|---|---|---|---|---|
| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | found (medium) | Google LLC (US) | no listed country recorded | 2 in code or not visible |
| JPush (Jiguang push SDK) (`jpush`) | push | found (medium) | 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.) (CN); Aurora Mobile Limited (CN, KY) | on a chosen list | none documented in the registry |
| Sentry SDK (`sentry`) | crash | found (medium) | Functional Software, Inc. (US) | parent not recorded | 2 checked (2 differ), 3 not found |
```

Every finding shows its **evidence** and a **confidence** level. Every owner and country fact is
printed with its **source link** and the **day it was read**.

## ✅ What it reads

| | Inputs |
|---|---|
| 🤖 **Android** | APK, split APKs, App Bundle (AAB) |
| 🍎 **iOS** | `.ipa`, `.app`. App Store builds are encrypted: sdklens reads what it can and **never decrypts** |
| 🧩 **Cross-platform** | Flutter, React Native (JS and Hermes), Capacitor, Cordova |
| 📄 **Source** | Lock files and dependency trees; nothing is built or run |

The registry covers **228 SDKs**. Coverage per input and the confidence rules are in
[How it works](docs/how-it-works.md); measured precision and recall are in
[Accuracy](docs/accuracy.md).

## ⚖️ Why it matters

Some US rules turn on **who owns** the companies that can receive an app's data, or on what an
app **discloses to third parties**: the DOJ Data Security Program (28 CFR Part 202), the
Protecting Americans' Data from Foreign Adversaries Act (PADFA) and the amended COPPA Rule.
Answering them starts with knowing which SDKs are in a build and who owns them.
[Read more, with sources →](docs/why.md)

> [!IMPORTANT]
> sdklens gives **evidence for review, not legal advice**. It never says whether a rule applies
> to your app.

## ⚠️ Limits

- **Static only:** it reads files and never runs the app.
- **Presence, not activity:** it shows what an SDK *can* reach, not what it sends.
- **Hidden code can be missed:** renamed (R8/ProGuard), downloaded at run time, or encrypted.
- **Facts can go stale:** each shows its date; reports flag sources older than 12 months.

**Acceptable use:** scan builds you have the right to analyse. Please do not publish findings
that name a third-party app without giving its makers a chance to respond.

## 📚 Documentation

| Topic | Page |
|---|---|
| Overview and all pages | [docs/index.md](docs/index.md) |
| How it works: pipeline, inputs, reports, confidence | [docs/how-it-works.md](docs/how-it-works.md) |
| Why it matters: the rules, with sources | [docs/why.md](docs/why.md) |
| CI and configuration | [GitHub Action](docs/github-action.md) · [Configuration](docs/configuration.md) |
| The registry and corrections | [Registry format](registry/README.md) · [Corrections](CORRECTIONS.md) |
| Questions | [FAQ](docs/faq.md) |

## 🤝 Contributing

Bug reports, missed SDKs, new SDKs and fact corrections are all welcome: see
[CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately
([SECURITY.md](SECURITY.md)). This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md).

## 📄 Licence and citation

- Code: [Apache-2.0](LICENSE), with the [NOTICE](NOTICE) file. Data files shipped with the code
  outside the registry are part of the code.
- Registry data (`src/sdklens/registry/data/`): [CC-BY-4.0](LICENSE-DATA). Short quotations
  from third-party documents remain their owners'.
- Citing sdklens in research? Use GitHub's "Cite this repository" button
  ([CITATION.cff](CITATION.cff)).

sdklens is not affiliated with or endorsed by any SDK vendor or government. Product and company
names are trademarks of their owners and are used only to identify the SDKs.
