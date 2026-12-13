# 📊 How accurate is it?

**Short answer:** on Android test apps it finds almost every SDK it knows and names no wrong
ones. On real apps, and on iOS, there is **no independent check yet**. Treat the numbers below
as a best case.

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

Measured in December 2026 with an earlier registry. Method and every table:
[full results](accuracy-details.md). To rebuild the test apps: [mobile-sdklens-bench](https://github.com/msr2604/mobile-sdklens-bench).

## Why this is a best case ⚠️

- **The test apps were built from the same SDK files the registry was written from.** That
  shows the matching works. It does not show how it does on apps it has never seen.
- **Test apps are tiny.** Real apps are bigger and messier.
- **23 SDKs were left out** because they are not on public package sites. Many are from
  China-based vendors.
- **No real app was checked by hand** against what the scan said.
- **iOS was tested only for folder layout**, not with real, encrypted App Store apps.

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

A check on real apps: two people label the findings of a sample by hand, and Android results
are compared with other tools. See the [roadmap](roadmap.md) and [limits](limits.md).
