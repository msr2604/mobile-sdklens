# ⚖️ For compliance leads and lawyers

**For you if:** you review an app and do not write code.

**You get:** a list of the outside code (SDKs) in one app build. For each SDK: who owns it, in
which country, and a link to the source of every fact.

**You do not get:** a legal answer. The report is evidence for your review.

## What the report can and cannot tell you

| Rule | It can tell you | It cannot tell you |
|---|---|---|
| **DOJ Data Security Program** (28 CFR Part 202) | Which SDK owners or parents are registered or based in a listed country. Recorded stakes of 50% or more, and who holds them. Kinds of sensitive data the app can reach | Whether a vendor is a "covered person". Whether your data is "bulk". What kind of deal you have |
| **PADFA** (15 U.S.C. 9901) | The same owner facts, checked against PADFA's four countries. Recorded stakes of 20% or more, and who holds them | Whether you are a "data broker". Whether a company is "controlled by a foreign adversary" |
| **Amended COPPA Rule** (16 CFR Part 312) | Which ad and tracking SDKs are in the app. Whether their child settings are on, where the app's files show it | Whether your app is directed to children. What data is really sent. Whether your notices, consent and contracts are in place |

No rule here bans an SDK because of its country. They ask who gets what data, and under which
deal. [The rules in plain words](why.md).

## Checklist ✅

1. Ask the developer for the report of the **release build**, the one users get. For owner
   checks only, they can run `sdklens scan app.apk --reports origin` (the kids section is left out).
2. Read **In short** and **What to do next** first.
3. 🔴 **On a chosen list** or 🟠 **review**: ask for the full report (`--full`), open the source
   links and check the dates.
4. 🟡 **Not fully assessed**: ask the vendor who owns it. Unknown does not mean clear.
5. 🔵 **No listed country recorded** covers only the facts on file, which have
   had no careful second review yet ([Accuracy](accuracy.md)).
6. Take the **Questions to ask** to your vendors. Each one names its rule section.
7. Compare the SDK list with your vendor contracts.
8. To learn what data really leaves the phone, ask for a network traffic test.
9. For vendor files, ask for the SBOM (`--format cyclonedx`); for a new build, `sdklens diff`.
10. Keep the report with its JSON. The last line names the tool and registry version; the JSON
   also has the app file's SHA-256, so you can show which build was checked.
11. Found a wrong fact? See [Corrections](../CORRECTIONS.md).

New words? See the [glossary](glossary.md) and [How to read a report](read-a-report.md).

> sdklens is not legal advice. It never says whether a rule applies to your app.
