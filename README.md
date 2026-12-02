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
- the SDK registry format, a validator, and the first SDKs (detection signals and settings;
  ownership facts are not added yet).

```
python -m pip install -e ".[dev]"
sdklens scan app.apk                       # JSON
sdklens scan base.apk split_config.arm64_v8a.apk --format markdown
sdklens scan app.aab -o result.json
sdklens registry validate
```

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
