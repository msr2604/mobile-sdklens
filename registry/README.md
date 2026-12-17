# 📚 The sdklens registry

> **In short:** one TOML file per SDK says how to spot it, which settings matter and who owns
> it. Every ownership fact is one checkable sentence with a source link, a source type, the day
> it was read and a confidence level. A validator in CI enforces the rules below.

```mermaid
flowchart LR
    SRC["🔗 Primary source<br/>filing · GLEIF · vendor terms"] --> F["📝 Fact<br/>one sentence + source + date"]
    F --> V{"✅ Validator<br/>(CI)"}
    V -->|ok| R["📚 Registry release"]
    R --> REP["📄 Every report prints<br/>the fact with its source"]
    REP -.wrong or stale?.-> C["✉️ Corrections"]
    C -.-> SRC
```

The registry is data, not code. It tells sdklens how to spot each SDK in an app, which settings
matter, who owns it, and where it can send data. Every ownership fact has a source link and the
date it was read.

## Where the files are

The data ships inside the Python package, so a checkout and an installed copy read the same
files:

```
src/sdklens/registry/data/
  registry.toml       # version, build date, validator allow-lists
  countries.toml      # countries, and the legal lists that name some of them
  us_lists.toml       # US government lists that name companies, and reviewed links to them
  sdks/<id>.toml      # one file per SDK
```

## The pages

| Page | What it covers |
|---|---|
| [An SDK file](sdk-file.md) | Every key in `sdks/<id>.toml`, the validator's rules, fact confidence |
| [How we state ownership](ownership-rules.md) | The rules every fact follows, and how facts are reviewed |
| [Country and US lists](lists.md) | `countries.toml` and `us_lists.toml` |
| [Corrections](../CORRECTIONS.md) | How to report a wrong or old fact |
| [Contributing](../CONTRIBUTING.md) | How to add an SDK or a fact |

## Five rules in short

1. **One fact, one sentence, one source.** Anyone can open the link and check it.
2. **Facts, not labels.** We never call a company "risky" or "state-controlled".
3. **Every fact has a date.** Old owners stay on file, marked as history.
4. **When sources disagree, we show both.**
5. **News is "reported, not confirmed".** It never sets a status.

## Versions

`registry.toml` holds a version (the date of the data, `YYYY.MM.DD`) and the day it was built.
Every report prints the version with a hash of the data, so a result can be traced to the exact registry it used.

## Check the registry

```sh
sdklens registry validate
```

CI runs this on every change.

> ⚠️ One person gathered these facts, with the help of AI research tools. No second person has
> checked them yet. See [Review](ownership-rules.md#review).
