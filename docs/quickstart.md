# 🚀 Quickstart (60 seconds)

You need Python 3.12 or newer and one app file: an `.apk`, `.aab` or `.ipa`.

## 1. Install

There is no release on PyPI yet, so install from this repository:

```sh
python3 -m pip install git+https://github.com/msr2604/mobile-sdklens
```

## 2. Scan

```sh
sdklens scan app.apk --format markdown -o report.md
```

You should see a few lines like these:

```text
sdklens: com.example.weather (android): 3 SDK(s) found
sdklens: Owner countries: 1 SDK(s) with a country on a chosen list (JPush (Jiguang push SDK)); 0 to review; 1 owner or parent not recorded
sdklens: Kids: 1 setting(s) differ from the more protective value in the vendor's docs
sdklens: Evidence for review, not legal advice. SDKs not in the registry are not listed.
sdklens: Report written: report.md
```

## 3. Read the report

Open `report.md`. The first block, **In short**, names every SDK that was found.
[How to read a report](read-a-report.md) explains each line.

## What next?

| I want to… | Do this |
|---|---|
| See every fact and its source | Add `--full` |
| Feed the result to a tool | Leave out `--format`: you get JSON ([guide](output-schema.md)) |
| Run it on every build | [GitHub Action](github-action.md) |
| Scan many apps | [`sdklens batch`](batch.md) |
| Check my source too | Add `--source path/to/project` ([source](source.md)) |

🔒 Nothing leaves your machine. sdklens never runs, uploads or decrypts an app.
