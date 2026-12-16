# 🔍 How to read a report

A report answers three questions about one app build:

1. Which SDKs (code from other companies) are inside?
2. Who owns each SDK, and in which country?
3. Which SDK settings matter for children's data?

It is **evidence to review**. It never says whether a rule applies to your app.

## The dots in "In short"

Each SDK gets one status. It comes from the owner facts in the registry.

```mermaid
flowchart TD
    Q1{"Is a country of the owner or a parent<br/>on a chosen list, from a fact<br/>no other source disputes?"}
    Q1 -->|Yes| S1["🔴 On a chosen list"]
    Q1 -->|No| Q2{"Does a listed country appear<br/>anywhere else in its records?"}
    Q2 -->|Yes| S2["🟠 Review"]
    Q2 -->|No| Q3{"Are the owner, a parent<br/>and their countries on record?"}
    Q3 -->|No| S3["🟡 Not fully assessed"]
    Q3 -->|Yes| S4["🔵 No listed country recorded"]
```

| Dot | It means | What to do |
|---|---|---|
| 🔴 On a chosen list | The owner or a parent is registered or based in a country on a list you chose | Open the sources. Take the facts to counsel |
| 🟠 Review | A listed country is in the records, but sources disagree or the company is not a confirmed owner | Check the facts against current sources |
| 🟡 Not fully assessed | The registry does not know the owner, or who is above it | Ask the vendor. Unknown is not clear |
| 🔵 No listed country recorded | True for the facts on file, on the dates shown | **Not a clearance.** Facts change, and one person gathered them |

The lists are the DOJ rule's countries of concern and PADFA's foreign adversary countries.
[The rules in plain words](why.md).

## "Found" and "possible"

| Word | It means |
|---|---|
| **Found** | The SDK's own code or files are in the app |
| **Possible** | Only weak hints. Often its settings name the SDK but no code was seen. Confirm first |

A status is about the SDK's **owner**. "Possible" is about whether the SDK is **in the app**.
An SDK can be both 🔴 and only possible.

## Other lines you may see

- **📊 Recorded stake.** Who holds what share of a company in the owner chain, and where the
  holder is recorded. sdklens follows a stake up through companies that own most of the
  holder. A share at or above a test, held from a listed country, makes the status "review".
- **⚪ Possible only.** Settings name the SDK, but its code was not seen. Often a leftover line.
- **🏠 Maybe the app maker's own code.** App and SDK start with the same name.
- **🧩 Largest code packages the registry does not know.** Look these up yourself.
- **🧒 Kids.** Settings that differ from the more protective value in the vendor's docs. A
  vendor's setting does not replace your own notices, consent or contracts.
- **🔒 App Store build.** The iOS app came from the App Store, so its code is encrypted and
  some SDKs cannot be seen. Scan your own build for the full list
  ([iOS apps from the App Store](ios-app-store.md)).
- **Questions to ask.** Questions for your counsel and vendors, each with its rule section.
  They are not findings.

## Want everything?

Run the scan with `--full`. You get every fact with its source and date, the evidence for each
SDK, and the rule text. The JSON has the same data for tools.

New words? See the [glossary](glossary.md). What a scan cannot see: [limits](limits.md).
