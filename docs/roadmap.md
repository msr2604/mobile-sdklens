# Roadmap

sdklens is before its first release. This page lists what is built and what comes next. For
the reasons behind the design, see the [design notes](design.md).

## Built

- **Android:** APK, split APKs and App Bundles. DEX class names, manifest components and
  `<meta-data>`, permissions, `<queries>`, native libraries and library version files.
- **iOS:** `.ipa` and `.app`. Embedded frameworks, privacy manifests, Objective-C class names,
  linked libraries, entitlements and Info.plist clues. Encrypted parts are reported as
  unreadable, never decrypted.
- **Cross-platform apps:** Flutter, React Native (plain JS and Hermes bytecode).
- **Source input:** lock files and dependency trees for Gradle, CocoaPods, Swift Package
  Manager, Carthage, pub and npm/yarn/pnpm, plus an app-versus-source comparison.
- **Reports:** `origin` (owners, parent chain, countries, US country lists and US government
  lists) and `kids` (ad and tracking SDKs, child-related settings, age-signal APIs).
- **Output:** JSON with a versioned schema, Markdown and SARIF 2.1.0; a GitHub Action.
- **Registry:** 231 SDKs, each fact with a source, a source type, a date and a confidence
  level; a validator that runs in CI.
- **Accuracy:** measured on synthetic APKs with and without R8, F-Droid apps and iOS bundles
  ([accuracy.md](accuracy.md)).

## Next: first release (0.1.0)

- A second person reviews the registry facts.
- A check on real apps: findings labelled by hand, and compared with other open tools.
- Better iOS detection for apps from the App Store.
- Publish to PyPI through trusted publishing and tag `v0.1.0`.

## Later

- A web page per SDK in the registry, so anyone can look an SDK up.
- An export of the SDK list and owner facts as a vendor due-diligence record.
- Structured ownership stakes, so the 20% and 50% tests can be worked out, not only shown.
- More frameworks: Unity, Kotlin Multiplatform and .NET MAUI.
- More reports, for example for health-data SDKs.
- An optional run-time module that observes real network traffic, kept separate from the
  static scanner.

Ideas and requests are welcome as [issues](https://github.com/msr2604/mobile-sdklens/issues).
