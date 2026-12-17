# 👩‍💻 For developers

**For you if:** you build an app and someone asks "what is in it, and who gets our users' data?"

## Three steps

```mermaid
flowchart LR
    A["🏗️ Build your<br/>release app"] --> B["🔍 sdklens scan<br/>app.apk"] --> C["📄 report.md"] --> D["🤝 Hand it to<br/>compliance"]
```

1. **Build the release app**, the one users get. Debug builds hold extra code.
2. **Scan it:**

   ```sh
   sdklens scan app/build/outputs/apk/release/app-release.apk --format markdown -o report.md
   ```

3. **Read "In short" and "What to do next"**, then pass the report on.

## Make it better

| Do this | Why |
|---|---|
| Add `--source .` | Reads your lock files too. An SDK seen in both the app and the source gets a higher confidence, and settings made in code become visible |
| Scan the **iOS project** with `--source` | App Store builds are encrypted. Your own build and lock files show much more |
| Run it [on every build](github-action.md) | New SDKs show up in the pull request that adds them |
| Use `--format json` | For your own checks and dashboards ([guide](output-schema.md)) |

## Use it from Python

```python
from sdklens.api import scan

found = scan(["app-release.apk"], source=".")
for sdk in found.result.findings:
    print(sdk.sdk.name, sdk.confidence.value)
open("report.md", "w").write(found.to_markdown())
```

`scan()` takes the same options as the command line. It raises `InputError`,
`RegistryError` or `OptionError`.

## Common questions

- **It missed an SDK I use.** It may not be in the registry yet, or a shrinker renamed its
  code. See [limits](limits.md), then [tell us](../CONTRIBUTING.md).
- **It found an SDK I never added.** Another SDK may bring it in. Firebase Analytics, for
  example, brings Google's ads conversion code on iOS.
- **Is my app safe to ship?** sdklens cannot say. It gives evidence, not a verdict.

Next: [Quickstart](quickstart.md) · [How to read a report](read-a-report.md) ·
[Configuration](configuration.md)
