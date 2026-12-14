# 🤝 Contributing to sdklens

Thank you for helping! There are four common kinds of contribution:

| You want to | Start here |
|---|---|
| Report a bug or a crash | [Bug report](https://github.com/msr2604/mobile-sdklens/issues/new?template=bug.yml) |
| Report an SDK that was missed, or found by mistake | [Detection problem](https://github.com/msr2604/mobile-sdklens/issues/new?template=detection.yml) |
| Correct a registry fact (owner, parent, country, setting) | [Registry correction](https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml), or privately: [CORRECTIONS.md](CORRECTIONS.md) |
| Report a security problem | Privately, never in a public issue: [SECURITY.md](SECURITY.md) |

Please do not attach other people's apps to issues or pull requests, and do not post findings
that name a third-party app. Describe the problem with a synthetic example, a package name, or
the relevant lines of output instead.

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

You need Python 3.12 or newer and git.

```sh
git clone https://github.com/msr2604/mobile-sdklens
cd mobile-sdklens
python -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Checks

CI runs these on every push and pull request. Run them before you open a pull request:

```sh
ruff check src tests && ruff format --check src tests   # lint and format
mypy src tests                                          # strict types
pytest                                                  # tests, including the boundary test
sdklens registry validate                               # the registry
```

Tests never use real apps. `tests/helpers.py` (DEX, manifests, APKs, App Bundles),
`tests/ios_helpers.py` and `tests/framework_helpers.py` build tiny synthetic files in memory.
Add a test with every change in behaviour; for a parser change, add one for malformed input too.

## Architecture

sdklens is split into modules with small interfaces. `tests/test_architecture.py` reads every
import and fails the build if a module reaches where it should not:

```mermaid
flowchart LR
    cli --> reports & platforms & frameworks & inputs & core
    reports --> core
    platforms --> core
    frameworks --> core
    inputs --> core
    core --> registry
```

Platforms never import each other, frameworks never import platforms, and `registry` imports
nothing else in sdklens.

- `platforms/` (android, ios) open an app and turn its files into signals.
- `frameworks/` (flutter, react_native, hybrid) find extra signals inside a platform app,
  through the read-only file access in `core/framework.py`.
- `inputs/` reads source (lock files, build files) into the same signals.
- `core/` holds the evidence model, the matcher, confidence and data reach.
- `reports/` (origin, kids, scan) turn a scan result into JSON, Markdown and SARIF.
- `registry` (code in `src/sdklens/registry/`, data in `src/sdklens/registry/data/`) loads and validates the data.

If a change needs a new import across a boundary, add an interface in `core` instead, or
explain in the pull request why the boundary should move.

Parsers read untrusted files. Keep them guarded: check every offset and length, cap sizes and
counts, and fail closed with a clear "unreadable" note rather than guessing. Never execute,
import or build anything from a scanned app or project.

## Adding an SDK

An SDK is one file, `src/sdklens/registry/data/sdks/<id>.toml`. The format and every field are described in
[registry/README.md](registry/README.md).

1. Copy an existing file of the same category and change it.
2. Add **signals**. Each signal must be specific to this SDK:
   - Package prefixes and class prefixes should be the SDK's own namespace, not a shared one
     (`com.google.android.gms` is shared; `com.google.android.gms.ads` is not).
   - Check each signal against the vendor's published artifact (the Maven AAR, the CocoaPods
     framework, the npm or pub package), and give the link in the pull request.
   - If one SDK's package sits inside another's, give the inner library its own entry.
   - Add `lockfile_names` for every package manager the vendor publishes to.
3. Add **settings** only from the vendor's own documentation, with `doc_url` pointing at the
   page that defines the key and its values.
4. Add **ownership facts** (below), or `owner_unknown = true` if you have none yet.
5. Add a test that builds a synthetic app with the new signals and checks the finding and its
   confidence. Run `sdklens registry validate`.

## Adding or changing ownership facts

Ownership facts can harm a company if they are wrong, so they have the strictest rules.

**Sources.**

- Use a primary source: an official filing (company registry, SEC, stock exchange), an LEI
  record (GLEIF), a government publication, or the company's own terms or privacy policy.
- News and other secondary sources may support a fact (`source_type = "news"` or `"other"`,
  `confidence = "low"`) but never decide a country or a parent on their own.
- Do not copy data from share-alike or non-commercial datasets (for example Exodus, Ghostery
  TrackerDB, DuckDuckGo Tracker Radar, OpenCorporates). You may use them to find a primary
  source, then cite that source.
- Give the `retrieved` date you actually read the source.

**Statements.**

- One checkable sentence per fact that says what the source says: "GLEIF lists X as the
  ultimate parent of Y", "registered in Delaware per its LEI record".
- No labels, motives, characterisations or allegations ("spyware", "state-controlled",
  "risky"). A registered address is not proof of control.
- Quote at most one short sentence from a source.
- Name natural persons only as an official filing names them, and never give their home
  address or other personal data.
- Percentages only where a source states them, and say what they are (equity or votes).
- When sources disagree, keep both facts and link them with `conflicts_with`.

**Confidence.**

| Level | When |
|---|---|
| high | An official filing or registry (for example GLEIF), read within the last 12 months |
| medium | The company's own site, terms or policy |
| low | News or another secondary source |

**Review.**

- Every fact change needs one maintainer review that checks the source link supports the
  statement word for word.
- A fact needs **two** reviewers when it names a country on a country list in
  `src/sdklens/registry/data/countries.toml` (today CN, HK, MO, RU, IR, KP, CU, VE) or when it is marked
  `confidence = "high"` and changes an owner, parent or country. Until the project has two
  maintainers, such a change instead stays open as a pull request for at least 7 days before
  it is merged, and the pull request says so.
- The reviewer opens the source; a link that cannot be opened is not a source.

## Corrections

Anyone, including the SDK's vendor, can ask for a fact to be corrected, publicly through the
issue form or privately. The process and response times are in [CORRECTIONS.md](CORRECTIONS.md).
Maintainers reply with the sources they checked and change the fact if the sources support it.

## Commits and pull requests

- Keep a pull request to one topic: a feature, a fix, or one SDK.
- Write commit subjects in the imperative, under about 70 characters ("Add Braze signals for
  iOS", "Fix DEX string offset check"). Explain the why in the body when it is not obvious.
- Sign off your commits (`git commit -s`) to certify the
  [Developer Certificate of Origin](https://developercertificate.org/).
  A CI check fails any commit without it; `git rebase --signoff` fixes earlier ones.
- Contributions to code are under Apache-2.0; contributions to the registry data (`src/sdklens/registry/data/`) are under
  CC-BY-4.0 ([LICENSE-DATA](LICENSE-DATA)).
- **Registry data terms.** By sending registry data you confirm that: you wrote each statement
  yourself from the source it cites; you did not copy it from a share-alike, non-commercial or
  paid dataset; and you may license it under CC-BY-4.0. Maintainers may edit, merge or remove
  any fact, for example when a source changes or a correction comes in.
- Forks that others install should use another name: see [TRADEMARKS.md](TRADEMARKS.md).
- Add a line to the `Unreleased` section of [CHANGELOG.md](CHANGELOG.md) for anything a user
  would notice.
- Fill in the pull request template. For registry changes, include every source link.
