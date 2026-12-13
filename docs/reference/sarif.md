# SARIF output and exit codes

What `--format sarif` writes, and what each exit code means.

## SARIF

`--format sarif` prints a SARIF 2.1.0 log with one run. Rules and results come from the reports
chosen; every result's location is the scanned file (its path relative to the current folder,
or its name, as a relative URI with spaces, `#`, `%` and non-ASCII characters
percent-encoded). Results are emitted only where there is something to review; an SDK whose
recorded countries are on no chosen list, or that is merely listed by the kids report, gets no
result. Levels are `note` or `warning`, never `error`. Few or no results do not show that an
app has no third-party SDKs: when parts could not be read, SDKs were hidden by
`--min-confidence`, or the scan made notes, one `sdklens/scan/coverage` result says so.

| Rule id (stable) | Name | Level | One result per |
|---|---|---|---|
| `sdklens/origin/country-list-match` | `CountryListMatchInOwnershipRecord` | note | SDK with status `listed` |
| `sdklens/origin/country-list-review` | `ListedCountryInRecordsNeedsReview` | note | SDK with status `review` (properties add `lists` and `reasons`). Added in version 5 |
| `sdklens/origin/sources-disagree` | `OwnershipSourcesDisagree` | note | SDK whose ownership sources disagree |
| `sdklens/origin/owner-not-recorded` | `OwnerNotRecorded` | note | SDK with no owner, or no owner country, recorded |
| `sdklens/origin/us-government-list` | `CompanyInOwnershipRecordOnUsGovernmentList` | note | SDK with a company in its records linked to an entry on a chosen US government list (properties add `us_lists` and `entries`). Added in version 3 |
| `sdklens/kids/setting-differs` | `KidsSettingNotAtDocumentedValue` | warning for a child-directed setting; note for a general data-collection switch (since version 5) and for a `set_up_only` SDK (since version 4) | setting found with a value other than the more protective one the vendor documents (the message gives its `purpose`) |
| `sdklens/kids/setting-not-found` | `KidsSettingNotFound` | note | setting not found in the build |
| `sdklens/scan/coverage` | `ScanCoverage` | note | scan, at most one: what it could not read or did not show (properties: `incomplete`, `unreadable`, `hidden_below_min_confidence`, `notes`). Added in version 5 |

Each rule has `shortDescription`, `fullDescription`, `help` and `helpUri`. Each result has
`partialFingerprints` (`sdklens/v1`: a SHA-256 of the rule id, SDK id and setting key, stable
across runs) and `properties`: `report`, `sdk_id`, `confidence`, `set_up_only` (added in version 4; the message
then says the app is set up for the SDK) (and `setting` and `status` for
settings, `lists` for a list match). `runs[0].tool.driver` has `version`, `semanticVersion` and
`informationUri`; `runs[0].properties` has `app_id`, `limits` and `run` (the run manifest).

## Exit codes

`sdklens scan`:

| Code | Meaning |
|---|---|
| 0 | The scan ran (whether or not SDKs were found) |
| 2 | Usage error: bad arguments or config file (docs/configuration.md), a file that does not exist, an input kind sdklens does not read yet, or a registry with errors |
| 3 | The app could not be read (not a zip, no manifest or Info.plist, corrupt manifest, too large, no permission) |

`sdklens registry validate`: 0 when the registry has no errors (warnings allowed), 1 when it
has errors.

`sdklens batch LISTFILE|DIR --out DIR`: 0 when every app was scanned, 2 for a usage error (no
apps found, an unreadable list), 3 when at least one app failed (see `errors.jsonl`). Each app's
JSON in `apps/` is this document; `findings.csv` and `findings.jsonl` have one row per (app,
SDK): `app`, `input`, `sha256`, `app_id`, `platform`, `sdk_id`, `sdk_name`, `category`,
`version`, `confidence`, `set_up_only`, `independent_sources` (a count), `signal_kinds`, `countries` (from
`findings[].ownership.countries`); `apps.csv` has `app`, `input`, `sha256`, `app_id`,
`platform`, `status`, `findings`, `unreadable`, `exit_code`, `duration_seconds`,
`peak_rss_bytes`.

A part of the app that cannot be read (for example one malformed DEX file, or an iOS binary
encrypted by the App Store) does not stop the scan: it is listed in `unreadable` and the exit
code stays 0. The Markdown output lists these right after the summary.
