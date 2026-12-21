# 🔍 How sdklens works

> **In short:** sdklens opens an app's files, collects *signals* (class names, manifest entries,
> frameworks, lock-file entries), matches them against an open registry of SDKs, and writes a
> report. It never runs the app, never builds a project and never uploads anything.

## The pipeline

```mermaid
flowchart TB
    subgraph IN["1 · Inputs"]
        APK["🤖 APK / AAB / split APKs"]
        IPA["🍎 IPA / .app"]
        SRC["📄 Project lock files"]
    end
    subgraph EX["2 · Extract signals"]
        P["Platform readers<br/>DEX · manifest · Mach-O · Info.plist"]
        FW["Framework readers<br/>Flutter · React Native"]
        LK["Lock-file readers<br/>Gradle · CocoaPods · SPM · pub · npm"]
    end
    subgraph CORE["3 · Core"]
        MA["Matcher"] --> CO["Confidence<br/>(count independent sources)"]
        CO --> DR["Data reach<br/>(permissions, APIs)"]
    end
    REG[("📚 Registry<br/>254 SDKs · sourced facts")]
    subgraph OUT["4 · Reports"]
        SC["Scan summary"]
        OR["🌍 origin"]
        KI["🧒 kids"]
    end
    APK --> P
    IPA --> P
    P --> FW
    SRC --> LK
    P & FW & LK --> MA
    REG --> MA
    DR --> SC & OR & KI
    SC & OR & KI --> FMT["JSON · Markdown · SARIF"]
```

## One scan, step by step

```mermaid
sequenceDiagram
    actor U as You (or CI)
    participant C as sdklens CLI
    participant R as Platform reader
    participant G as Registry
    participant P as Reports
    U->>C: sdklens scan app.apk
    C->>R: open the app (in memory, size-capped)
    R-->>C: signals + parts it could not read
    C->>G: match signals to SDKs
    G-->>C: findings + owner facts with sources
    C->>P: build origin and kids reports
    P-->>U: report (JSON / Markdown / SARIF)
    Note over U,P: Nothing leaves your machine
```

## What it reads

Detection was measured on 177 synthetic APKs (54 SDKs, with and without R8) and 31 F-Droid
apps: see [accuracy.md](accuracy.md).

| Input | What sdklens reads | Coverage |
|---|---|---|
| Android APK, split APKs, App Bundle | DEX class names, manifest components and `<meta-data>`, permissions, `<queries>`, native libraries, library version files | Good. Code renamed by R8/ProGuard can be missed |
| iOS `.ipa` / `.app` (your own build) | Embedded frameworks and their `Info.plist`, privacy manifests, Objective-C class names, linked libraries, entitlements, usage descriptions, and the app's Info.plist clues (setup keys, URL schemes, SKAdNetwork IDs) and privacy-manifest tracking domains | Good for unencrypted builds |
| iOS App Store build you have the right to analyse | Same, but the encrypted main binary is skipped and reported as unreadable. Info.plist clues still show which SDKs the app is *set up for* (low confidence) | Partial. sdklens never decrypts |
| Flutter (inside Android or iOS) | `package:` URIs in the Dart snapshot, the generated plugin registrant, plugin frameworks; when the snapshot hides them (`--obfuscate`, App Store encryption), the license notices (`NOTICES.Z`) | Good. The notices also list dev and other-platform packages |
| React Native (inside Android or iOS) | Module paths in plain JS bundles; the string table of Hermes bytecode (versions 59 to 100) | Basic. Release bundles keep few module paths |
| Project source (no build) | `gradle.lockfile`, a saved Gradle dependency tree, version catalogs, `Podfile.lock`, `Package.resolved`, `Cartfile.resolved`, `pubspec.lock`, npm/yarn/pnpm lock files; some settings made in code | Good for lock files; build files are best effort. Nothing is built or run |

With an app and its source together, sdklens reports what is in one but not the other
([source.md](source.md)).

## Confidence

Two separate scales, both printed in every report:

| | Detection confidence | Fact confidence |
|---|---|---|
| **Answers** | Is this SDK really in the app? | How strong is the source of an owner fact? |
| **high** | Strong evidence from **two** independent sources (for example the app's code and its lock file) | An official filing or registry such as GLEIF |
| **medium** | Strong evidence from **one** source (an Android binary alone is medium at most) | The company's own site, terms or policy |
| **low** | Weak hints only; shown as *possible*, never "found" | News or another secondary source; never decides a country |

Details: [FAQ: how does confidence work?](faq.md#how-does-confidence-work)

## Reports

Two reports follow the scan summary. Pick them with `--reports origin,kids` (default: both).

- **origin**: the owner, parent chain and countries of each SDK, as the sources state them, and
  whether the DOJ list (28 CFR 202.601) or the PADFA list names those countries. When the
  sources disagree, or a listed country is recorded but the owner is not confirmed, the status
  is *review* rather than a yes or no. It explains the
  DOJ data thresholds in plain words but never says whether one is met. In a separate section,
  it shows which companies in an SDK's records appear on the Commerce Entity List, the FCC
  Covered List or OFAC's sanctions lists, only through hand-written links with sources, never
  by matching names (`--us-lists`; see [US government lists](us-lists.md)).
- **kids**: ad, analytics, attribution and tracking SDKs; their known settings (at the more
  protective value the vendor documents, a different value, not found, set in code), with
  child-directed or COPPA settings told apart from general data-collection switches; SDKs with
  no documented settings; the platform age-signal APIs; and the data the app can reach that
  matters for children. It does not decide whether an app is directed to children.

## Output formats

| Format | Use | Flag |
|---|---|---|
| JSON | Tools and pipelines; versioned schema ([output-schema.md](output-schema.md)) | `--format json` (default) |
| Markdown | People | `--format markdown` |
| SARIF 2.1.0 | GitHub code scanning and other SARIF viewers | `--format sarif` |
| CycloneDX 1.6 | An SBOM for supply-chain and vendor reviews: the app and its SHA-256, each SDK with its owner and country ([details](reference/cyclonedx.md)) | `--format cyclonedx` |

`sdklens diff old.json new.json` compares two scans; `sdklens registry show <sdk>` prints one
SDK's facts.

Options can also live in a `sdklens.toml` file ([configuration.md](configuration.md)).
Exit codes: `0` scan ran, `1` registry errors, `2` usage error, `3` the app could not be read.
