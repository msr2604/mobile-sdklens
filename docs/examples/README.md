# Example reports

These files show what sdklens produces. They come from a **synthetic** test app, not a real one:
a 1 KB APK named `com.example.weather`, built with the test helpers in `tests/helpers.py`. Its
manifest and class list contain the detection signals of three SDKs from the registry (Google
Mobile Ads, Sentry and JPush), two Sentry settings, and the location and advertising-ID
permissions. JPush is there so the reports show an SDK with a country on a chosen list.

| File | What it is |
|---|---|
| [example-weather.md](example-weather.md) | The short report (the default), for people: what was found, what to do next, the SDKs to look at |
| [example-weather-full.md](example-weather-full.md) | The full report (`--full`): every fact with its source, the evidence, the rule text |
| [example-weather.json](example-weather.json) | JSON, for tools ([schema](../output-schema.md); the version is in `schema_version`) |
| [example-weather.sarif](example-weather.sarif) | SARIF 2.1.0, for code-scanning tools |

To rebuild them, run this from the repository root. It builds the test app and scans it:

```
python docs/examples/make_examples.py
```

The sdklens and registry versions they were made with are in the `run` object in the JSON.
Ownership facts and wording change as the registry and the reports improve, so regenerate them
before relying on any detail. Not legal advice; evidence for review.
