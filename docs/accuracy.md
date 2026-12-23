# 📊 How accurate is it?

**Short answer:** in test apps with known answers, sdklens named no wrong SDK and found almost
all of them. On real store apps, neither its mistakes nor its misses are properly measured yet.

## What was measured

| Test | Result |
|---|---|
| 54 SDKs in small Android test apps | 54 of 54 found, no wrong names |
| The same apps after R8 shrinking | 51 of 54 found, no wrong names |
| 31 real open-source apps (F-Droid) | 4 findings, all correct; 1 SDK missed |

```mermaid
xychart-beta
    title "SDKs found in Android test apps (54 SDKs)"
    x-axis ["No shrinking", "After R8 shrinking"]
    y-axis "Found (%)" 0 --> 100
    bar [100, 94]
```

It was 50 of 54 until we fixed Facebook, which this test had missed. Measured in December 2026.
Every table: [full results](accuracy-details.md). To rebuild the apps: [mobile-sdklens-bench](https://github.com/msr2604/mobile-sdklens-bench).

## Real store apps: the first check does not count ⚠️

In December 2026 two people looked at 129 findings in 50 store apps and at 635 owner facts, and
answered "yes" every time. **Do not rely on that result.** It took a few
seconds per answer, and it asked whether a name shows up in the app's files, not whether the
SDK's code is there. Later that month we found Android findings that rested only on leftover
manifest lines. sdklens now calls those *possible*, not *found*. The check will be done again,
slower and against the code. [What happened](accuracy-details.md#real-store-apps-the-first-hand-check).

## What these numbers don't show

- **Missed SDKs in real apps.** People must take apps apart to find them.
- **The test apps were built from the same SDK files the registry was written from**, and they
  are tiny. 200 of the 254 SDKs have no test app.
- **Owner facts have no careful second review yet.** Open a fact's source before you rely on it.

## What we see on real apps

In a scan of the same products on both stores, sdklens found far fewer SDKs in the iOS app
than in the Android app. App Store encryption is the main reason. Do not compare the two
stores head to head. See [iOS apps from the App Store](ios-app-store.md).

## How confidence works

| Level | Shown as | It means |
|---|---|---|
| High | found | Two independent sources of evidence, for example the app and its lock file (one library seen several ways counts once) |
| Medium | found | The SDK's own code or files are in the app |
| Low | possible | Weak hints only, such as a manifest line with no code behind it. The SDK may not be in the app |

A scan of an Android app alone gives medium at most. Add `--source` to reach high.

## What is planned

Redoing the store-app check, measuring missed SDKs in real apps, and comparing Android results with other open tools. See
the [roadmap](roadmap.md) and [limits](limits.md).
