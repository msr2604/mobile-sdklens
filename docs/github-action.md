# ⚙️ Using sdklens in CI

> **In short:** add one step after your build. sdklens scans the app, uploads SARIF to GitHub
> code scanning, and writes a short job summary. It can fail the job if you ask it to.

```mermaid
sequenceDiagram
    participant W as Your workflow
    participant B as Build step
    participant S as sdklens action
    participant C as GitHub code scanning
    W->>B: build the app
    B-->>W: app-release.apk
    W->>S: path = app-release.apk
    S->>S: scan the file (no network, no config from the pull request)
    S->>C: upload sdklens.sarif
    S-->>W: job summary + outputs (sarif-file, results)
    alt fail-on is note or warning, and a result is at that level
        S-->>W: the step fails
    else fail-on is none (the default)
        S-->>W: the step passes
    end
```

## GitHub Action

The action at the root of this repository installs sdklens, scans one app or project, writes
SARIF, and uploads it to GitHub code scanning. Results then appear under the repository's
**Security > Code scanning** tab and on pull requests.

```yaml
name: sdklens

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  scan:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write      # upload SARIF
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      # ... build your app here, for example:
      # - run: ./gradlew assembleRelease
      - uses: msr2604/mobile-sdklens@<commit-sha>   # no release tag yet: use a full commit SHA
        with:
          path: app/build/outputs/apk/release/app-release.apk
```

By default the action installs sdklens from its own checkout, so the version you pin in `uses:`
is the version that runs; sdklens itself is not fetched from PyPI. Its one dependency
(`readytoship`) and the build tool (`setuptools`) are fetched from PyPI at the newest versions
that `pyproject.toml` allows, so a pinned action does not pin those. Pin the action to a commit
SHA so a new release never changes your results without a pull request.

### Inputs

| Input | Default | Meaning |
|---|---|---|
| `path` | (required) | The app or project to scan: `.apk`, `.aab`, `.ipa`, `.app` folder, or a project folder (lock files only) |
| `reports` | `origin,kids` | Reports to add, comma-separated. Empty for none |
| `min-confidence` | `low` | Leave out SDKs found with a lower confidence: `low`, `medium`, `high`. `high` needs two independent sources (an app plus its project folder); **a scan of an Android app alone is `medium` at most, so `high` gives an empty SARIF for every APK** |
| `config` | empty | A `sdklens.toml` config file to use, relative to the workspace ([configuration.md](configuration.md)). Empty: no config file is read, and a `sdklens.toml` in the workspace is ignored (see the notes) |
| `fail-on` | `none` | Fail the step when the SARIF has a result at this level or above: `none` never fails, `warning` fails on warnings, `note` fails on any result |
| `fail-on-incomplete` | `false` | Fail the step when the scan is incomplete: a part of the app could not be read (a binary encrypted by the App Store, a missing split) |
| `upload` | `true` | Upload the SARIF to code scanning. Set to `false` if code scanning is not available for the repository, and keep the file as an artifact instead |
| `sarif-file` | `sdklens.sarif` | Where to write the SARIF file |
| `python-version` | `3.13` | Python used to run sdklens (3.12 or newer) |
| `install` | empty | What to `pip install`. Empty: sdklens from the action's own checkout (the version in `uses:`). Or a package spec, such as `sdklens==0.1.0` once it is on PyPI |

### Outputs

| Output | Meaning |
|---|---|
| `sarif-file` | Path of the SARIF file |
| `results` | Number of results in it, not counting the coverage note |

### Notes

- sdklens marks results as `note` or `warning`, never `error`: findings are evidence for review.
  With `fail-on: none` the step only fails if sdklens itself fails (exit code 2 or 3).
- The only `warning` today is a child-directed setting read in the build with a value other
  than the more protective one the vendor documents. Country-list and US-list results are
  notes, so `fail-on: warning` does not fail on them; use `fail-on: note` for that.
- Few or no results do not show that an app has no third-party SDKs. When a part of the app
  could not be read, SDKs were hidden by `min-confidence`, or the scan made notes, the SARIF
  has one coverage note (`sdklens/scan/coverage`). The step prints it as a notice and writes
  it to the job summary. It never counts for `fail-on`; use `fail-on-incomplete` to fail on
  an incomplete scan.
- Code scanning on private repositories needs GitHub Advanced Security. Without it, use
  `upload: false` and save the SARIF with `actions/upload-artifact`.
- SARIF locations point at the scanned file. If that file is a build output, it is not in the
  repository, and code scanning shows the result without a line in the source.
- The action does not read a `sdklens.toml` from the workspace on its own. On a pull request
  the workspace holds the pull request's files, and a config file can swap the registry for a
  trimmed copy or point sdklens at other files, so a pull request could empty its own results.
  To use a config file, name it with the `config` input; the action's other inputs win over
  it. A file inside the checkout can still be changed by a pull request: review changes to
  it like changes to the workflow, or keep it outside the checkout.
- With `fail-on`, the step prints each result as a GitHub annotation. Line breaks, `%` and
  `::` in that text are removed or escaped first, so no text from a result can act as a
  workflow command.

## Other CI systems

sdklens is a plain command-line tool. In any CI:

```sh
python -m pip install sdklens            # after the first release; until then, from a clone: pip install .
sdklens scan path/to/app.apk --format json,markdown,sarif -o sdklens
# writes sdklens.json, sdklens.md and sdklens.sarif
```

GitLab, for example, can show the Markdown as a job artifact and keep the JSON for later
comparison. Exit codes are `0` (scan ran), `1` (registry errors), `2` (usage error) and `3` (the
app could not be read).
