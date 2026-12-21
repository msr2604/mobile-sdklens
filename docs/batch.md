# 📦 Scan many apps: `sdklens batch`

```sh
sdklens batch apps/ --out results/
```

```mermaid
flowchart LR
    A["📁 A folder of apps<br/>or a list file"] --> B["sdklens batch<br/>one process per app"]
    B --> C["apps/&lt;name&gt;.json<br/>one full result per app"]
    B --> D["findings.csv · findings.jsonl<br/>one row per app and SDK"]
    B --> E["apps.csv · errors.jsonl · batch.json · summary.md"]
```

## What goes in

- **A folder:** every `.apk`, `.aab`, `.ipa` and `.app` in it. A sub-folder of split APKs counts
  as one app.
- **A list file:** one app per line. For split APKs, put the paths on one line, separated by
  tabs.

## What comes out

| File | What is inside |
|---|---|
| `apps/<name>.json` | The full scan result for one app, same as `sdklens scan` |
| `findings.csv`, `findings.jsonl` | One row per app and SDK: `app`, `input`, `sha256`, `app_id`, `platform`, `sdk_id`, `sdk_name`, `category`, `version`, `confidence`, `set_up_only`, `independent_sources`, `signal_kinds`, `countries`, `detection`, `owners`, `ultimate_parents`, `origin_status`, `us_lists`, `kids_settings` (`key=status` pairs) |
| `apps.csv` | One row per app: `app_version`, `registry_version`, `status`, `findings`, `unreadable`, `exit_code`, `duration_seconds`, `peak_rss_bytes` |
| `errors.jsonl` | Apps that failed, and why |
| `batch.json` | Tool version, registry version and hash, the options used, and totals |
| `summary.md` | One page: apps scanned and failed, the most common SDKs, how many apps have a listed-country SDK, one to review, or an owner not recorded |

An app's `status` is `complete`, `incomplete` (some parts were unreadable), `error` or
`timeout`. A failed app is never counted as "no SDKs".

## Options

| Option | Default | What it does |
|---|---|---|
| `--out DIR` | (needed) | Where results go |
| `--jobs N` | 1 | Apps scanned at the same time. Each uses one CPU and up to a few hundred MB |
| `--timeout S` | 600 | Seconds one app may take |
| `--max-memory MIB` | none | Memory limit per scan (Linux) |
| `--resume` | off | Skip apps already done; retry failures |

## Good to know

- **Exit code:** 0 when every app was scanned, 3 when at least one failed, 2 for a usage error.
- **Spreadsheets:** cells that start with `=`, `+`, `-` or `@` get a leading `'` in the CSV
  files, so they are not run as formulas. The JSON Lines file keeps the raw values.
- **Repeatable:** `batch.json` records what you need to cite. See
  [For researchers](for-researchers.md).
