# Example reports

These files show what sdklens produces. They come from a **synthetic** test app, not a real one:
a 1 KB APK named `com.example.weather`, built with the test helpers in `tests/helpers.py`. Its
manifest and class list contain the detection signals of two SDKs from the registry (Google
Mobile Ads and Sentry), one Sentry setting, and the location permission.

| File | Command |
|---|---|
| [example-weather.md](example-weather.md) | `sdklens scan example-weather.apk --format markdown,json -o example-weather.json` |
| [example-weather.json](example-weather.json) | same command (one file per format) |

They were made with sdklens 0.0.1 and the registry as of 2026-12-01. Ownership facts and wording
change as the registry and the reports improve, so regenerate them before relying on any detail.
