# mobile-sdklens

`sdklens` finds the third-party SDKs inside a mobile app and shows, for each one,
who owns it, where it comes from, what data it can reach, and how it is set up.

It reads your own Android and iOS builds on your own machine or in CI. Nothing is uploaded.

## Status

Phase 0 (foundations). What exists today:

- the module layout and an automatic test that keeps module boundaries in place;
- the evidence model (signals, findings, confidence levels);
- the SDK registry format, a validator, and the first 10 SDKs (detection signals only;
  ownership facts are not added yet).

Scanning apps is not built yet: `sdklens scan` says so and exits with 2.

```
python -m pip install -e ".[dev]"
sdklens --version
sdklens registry validate
```

See [REQUIREMENTS.md](REQUIREMENTS.md) for what sdklens is for, [PLAN.md](PLAN.md) for the
order of work, and [registry/README.md](registry/README.md) for the registry format.

## Limits

- Static analysis only: sdklens reads the app's files and never runs the app.
- It shows that an SDK is present and what it *can* reach, not what it actually sends.
- Reports are evidence for review, not legal advice.

## License

Code: Apache-2.0 (see [LICENSE](LICENSE) and [NOTICE](NOTICE)). The licence for the registry
data is still to be decided.
