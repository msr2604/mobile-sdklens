# ⚖️ Why it matters

> **In short:** several US rules depend on *who owns* the companies behind an app's SDKs, or on
> what an app *shares with third parties*. You cannot answer them without first knowing which
> SDKs are in the build and who owns them. sdklens gives you that list, with a source for every
> fact. It does not tell you whether a rule applies. **It is not legal advice.**

## The rules

- **DOJ Data Security Program** ([28 CFR Part 202](https://www.ecfr.gov/current/title-28/chapter-I/part-202),
  in effect since April 8, 2025; its due-diligence, audit and reporting duties since October 6,
  2025). It prohibits or restricts some transactions in which a US person knowingly gives a
  country of concern or a "covered person" access to government-related data or bulk US
  sensitive personal data. Covered persons include foreign entities 50% or more owned by a
  country of concern or by covered persons, and entities organized in or with their principal
  place of business in a country of concern (28 CFR 202.211). Ownership, not server location,
  is part of the test. One of the rule's own examples is an app whose maker knowingly
  installed SDKs that give such access for targeted advertising: the rule treats it as data
  brokerage, which it prohibits
  ([28 CFR 202.214(b)(7)](https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.214)).
- **PADFA** ([15 U.S.C. 9901](https://www.law.cornell.edu/uscode/text/15/9901)). It bars data
  brokers from making personally identifiable sensitive data of US individuals available to a
  listed foreign adversary country or to any entity "controlled by a foreign adversary". That
  term covers companies domiciled, headquartered or organized in such a country, and entities
  they own 20% or more of. The FTC enforces it.
- **COPPA Rule** ([16 CFR Part 312](https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312)).
  For operators it covers, the amended rule (effective June 23, 2025; compliance required by
  April 22, 2026) requires separate verifiable parental consent to disclose a child's personal
  information to third parties, unless the disclosure is integral to the service
  (16 CFR 312.5(a)(2)).

## Cases that involved SDKs

- **FTC cases involving SDKs**, for example *US v. Apitor* (2025; the [complaint](https://www.ftc.gov/system/files/ftc_gov/pdf/Apitor-Complaint.pdf) alleged the app
  let the JPush SDK collect children's precise location) and *US v. Easy Healthcare* (Premom,
  2023; the [complaint](https://www.ftc.gov/system/files/ftc_gov/pdf/2023186easyhealthcarecomplaint.pdf)
  alleged that the app shared users' health information with Google and AppsFlyer; that it
  shared social media account information with Umeng; and that the SDKs of Umeng and Jiguang,
  which the complaint describes as Chinese analytics providers, collected device identifiers
  and precise location and sent them to those two companies). Both cases settled; the
  allegations concern the app makers.

## Where sdklens fits

```mermaid
flowchart LR
    Q1["Which SDKs are<br/>in this build?"] --> Q2["Who owns each one,<br/>and where?"] --> Q3["What data can<br/>it reach?"] --> Q4["Are its child-safe<br/>settings on?"]
    Q4 --> R["👩‍⚖️ Your review<br/>(counsel, compliance)"]
    style R stroke-dasharray: 5 5
```

sdklens answers the first four questions with evidence. The last step, deciding what a rule
means for your app, stays with people who know your app and your obligations.

## Who uses this

| Who | Typical question |
|---|---|
| 📱 App makers and their compliance teams | What is in our own build before release? What do we tell due-diligence reviewers? |
| 🏛️ Government app and security teams | Do apps we build, buy or approve use SDKs whose owners fall under ownership-based rules? |
| 🏥 🏫 Health and education organisations | Do apps we build or buy include tracking SDKs, and are their child-safe settings on? |
| 🎓 Researchers | How common are certain SDKs across lawfully obtained apps, measured the same way each time? |
