# 🔧 The JSON output: a short guide

`sdklens scan app.apk` prints one JSON object. It holds everything the Markdown report shows,
and more. Use it for your own tools; the Markdown layout can change.

## The shape

```mermaid
flowchart TD
    R["scan result"] --> A["app<br/>id, version, platform"]
    R --> S["summary<br/>counts and next steps"]
    R --> F["findings[]<br/>one per SDK: evidence, confidence, ownership"]
    R --> ST["settings[]<br/>SDK settings and their values"]
    R --> DR["data_reach<br/>what the app can get to"]
    R --> REP["reports<br/>origin · kids"]
    R --> U["unmatched · unreadable<br/>what the scan could not name or read"]
    R --> RUN["run<br/>versions, registry hash, timing"]
```

| Key | What is inside | Reference |
|---|---|---|
| `schema_version` | A number. **Check it first** | [changes](reference/output-changes.md) |
| `app`, `summary`, `findings`, `settings`, `data_reach`, `unmatched`, `frameworks`, `source`, `comparison`, `run` | The scan itself | [every field](reference/output-fields.md) |
| `reports.origin` | Owner chains, statuses, stakes, questions | [the reports](reference/output-reports.md) |
| `reports.kids` | Ad and tracking SDKs and their settings | [the reports](reference/output-reports.md) |

The whole layout is also a JSON Schema file,
[`output.schema.json`](../src/sdklens/reports/scan/data/output.schema.json) (in the installed
package too). It is strict: it allows no keys it does not name, so the tests catch any change.
To check output from a newer sdklens against an older schema file, allow unknown keys.

SARIF output and exit codes: [reference](reference/sarif.md). SBOM: [CycloneDX](reference/cyclonedx.md). Many apps at once:
[batch](batch.md).

## Three rules you can rely on

1. **Fields are never renamed or removed inside a schema version.** New ones may be added, so
   ignore fields you do not know.
2. **A missing SDK is not a clean result.** Check `unreadable` and `run.status` (`complete` or
   `incomplete`) before you treat an empty `findings` list as "no SDKs".
3. **Strings are safe to print.** Control characters and direction marks from the app are
   written as `\uXXXX` escapes, and the output is always valid UTF-8.

## A small example

Which SDKs have an owner or parent in a listed country, and how sure is the scan?

```sh
sdklens scan app.apk | python3 -c "
import json, sys
doc = json.load(sys.stdin)
for sdk in doc['reports']['origin']['sdks']:
    if sdk['status'] in ('listed', 'review'):
        print(sdk['sdk_id'], sdk['status'], sdk['detection'])
"
```

`detection` is `found` or `possible`. A `possible` SDK may not be in the app at all:
see [How to read a report](read-a-report.md).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | The scan ran (also when parts were unreadable: see `run.status`) |
| 2 | Wrong usage: a bad option, an unknown report, a missing file |
| 3 | The input could not be read as an app |
