# 🧭 Design notes

Why sdklens is built the way it is. For how to use it, start at the [docs index](index.md).

## Goals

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

## Not goals

- Not legal advice. Reports present evidence for review. They never say "this app is breaking
  the law".
- Not traffic analysis. sdklens says what an SDK *can* reach, never what it *sends*. Run-time
  checks may come later as a separate module.
- Not malware detection or app security scanning.
- No App Store decryption. sdklens never breaks or bypasses FairPlay or any other protection.
- No hosted service and no public lists that name other people's apps. The project does not
  publish findings about specific third-party apps; accuracy results are reported per SDK and
  per signal, not per named app.

## Architecture

Strict modules with small, written-down interfaces. No module reaches into another's internals.

```mermaid
flowchart TB
    CLI["cli<br/>command line and config"] --> API["api<br/>scan() for Python callers"]
    API --> REP["reports<br/>origin · kids · scan · common"]
    REP --> CORE["core<br/>evidence · matcher · confidence · data reach"]
    PLAT["platforms<br/>android · ios"] --> CORE
    FW["frameworks<br/>flutter · react_native"] --> CORE
    IN["inputs<br/>binary · source"] --> CORE
    CORE --> REG[("registry<br/>schema · loader · validator · data")]
```

Arrows point from a module to what it may import. The test in `tests/test_architecture.py`
fails the build on any other import.

- Platforms and frameworks are two layers. A Flutter or React Native app is still an Android or
  iOS app on the outside. The platform module opens it; the framework module finds extra SDK
  signals inside the Dart or JavaScript code.
- Dependency direction: `cli → api → reports → core ← platforms/frameworks/inputs`; `registry` is used
  by `core` only. Platform modules never import each other. Framework modules use platform
  modules only through the core interface.
- Outside `core`, code imports only `sdklens.core` itself, never one of its files: the names in
  `src/sdklens/core/__init__.py` are the interface. Markdown escaping and the words every
  report shares are in `reports/common`.
- Each module has its own tests and could later move to its own package.
- Reading app containers reuses **readytoship** (Apache-2.0, pinned in `pyproject.toml`). Only `platforms/_rts.py` imports it; a test refuses imports anywhere else. Gaps are filled
  in sdklens or sent upstream as small changes. Known gaps: DEX reading (sdklens), manifest
  `<meta-data>`, framework `Info.plist`, Mach-O load commands and encryption info.

## Confidence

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
report.

## Risks and how they are handled

| Risk | Mitigation |
|---|---|
| A wrong ownership claim harms a company | Sourced, dated facts; percentages, not labels; corrections process |
| Readers treat findings as proof of data sharing | "Can reach", never "sends"; limits note in every report |
| Missed or wrong SDKs (R8, merged iOS code) | Several signals per SDK; confidence levels; published accuracy |
| Owner facts go stale after acquisitions | Retrieval dates, 12-month re-check, CI warning |
| Copyright and anti-circumvention rules | No decryption; no redistribution of other people's apps |
| Licence contamination of the registry | Copy nothing from share-alike or non-commercial datasets |
| Hostile app files | Size caps, guarded parsers, escaped output; sdklens never runs or builds what it scans |
| readytoship API changes before 1.0 | Pin the version; small upstream changes; contract tests |

## Ground rules

- Never upload other people's apps anywhere. Findings about a specific app go privately to its
  maintainers, never to public issues.
- Every legal or ownership claim in docs or data has a primary source. If none is found, leave
  it out.
