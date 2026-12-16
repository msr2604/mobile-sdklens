# 📚 sdklens documentation

sdklens reads a mobile app and shows which outside code (SDKs) is inside, who owns it, and
which settings matter for children's data. It runs on your machine and uploads nothing.

## Pick your path

```mermaid
flowchart LR
    S{"I am…"}
    S -->|"a developer"| A["👩‍💻 For developers"]
    S -->|"in compliance or legal"| B["⚖️ For compliance"]
    S -->|"a researcher"| C["🎓 For researchers"]
    S -->|"just curious"| D["🚀 Quickstart"]
```

| Start here | |
|---|---|
| 🚀 [Quickstart](quickstart.md) | Install, scan, read: 60 seconds |
| 👩‍💻 [For developers](for-developers.md) | Scan your build and hand the report on |
| ⚖️ [For compliance](for-compliance.md) | What a report can and cannot tell you, and a checklist |
| 🎓 [For researchers](for-researchers.md) | Many apps, repeatable results, citing |

## Understand it

| Page | What it answers |
|---|---|
| 🔍 [How to read a report](read-a-report.md) | What do the dots and words mean? |
| ⚖️ [Why it matters](why.md) | Which rules, and what does a finding make me ask? |
| 🚧 [Limits](limits.md) | What can a scan not see? |
| ⚙️ [How it works](how-it-works.md) | What does it read, and how does it decide? |
| 📊 [Accuracy](accuracy.md) | How often is it right? |
| 📖 [Glossary](glossary.md) | What does that word mean? |
| ❓ [FAQ](faq.md) | Everything else |

## Use it

| Page | For |
|---|---|
| 🤖 [GitHub Action](github-action.md) | A scan on every build |
| 📦 [Batch](batch.md) | Many apps at once |
| 📄 [Source and lock files](source.md) | Scanning a project, not only an app |
| 🎛️ [Configuration](configuration.md) | Every option |
| 🔧 [JSON output](output-schema.md) | Reading results in your own tools |
| 📝 [Example reports](examples/) | A short and a full report |

## Go deeper

| Page | For |
|---|---|
| 📚 [The registry](../registry/README.md) | How SDK and owner facts are stored and checked |
| ✉️ [Corrections](../CORRECTIONS.md) | Reporting a wrong fact |
| 🍎 [iOS apps from the App Store](ios-app-store.md) | Why fewer SDKs are found there |
| 🏛️ [US government lists](us-lists.md) | The five lists that name companies |
| 🧭 [Design notes](design.md) | Why it is built this way |
| 🗺️ [Roadmap](roadmap.md) · [Changelog](../CHANGELOG.md) | What is built and what is next |

> sdklens gives evidence to review, not legal advice.
