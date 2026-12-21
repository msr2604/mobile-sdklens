# Configuring sdklens

`sdklens scan` takes its options from three places. The first one that sets an option wins:

1. command-line flags;
2. a config file, `sdklens.toml`;
3. the defaults below.

The scan itself (reading the app, matching the registry) runs once, whichever reports are
chosen.

## Flags

| Flag | Values | Default | Meaning |
|---|---|---|---|
| `--reports` | `origin`, `kids`, comma-separated | both | Reports to add after the scan summary |
| `--format` | `json`, `markdown`, `sarif`, `cyclonedx`, comma-separated | `json` | Output format(s). Several formats need `-o` |
| `-o`, `--output` | a path | standard output | With one format, the file to write. With several, sdklens writes one file per format, replacing the suffix: `-o out` gives `out.json`, `out.md`, `out.sarif`, `out.cdx.json` |
| `--full` | (a flag) | off | Markdown only: the full report, with every fact's source, the evidence for each SDK and the rule text. The default is a short report |
| `-q`, `--quiet` | (a flag) | off | Do not print the short summary after writing report files |
| `--min-confidence` | `low`, `medium`, `high` | `low` (show all) | Leave out SDKs found with a lower confidence. The JSON still says how many were left out (`display.hidden_findings`), the Kids line says how many are hidden instead of "none found", and sdklens warns on standard error when every SDK is hidden. `high` needs two independent sources (an app plus `--source`, or some iOS apps): **a scan of an Android app alone is `medium` at most, so `high` hides every SDK it finds** |
| `--country-lists` | `doj`, `padfa` (or the list ids in the registry's `countries.toml`), comma-separated | both | Country lists the `origin` report applies |
| `--us-lists` | `entity_list`, `fcc`, `sdn`, `non_sdn`, `1260h` (or the list ids in the registry's `us_lists.toml`), comma-separated; `""` for none | all | US government lists that name companies (Commerce Entity List, FCC Covered List, OFAC SDN List, OFAC non-SDN lists, Defense Department Section 1260H list) that the `origin` report checks, apart from the country lists ([US lists](us-lists.md)) |
| `--registry` | a folder | the registry built into sdklens | Another registry folder to use instead |
| `--config` | a path | see below | The config file to read |
| `--source` | a folder | none | The app's project folder: read its dependency files and compare them with the app ([source.md](source.md)). Without an app, the scan is of the source alone. A project folder given as the scan path (build files, no APKs) is read the same way |
| `--gradle-deps` | a file | none | A saved `./gradlew :app:dependencies` report: the exact Gradle dependency tree ([source.md](source.md)) |

## The config file

Without `--config`, sdklens reads `sdklens.toml` from the current folder only. It never reads a
config file next to the app or project being scanned, so a folder you scan cannot change how
it is scanned. When a config file is used, sdklens says so on standard error
(`using config sdklens.toml (found in the current folder)`, and `config sets source = ...` for
each path it sets), and the JSON and SARIF record its path and SHA-256 (`run.config_path`,
`run.config_sha256`).

A small file that works as it is:

```toml
# sdklens.toml
reports = ["origin", "kids"]      # or ["origin"], ["kids"], []
formats = ["markdown"]            # json, markdown, sarif, cyclonedx
min_confidence = "low"            # low (default: shows everything), medium, high
```

More keys, all optional. The three paths must point at things that exist:

```toml
country_lists = ["doj", "padfa"]  # doj, padfa, or list ids from the registry's countries.toml
us_lists = ["entity_list", "fcc", "sdn", "non_sdn", "1260h"]  # the default: all; [] for none
registry = "../my-registry"       # another registry folder; relative to this file's folder
source = "../my-app"              # the project folder; relative to this file's folder
gradle_deps = "deps.txt"          # a saved `gradlew :app:dependencies` report
```

Every key is optional. Lists may also be written as one comma-separated string
(`reports = "origin,kids"`).

## Errors

sdklens exits with code 2 and says what is wrong when:

- the config file is not valid TOML, has a key not listed above, or a value of the wrong type;
- a report, format, confidence level, country list or US list is not one sdklens knows;
- `--config` names a file that does not exist, or the registry path has no valid registry;
- several formats are asked for without `-o`.

## Adding a report

A report is a module under `src/sdklens/reports/<name>/` that imports only `sdklens.core`. It
has a `name` and a `build(result, context)` method that returns a `ReportOutput` (a JSON object,
Markdown lines, SARIF rules and results; see `src/sdklens/core/reporting.py`). Register it in
`reports()` in `src/sdklens/api.py`. The core does not change.
