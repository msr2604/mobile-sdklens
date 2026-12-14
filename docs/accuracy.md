# 📊 How accurate is it?

**Short answer:** when sdklens says an SDK is in an app, it was right in every case checked by
hand, on Android and iOS. How many SDKs it **misses** in real apps is not measured yet.

## What was measured

| Test | Result |
|---|---|
| 129 findings in 50 real store apps (25 Android, 25 iOS), checked by hand | 129 of 129 right (at least 97% at 95% confidence) |
| 635 owner facts for 69 SDKs, checked against their sources | 635 of 635 held |
| 54 SDKs in small Android test apps | 54 of 54 found, no wrong names |
| The same apps after R8 shrinking | 51 of 54 found, no wrong names |
| 31 real open-source apps (F-Droid) | 4 findings, all correct; 1 SDK missed |

A second person checked a part of the store-app findings and owner facts on their own, and gave
the same answer every time.

```mermaid
xychart-beta
    title "SDKs found in Android test apps (54 SDKs)"
    x-axis ["No shrinking", "After R8 shrinking"]
    y-axis "Found (%)" 0 --> 100
    bar [100, 94]
```

Measured in December 2026. Method and every table: [full results](accuracy-details.md). To
rebuild the test apps: [mobile-sdklens-bench](https://github.com/msr2604/mobile-sdklens-bench).

## What these numbers don't show ⚠️

- **Missed SDKs in real apps.** The hand-check asked "is this finding real?", not "what did
  the scan miss?".
- **The checkers searched the app files for the names the scan reported.** They did not take
  every app apart, so a finding was checked, not re-discovered.
- **The test apps were built from the same SDK files the registry was written from**, and they
  are tiny. 23 SDKs, many from China-based vendors, have no test app.
- **Owner facts were checked only for 69 SDKs**, the ones with a listed or review status in the
  study, not all 243.
- **13 of the 50 store apps had updated** between the scan and the check.

## What we see on real apps

In a scan of the same products on both stores, sdklens found far fewer SDKs in the iOS app
than in the Android app. App Store encryption is the main reason. Do not compare the two
stores head to head. See [iOS apps from the App Store](ios-app-store.md).

## How confidence works

| Level | Shown as | It means |
|---|---|---|
| High | found | Two independent kinds of evidence, for example the app and its lock file |
| Medium | found | The SDK's own code or files are in the app |
| Low | possible | Weak hints only. The SDK may not be in the app |

A scan of an Android app alone gives medium at most. Add `--source` to reach high.

## What is planned

Measuring missed SDKs in real apps, and comparing Android results with other open tools. See
the [roadmap](roadmap.md) and [limits](limits.md).
