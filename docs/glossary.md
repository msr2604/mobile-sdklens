# 📖 Glossary

| Word | Plain meaning |
|---|---|
| **SDK** | A ready-made piece of code from another company that an app includes, for example for ads, crash reports or sign-in |
| **Registry** | sdklens's list of known SDKs. Each entry says how to spot the SDK and who owns it, with a source for every fact |
| **Fact** | One checkable sentence about an owner ("Company X is registered in country Y"), with a link and the date it was read |
| **Owner** | The company that offers the SDK to app makers |
| **Parent, ultimate parent** | The company that owns the owner, and the company at the top of the group |
| **Owner chain** | Owner, parent and ultimate parent together |
| **Chosen list** | A list of countries you asked sdklens to check: the DOJ rule's list, PADFA's list, or both |
| **Status** | What the owner facts say about an SDK: on a chosen list, review, not fully assessed, or no listed country recorded |
| **Found / possible** | How sure the scan is that the SDK is in the app. See [How to read a report](read-a-report.md) |
| **Confidence** | *Detection* confidence: how sure the scan is. *Fact* confidence: how strong a fact's source is |
| **Set up only** | The app's settings name an SDK, but its code was not seen |
| **Stake** | A share of a company that someone holds, as a percentage |
| **Data reach** | Kinds of data the app *can* get to, from its permissions. Not what it sends |
| **Kids settings** | Switches an SDK vendor documents for children's data, such as a child-directed flag |
| **APK, AAB** | Android app files. An AAB is what developers upload to Google Play |
| **IPA** | An iOS app file |
| **Lock file** | A file in a project that lists the exact libraries it uses |
| **R8 / ProGuard** | Android tools that shrink an app and rename its code. They can hide an SDK's names |
| **Encrypted (iOS)** | Apps from the App Store have encrypted code. sdklens reads what is not encrypted and never decrypts |
| **LEI, GLEIF** | A worldwide ID number for companies, and the public body that runs it. Many owner facts come from it |
| **VIE** | A company controlled by contracts, not by shares. Common in some China-based groups |
| **SARIF** | A file format for findings that GitHub code scanning can show |
| **DOJ rule** | The US Department of Justice Data Security Program, 28 CFR Part 202 |
| **PADFA** | The Protecting Americans' Data from Foreign Adversaries Act, 15 U.S.C. 9901 |
| **COPPA** | The Children's Online Privacy Protection Rule, 16 CFR Part 312 |
