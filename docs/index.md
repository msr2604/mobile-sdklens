# sdklens documentation

sdklens finds the third-party SDKs in a mobile app, links each one to its owner, parent company
and countries from an open, sourced registry, and shows the settings that matter for
children's data. It runs on your machine or in CI and uploads nothing.

## What it does

- Reads a finished Android or iOS app (APK, split APKs, App Bundle, IPA, `.app`), including
  Flutter, React Native, Capacitor and Cordova apps, and a project's lock files.
- Matches what it finds against the [registry](../registry/README.md): one file per SDK with
  detection signals, known settings, and ownership facts, each with a source and a date.
- Gives every finding a confidence level and the evidence behind it. For iOS App Store builds,
  whose code is encrypted, it also reads the Info.plist to show which SDKs and ad networks the
  app is *set up for* (low confidence: [FAQ](faq.md#what-are-infoplist-clues-and-set-up-only)).
- Adds two reports: `origin` (owners, parents, countries, and which US country lists name
  them) and `kids` (ad and tracking SDKs, settings that relate to children, age-signal APIs).
- Writes JSON, Markdown or SARIF.

## What it does not do

- It does not run the app or watch its network traffic. It shows what an SDK **can** reach, not
  what it sends.
- It does not decide whether a law applies to your app, or whether your app complies. Reports
  are evidence for review, **not legal advice**.
- It does not decrypt App Store apps or bypass any protection.
- It does not detect malware or security bugs.
- It does not upload apps or results anywhere.

## Pages

| Page | What it covers |
|---|---|
| [FAQ](faq.md) | Limits, how confidence works, "can reach" vs "sends", iOS encryption and Info.plist clues, how to dispute a fact |
| [GitHub Action](github-action.md) | Scanning in CI and uploading SARIF to code scanning |
| [Configuration](configuration.md) | Flags and the `sdklens.toml` file |
| [Source and lock files](source.md) | `--source`, `--gradle-deps`, and the app-vs-source comparison |
| [Building from source safely](source-builds.md) | A container recipe for building an app before scanning it |
| [JSON output schema](output-schema.md) | Every field, the SARIF rules, and exit codes |
| [Detection accuracy](accuracy.md) | Precision and recall on 177 synthetic APKs with 54 SDKs (with and without R8), the F-Droid corpus, and an iOS bundle test |
| [Example reports](examples/) | Markdown and JSON from a small synthetic app |
| [Design](design.md) | Why sdklens exists, its goals and non-goals, architecture and risks |
| [Roadmap](roadmap.md) | What is built and what comes next |
| [Registry format](../registry/README.md) | SDK files, facts, and the validator rules |
| [Corrections](../CORRECTIONS.md) | How to ask for a registry fact to be corrected |

## A first scan

```sh
pipx install git+https://github.com/msr2604/mobile-sdklens   # `pipx install sdklens` once on PyPI
sdklens scan app.apk --format markdown -o report.md
```

Open `report.md`. It starts with the SDKs found and their evidence, then settings, the data the
app can reach, and the two reports. [examples/example-weather.md](examples/example-weather.md)
shows what to expect.
