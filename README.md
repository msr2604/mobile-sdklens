# mobile-sdklens

`sdklens` finds the third-party SDKs inside a mobile app and shows, for each one,
who owns it, where it comes from, what data it can reach, and how it is set up.

It reads your own Android and iOS builds on your own machine or in CI. Nothing is uploaded.

## Status

Phase 1 (Android). What exists today:

- `sdklens scan` for Android: an APK, a base APK with its split APKs (several files or one
  folder), or an App Bundle (`.aab`);
- signals from DEX class names, the manifest (components, `<meta-data>`, permissions,
  `<queries>`), native libraries, and library version files;
- matching against the registry, with a confidence level and the evidence for every finding;
- data reach from permissions, and SDK settings found in the manifest;
- JSON output with a versioned schema ([docs/output-schema.md](docs/output-schema.md)) and
  Markdown output;
- the `origin` and `kids` reports, SARIF output, and a `sdklens.toml` config file;
- the SDK registry format, a validator, and the first SDKs (detection signals and settings;
  ownership facts are not added yet).

```
python -m pip install -e ".[dev]"
sdklens scan app.apk                       # JSON, with both reports
sdklens scan app.ipa --format markdown     # for people to read
sdklens scan app.aab --reports origin      # only the origin report
sdklens scan app.apk --format sarif -o sdklens.sarif   # for code-scanning tools
sdklens scan app.apk --min-confidence medium
sdklens registry validate
```

Two reports follow the scan summary:

- `origin`: who owns each SDK (owner, parents, percentages, control by shares or by contracts),
  the countries named for them with sources, and whether the DOJ 28 CFR 202.601 list or the
  PADFA list names those countries. It also explains the DOJ rule's data thresholds in plain
  words. Evidence for review, not legal advice.
- `kids`: ad, analytics, attribution and tracking SDKs, their child-safety settings (safe,
  not safe, not found, set in code), the age-signal APIs, and the data that matters for
  children. It does not decide whether an app is for children.

Options can also live in a `sdklens.toml` file; see [docs/configuration.md](docs/configuration.md).

Exit codes: 0 when the scan ran, 2 for a usage error, 3 when the app cannot be read.

See [REQUIREMENTS.md](REQUIREMENTS.md) for what sdklens is for, [PLAN.md](PLAN.md) for the
order of work, and [registry/README.md](registry/README.md) for the registry format.

## Limits

- Static analysis only: sdklens reads the app's files and never runs the app.
- It shows that an SDK is present and what it *can* reach, not what it actually sends.
- Reports are evidence for review, not legal advice.

## License

Code: Apache-2.0 (see [LICENSE](LICENSE) and [NOTICE](NOTICE)). The licence for the registry
data is still to be decided.
