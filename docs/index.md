# 📚 sdklens documentation

sdklens finds the third-party SDKs in a mobile app, links each one to its owner, parent company
and countries from an open, sourced registry, and shows the settings that matter for
children's data. It runs on your machine or in CI and uploads nothing.

## Pick your path

```mermaid
flowchart LR
    S{"I want to…"}
    S -->|"scan my app"| A["🚀 README quick start<br/>→ GitHub Action"]
    S -->|"understand the results"| B["🔍 How it works<br/>→ FAQ"]
    S -->|"use it for compliance"| C["⚖️ Why it matters<br/>→ Example reports"]
    S -->|"check the accuracy"| D["📊 Accuracy<br/>→ Design"]
    S -->|"fix or add a fact"| E["📝 Corrections<br/>→ Registry format"]
```

| I want to… | Read |
|---|---|
| 🚀 **Scan my app** | [Quick start](../README.md#-quick-start) → [GitHub Action](github-action.md) → [Configuration](configuration.md) |
| 🔍 **Understand a report** | [How it works](how-it-works.md) → [Example reports](examples/) → [FAQ](faq.md) |
| ⚖️ **Use it in a compliance review** | [Why it matters](why.md) → [FAQ: is this legal advice?](faq.md#is-this-legal-advice-does-a-finding-mean-my-app-breaks-the-law) |
| 📄 **Scan source code or lock files** | [Source and lock files](source.md) → [Building from source safely](source-builds.md) |
| 🔧 **Read the JSON in my tools** | [JSON output schema](output-schema.md) |
| 📊 **Judge how accurate it is** | [Detection accuracy](accuracy.md) → [Design](design.md) |
| 📝 **Correct or add an SDK fact** | [Corrections](../CORRECTIONS.md) → [Registry format](../registry/README.md) → [Contributing](../CONTRIBUTING.md) |
| 🗺️ **See what comes next** | [Roadmap](roadmap.md) → [Changelog](../CHANGELOG.md) |

## What it does ✅ and does not do ❌

| ✅ Does | ❌ Does not |
|---|---|
| Read Android and iOS apps (including Flutter, React Native, Capacitor, Cordova) and lock files | Run the app or watch its network traffic |
| Give every finding its evidence and a confidence level | Decide whether a law applies, or whether an app complies (**not legal advice**) |
| Link each SDK to sourced, dated owner and country facts | Decrypt App Store apps or bypass any protection |
| Show what data an SDK *can* reach, and its documented settings | Say what data an SDK actually *sends* |
| Write JSON, Markdown or SARIF | Detect malware, or upload anything anywhere |
