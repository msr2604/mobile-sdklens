# sdklens

**See which outside code is in a mobile app, who owns it, and what to ask about it.**

[![CI](https://github.com/msr2604/mobile-sdklens/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-sdklens/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![PyPI](https://img.shields.io/pypi/v/sdklens)](https://pypi.org/project/sdklens/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25501015.svg)](https://doi.org/10.5281/zenodo.25501015)
![Code: Apache-2.0](https://img.shields.io/badge/code-Apache--2.0-blue)
![Data: CC--BY--4.0](https://img.shields.io/badge/data-CC--BY--4.0-lightgrey)

Most apps include SDKs: ready-made code from other companies for ads, analytics, crash reports
and more. sdklens reads an Android or iOS app and tells you:

- 🔍 **which SDKs** are inside, with the evidence;
- 🏢 **who owns** each one and in which country, with a source and a date for every fact;
- 🧒 **which settings** matter for children's data.

🔒 It runs on your machine. Nothing is uploaded, run or decrypted.

<p align="center">
  <img src="docs/assets/demo.svg" width="820" alt="sdklens scans a test app, prints a four-line summary and writes a report that names three SDKs and their owner status">
</p>

## 🚀 Try it

Needs Python 3.12 or newer. There is no PyPI release yet, so install from this repository:

```sh
python3 -m pip install sdklens
sdklens scan app.apk --format markdown -o report.md
```

Then open `report.md`. More in the [60-second quickstart](docs/quickstart.md).

## 📄 What you get

A short report that starts like this ([full example](docs/examples/example-weather.md)):

> - **3 SDKs** from other companies found.
> - 🔴 **A country in the owner's or a parent's records is on a chosen list:** JPush (CN).
> - 🟡 **Not fully assessed (owner or parent not recorded):** Sentry SDK.
> - 🔵 **No listed country recorded (not a clearance):** Google Mobile Ads SDK.
> - 🧒 **Kids:** 1 ad SDK. 1 setting differs from the more protective value.

Then: what to do next, the SDKs to look at, and questions to ask, each with its rule section.
Add `--full` for every fact and its source. JSON, SARIF and a CycloneDX SBOM
(`--format cyclonedx`) are there for tools; `sdklens diff` compares two builds.

## 👋 Start here

| You are… | Read |
|---|---|
| 👩‍💻 A developer | [For developers](docs/for-developers.md) |
| ⚖️ In compliance or legal | [For compliance](docs/for-compliance.md) |
| 🎓 A researcher | [For researchers](docs/for-researchers.md) |

All pages: [docs](docs/index.md).

## ⚖️ Why it matters

Three US rules make app makers answer for the companies that get their users' data: the DOJ
Data Security Program, PADFA and the amended COPPA Rule. None of them bans an SDK by country.
They ask **who gets what data, under which deal**. sdklens gives you the SDK list and the owner
facts to start from. [The rules in plain words →](docs/why.md)

> [!IMPORTANT]
> sdklens gives **evidence to review, not legal advice**. It never says whether a rule applies
> to your app.

## 🚧 Limits

- It reads Android (APK, AAB) and iOS (IPA) apps, including Flutter and React Native ones.
- It knows **254 SDKs**. Other SDKs are not named; the report shows their largest code packages, without an owner.
- It reads files and never runs the app, so it cannot see what data is sent.
- iOS App Store apps are encrypted, so fewer SDKs are found there.
- Accuracy on real store apps is not measured yet, and owner facts still need a careful second
  review. See [Accuracy](docs/accuracy.md).

More: [What a scan cannot see](docs/limits.md).

## 🤝 Help and credit

- Wrong fact or missing SDK? [Corrections](CORRECTIONS.md) · [Contributing](CONTRIBUTING.md)
- Security problem? Report it privately: [SECURITY.md](SECURITY.md)
- Please scan only apps you have the right to analyse.

**Licence:** code [Apache-2.0](LICENSE) ([NOTICE](NOTICE)); registry data
[CC-BY-4.0](LICENSE-DATA). **Citing:** DOI [10.5281/zenodo.25501015](https://doi.org/10.5281/zenodo.25501015) (all versions),
or GitHub's "Cite this repository" button ([CITATION.cff](CITATION.cff)). **Name:** [TRADEMARKS.md](TRADEMARKS.md).

sdklens is not affiliated with or endorsed by any SDK vendor or government. Names are used only
to identify the SDKs.
