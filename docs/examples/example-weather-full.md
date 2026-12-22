# sdklens scan: com.example.weather

> **Not legal advice; evidence for review.** sdklens reads the finished app without running it. It shows which SDKs are present and what the app can reach, not what runs or what data is sent. Code renamed by a shrinker (R8 or ProGuard), loaded at run time, or inside parts listed as unreadable can be missed. SDKs that are not in the registry are not reported, so finding none is not a finding that the app has no third-party code. Owner facts come from the registry, each with its source and date.

- App: android, version 1.2.3 (42); input apk (`example-weather.apk`)

## In short

- **3 SDKs** from other companies found.
- 🔴 **A country in the owner's or a parent's records is on a chosen list:** JPush (Jiguang push SDK) (CN).
- 🟡 **Not fully assessed (owner or parent not recorded):** Sentry SDK.
- 🔵 **No listed country recorded (not a clearance):** Google Mobile Ads SDK (AdMob).
- 📊 **Recorded ownership stake to check:** JPush (Jiguang push SDK).
- 🧒 **Kids:** 1 ad, analytics or attribution SDK. 1 setting differs from the more protective value in the vendor's docs; 2 could not be read from the build.

This is evidence to review, not a legal answer. [How to read this report](<https://github.com/msr2604/mobile-sdklens/blob/main/docs/read-a-report.md>).

## Summary

- **SDKs:** 3 from the registry: 3 found, 0 possible (weak evidence only). By category: ads 1, crash 1, push 1. Detection confidence: high 0, medium 3, low 0.
- **Owner-chain countries** (rule set: owner, parent and ultimate parent; incorporation and headquarters; lists: DOJ 28 CFR 202.601 list, PADFA list): 1 with a country on a chosen list, 0 with a listed country elsewhere in the records (to review), 1 with no listed country recorded (not a clearance), 1 parent not recorded, 0 owner not recorded (the last two are not fully assessed).
- **US government lists** (separate from owner countries; lists: Commerce Entity List, FCC Covered List, OFAC SDN List, OFAC non-SDN Consolidated Sanctions List, Section 1260H list): 0 SDK(s) with a company in their ownership records linked to an entry on a chosen list.
- **Kids:** 1 ad, analytics, attribution or tracking SDK(s). Settings: 0 checked in the build (0 at the more protective value per the vendor's docs, 0 differ), 0 not found in the build, 2 set in code or not visible; 2 other SDK(s) from the registry: check what they collect (their settings are not in the counts above: 2 checked, 1 differ).
- **Unreadable parts:** none.

### Next steps

1. Review the ownership records of JPush (Jiguang push SDK) (which company, which rule, which source) with counsel, and confirm the vendor's current corporate structure in its contract.
2. Ask the vendor of Sentry SDK about the owner or parent company, which the registry does not record.
3. Check the settings of Sentry SDK whose value differs from the more protective value in the vendor's docs, if your app is directed to children or has child users.
4. Confirm in source how the settings of Google Mobile Ads SDK (AdMob) and Sentry SDK are made: some are set in code or were not found in the build.
5. Check which server Sentry SDK is set up to send data to: an SDK that can be self-hosted may send data to a server the app maker runs, so its owner's country may not say where data goes.
6. Check data flows with a network traffic test: sdklens sees what the app can reach, not what it sends.
7. Review the vendor contracts and data-processing terms of the 3 SDK(s) listed.

## SDKs

| SDK | Category | Detection | Owner (owner's countries) | Owner-chain country status | Settings |
|---|---|---|---|---|---|
| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | found (medium) | Google LLC (US) | no listed country recorded (not a clearance) | 2 in code or not visible |
| JPush (Jiguang push SDK) (`jpush`) | push | found (medium) | 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.) (CN); Aurora Mobile Limited (CN, KY) | on a chosen list | none documented in the registry |
| Sentry SDK (`sentry`) | crash | found (medium) | Functional Software, Inc. (US) | parent not recorded | 2 checked (1 differ), 3 not found |

## Details

### Google Mobile Ads SDK (AdMob) (`google_mobile_ads`)

- Detection: **found**, confidence medium (independent sources: android\_library). Version: not visible in the build.
- Evidence: class\_prefix `com.google.android.gms.ads` in `classes.dex` (3 classes in 1 packages); manifest\_component `com.google.android.gms.ads.AdActivity` in `AndroidManifest.xml` (\<activity\>); meta\_data `com.google.android.gms.ads.APPLICATION_ID` in `AndroidManifest.xml <application>` (ca-app-pub-0000000000000000\~0000000000).
- Owner-chain country status: **no country recorded for the owner or its parents is on a chosen list**.
- Owner: Google LLC. Source: [policies.google.com](<https://policies.google.com/terms?hl=en&gl=us>) (vendor site, read 2026-12-01, fact confidence medium); [developers.google.com](<https://developers.google.com/admob/terms>) (vendor site, read 2026-12-01, fact confidence medium).
  - Incorporated: US (United States) (Google LLC (Delaware)). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45>) (lei registry, read 2026-12-01, reported as of 2026-05-04, fact confidence high).
  - HQ: US (United States) (Google LLC). Source: [policies.google.com](<https://policies.google.com/terms?hl=en&gl=us>) (vendor site, read 2026-12-01, fact confidence medium).
- Parent: Alphabet Inc. (Google LLC). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/googexhibit2101q42025.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
  - Incorporated: US (United States) (Alphabet Inc., ultimate parent (Delaware)). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18>) (lei registry, read 2026-12-01, reported as of 2026-09-17, fact confidence high).
  - HQ: US (United States) (Alphabet Inc.). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18>) (lei registry, read 2026-12-01, reported as of 2026-09-17, fact confidence high).
- Ultimate parent: Alphabet Inc. (Google LLC). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45/ultimate-parent>) (lei registry, read 2026-12-01, reported as of 2025-05-05, fact confidence high).
- Countries by rule: owner incorporation US; owner HQ US; parent incorporation US; parent HQ US; ultimate parent incorporation US; ultimate parent HQ US.

| Setting | Key | Purpose | Status | Value | More protective value (vendor docs) |
|---|---|---|---|---|---|
| [Child age treatment for ad requests](<https://developers.google.com/admob/android/targeting>) | `setAgeRestrictedTreatment` | child-directed | set in code: not visible in a built app | - | `AgeRestrictedTreatment.CHILD` |
| [Child-directed treatment tag (deprecated)](<https://developers.google.com/admob/android/targeting>) | `setTagForChildDirectedTreatment` | child-directed | set in code: not visible in a built app | - | `TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE` |

### JPush (Jiguang push SDK) (`jpush`)

- Detection: **found**, confidence medium (independent sources: android\_library). Version: not visible in the build.
- Evidence: class\_prefix `cn.jpush.android.api` in `classes.dex` (1 classes in 1 packages).
- Owner-chain country status: **a country of the owner or one of its parents is on a chosen list**.
  - Set by: owner's country of incorporation: CN; owner's headquarters country: CN; parent's headquarters country: CN; ultimate parent's headquarters country: CN.
- Owner: 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.). Source: [jiguang.cn](<https://www.jiguang.cn/license/privacy>) (vendor site, read 2026-12-01, fact confidence medium).
  - Incorporated: CN (China), **on the DOJ 28 CFR 202.601 list and PADFA list** (Shenzhen Hexun Huagu (operating entity)). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231xex8d1.htm>) (official filing, read 2026-12-03, reported as of 2025-12-31, fact confidence high).
- Owner: Aurora Mobile Limited (Jiguang developer services (group level)). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-02, reported as of 2025-12-31, fact confidence high).
  - Incorporated: KY (Cayman Islands) (Aurora Mobile Limited (holding company)). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-03, reported as of 2025-12-31, fact confidence high).
  - HQ: CN (China), **on the DOJ 28 CFR 202.601 list and PADFA list** (Aurora Mobile Limited). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-03, reported as of 2025-12-31, fact confidence high).
- Parent: Aurora Mobile Limited (Shenzhen Hexun Huagu; control by contracts (VIE), not shares). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high); [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231xex8d1.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
- Ultimate parent: Aurora Mobile Limited (control by contracts (VIE), not shares). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-03, reported as of 2025-12-31, fact confidence high).
- Ownership: 76.2% of voting power (Weidong Luo, in Aurora Mobile Limited). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-03, reported as of 2026-02-28, fact confidence high).
- Recorded stake: Weidong Luo (where this person lives is not recorded) holds 76.2% of the votes of Aurora Mobile Limited. Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-03, reported as of 2026-02-28, fact confidence high).
  - A majority of the votes: a question of control, not of the share tests, which count what is owned (PADFA also covers direction or control, 15 U.S.C. 9901(c)(2)(C)).
  - sdklens shows each stake as its source states it. It compares only the share owned with a test, not the votes, and follows a stake up only through companies that own a majority of its holder. It does not add stakes up, does not record where people live, and does not decide who is a covered person.
- Countries by rule: owner incorporation CN, KY; owner HQ CN; parent incorporation KY; parent HQ CN; ultimate parent incorporation KY; ultimate parent HQ CN.
- Control by contracts (VIE) for Shenzhen Hexun Huagu: Aurora Mobile Limited controls Shenzhen Hexun Huagu through contracts, not shares. Other entities in this chain may be held by shares.
- Settings: no documented settings in the registry for this SDK.

### Sentry SDK (`sentry`)

- Detection: **found**, confidence medium (independent sources: android\_library). Version: not visible in the build.
- Evidence: class\_prefix `io.sentry` in `classes.dex` (3 classes in 2 packages); manifest\_component `io.sentry.android.core.SentryInitProvider` in `AndroidManifest.xml` (\<provider\>); meta\_data `io.sentry.auto-init` in `AndroidManifest.xml <application>` (false); and 1 more (see the JSON).
- Owner-chain country status: **owner's country is not on a chosen list; parent company or its country not recorded**.
- Owner: Functional Software, Inc. Source: [sentry.io](<https://sentry.io/terms/>) (vendor site, read 2026-12-01, fact confidence medium); [sentry.io](<https://sentry.io/privacy/>) (vendor site, read 2026-12-01, fact confidence medium).
  - Incorporated: US (United States) (Functional Software, Inc. (Delaware)). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50>) (lei registry, read 2026-12-01, reported as of 2026-01-12, fact confidence high).
  - HQ: US (United States) (Functional Software, Inc.). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50>) (lei registry, read 2026-12-01, reported as of 2026-01-12, fact confidence high).
- Parent: GLEIF names none; its reporting exception for Functional Software, Inc.'s parent is NON\_PUBLIC (the parent's identity is not disclosed). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50/direct-parent-reporting-exception>) (lei registry, read 2026-12-09, reported as of 2026-01-12, fact confidence high).
- Countries by rule: owner incorporation US; owner HQ US; parent incorporation none recorded; parent HQ none recorded; ultimate parent incorporation none recorded; ultimate parent HQ none recorded.
- Hosting: This SDK can send data to a server the app maker runs; the owner's country may not say where data goes. Source: [develop.sentry.dev](<https://develop.sentry.dev/self-hosted/>).

| Setting | Key | Purpose | Status | Value | More protective value (vendor docs) |
|---|---|---|---|---|---|
| [Send default PII (deprecated; replaced by Data Collection)](<https://docs.sentry.io/platforms/android/configuration/options/#sendDefaultPii>) | `io.sentry.send-default-pii` | data collection | setting found; value differs from the more protective value per the vendor's docs | `true` | `false` |
| [Data Collection: user info](<https://docs.sentry.io/platforms/android/configuration/options/#dataCollection>) | `io.sentry.data-collection.user-info` | data collection | not found in the build; unless the app sets it in code, the SDK's default applies (default not recorded) | - | `false` |
| [Automatic SDK initialization](<https://docs.sentry.io/platforms/android/manual-setup/>) | `io.sentry.auto-init` | data collection | setting found, at the more protective value per the vendor's docs. This setting turns automatic start on or off. With automatic start off, the app may still start the SDK in its own code; check the code. | `false` | `false` |
| [Session Replay: mask all text](<https://docs.sentry.io/platforms/android/session-replay/>) | `io.sentry.session-replay.mask-all-text` | data collection | not found in the build; unless the app sets it in code, the SDK's default applies (default not recorded) | - | `true` |
| [Session Replay: mask all images](<https://docs.sentry.io/platforms/android/session-replay/>) | `io.sentry.session-replay.mask-all-images` | data collection | not found in the build; unless the app sets it in code, the SDK's default applies (default not recorded) | - | `true` |

## What the app can reach

Data reach comes from the permissions the whole app asks for. The build merges the permissions of every library into one manifest, so a scan of the finished app cannot tell which SDK uses which permission.

| Data | From | Attributed to |
|---|---|---|
| Precise location | android.permission.ACCESS\_FINE\_LOCATION | the app |
| Advertising ID (can be used for cross-app tracking) | com.google.android.gms.permission.AD\_ID | the app |

- Age-signal APIs: Google Play Age Signals API: not found. Found means the library or entitlement is present, not that the app uses the signal or meets any law; not found is not a violation.

## Country lists and rules

- DOJ 28 CFR 202.601 list (28 CFR 202.601; 202.208, [ecfr.gov](<https://www.ecfr.gov/current/title-28/chapter-I/part-202/subpart-F>)): CN, HK, MO, CU, IR, KP, RU, VE. The DOJ rule's countries of concern: China, Cuba, Iran, North Korea, Russia and Venezuela (202.601). 202.208 defines China to include the Hong Kong and Macau Special Administrative Regions.
- PADFA list (15 U.S.C. 9901(c)(4); 10 U.S.C. 4872(f)(2), [law.cornell.edu](<https://www.law.cornell.edu/uscode/text/15/9901>)): CN, RU, IR, KP. PADFA's foreign adversary countries are those specified in 10 U.S.C. 4872(d)(2) (15 U.S.C. 9901(c)(4)); after Pub. L. 118-159 that list is at 4872(f)(2): North Korea, China, Russia and Iran. PADFA bars data brokers from making personally identifiable sensitive data of United States individuals available to these countries or to any entity 'controlled by a foreign adversary' (15 U.S.C. 9901(a)). That term is wider than state control: it covers any foreign person domiciled, headquartered or organized in such a country, and entities such persons own at least 20 percent of (9901(c)(2)). The Federal Trade Commission enforces it (9901(b)). PADFA does not by itself regulate using an SDK.
- Default rule set: a country counts when it is the country of incorporation or headquarters of the owner, a parent or the ultimate parent, from current facts that are not low confidence, not news and not disputed by another source. A listed country in a disputed fact, or recorded for a company that is not confirmed as part of the owner chain, gives the status "review" instead.

- Under the DOJ rule, a covered person includes a foreign person that is an entity 50% or more owned, directly or indirectly, individually or in the aggregate, by countries of concern or covered persons, or that is organized or chartered under the laws of, or has its principal place of business in, a country of concern (28 CFR 202.211(a)(1)-(2)). An entity organized solely under the laws of the United States is a U.S. person, not a covered person under these ownership and place tests, whoever owns it (202.256; 202.211(b)(6)); the Attorney General can still designate it as a covered person (202.211(a)(5), which reaches 'any person, wherever located'). The rule also covers certain individuals (employees or contractors of such entities, and people primarily resident in a country of concern) and persons the Attorney General designates (202.211(a)(3)-(5)); sdklens does not check residence or designations.
- Under PADFA, 'controlled by a foreign adversary' covers a foreign person domiciled in, headquartered in, with its principal place of business in, or organized under the laws of a listed country; an entity in which such foreign persons directly or indirectly own at least a 20 percent stake; and a person subject to the direction or control of either (15 U.S.C. 9901(c)(2)). PADFA's prohibition applies to data brokers (9901(a)). A data broker is an entity that, for valuable consideration, makes available data of United States individuals that it did not collect directly from those individuals, to another entity that is not acting as a service provider (9901(c)(3)(A)); so data an entity collected directly from the individuals is outside that definition. Entities whose product or service is not the data are also excluded (9901(c)(3)(B)(ii)).
- Percentages are shown as each source states them (equity, voting power or registered capital). They are not a covered-person or foreign-adversary-control determination; that depends on facts the registry does not hold. Consult counsel.

### Questions to ask

For your counsel and your vendors. They follow from what the scan found; they are not findings, and sdklens does not answer them.

- **JPush (Jiguang push SDK):** Which company do you contract with for this SDK? Is it organized under the laws of a country of concern, does it have its principal place of business there, or is it 50% or more owned by such persons? Is it on the DOJ Covered Persons List? (28 CFR 202.211(a); 202.701, [law.cornell.edu](<https://www.law.cornell.edu/cfr/text/28/202.211>), read 2026-12-10)
- **JPush (Jiguang push SDK):** Does the owner provide this SDK as goods or services under an agreement with you (a vendor agreement)? If so, are the security requirements, the data compliance program, the yearly audit and the 10-year records in place? (28 CFR 202.258; 202.401; 202.1001; 202.1002; 202.1101, [law.cornell.edu](<https://www.law.cornell.edu/cfr/text/28/202.401>), read 2026-12-10)
- **JPush (Jiguang push SDK):** Who holds the recorded stake, and where is that holder domiciled, headquartered or organized? PADFA's test is a stake of at least 20 percent held directly or indirectly; the DOJ rule's test is 50% or more. (15 U.S.C. 9901(c)(2)(B); 28 CFR 202.211(a), [law.cornell.edu](<https://www.law.cornell.edu/uscode/text/15/9901>), read 2026-12-10)

### DOJ data rule: context for the SDKs with a DOJ-listed country in their records

The DOJ rule (28 CFR part 202) prohibits or restricts certain covered data transactions (data brokerage, and vendor, employment and investment agreements) that give a country of concern or a covered person access to government-related data or bulk U.S. sensitive personal data (202.210, 202.301, 202.401). It regulates transactions by U.S. persons, not the data an app holds. The prohibitions and restrictions apply to a U.S. person who knowingly engages in such a transaction (202.301(a), 202.401(a)). The rule gives an SDK example: a U.S. company's app contains software development kits that the company knowingly installed or approved, and they transfer or give access to such data to a country of concern or covered person-owned social media app for targeted advertising; the rule treats this as data brokerage that it prohibits (202.214(b)(7)). Data brokerage does not include a vendor agreement (202.214(a)). Which kind of transaction, if any, an SDK in your app involves is a legal question sdklens does not answer. "Bulk" is the rule's own definition: data meeting the amounts below at any point in the preceding 12 months, whether through a single covered data transaction or aggregated across covered data transactions involving the same U.S. person and the same foreign person or covered person (202.205). **sdklens cannot see transactions, counterparties or volumes, so this does not say that the rule applies to your app or that a threshold is met. Consult counsel.** (28 CFR 202.205, [ecfr.gov](<https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.205>), read 2026-12-03)

| Kind of data | "Bulk" means more than | What the build shows |
|---|---|---|
| Precise geolocation data (202.242: within 1,000 meters) | 1,000 U.S. devices | permissions reach it: Precise location |
| Biometric identifiers (202.204) | 1,000 U.S. persons | no permission in the build maps to it. No permission maps to biometric identifiers on their own; camera and microphone access are listed under data reach. |
| Personal health data (202.241) | 10,000 U.S. persons | no permission in the build maps to it |
| Personal financial data (202.240) | 10,000 U.S. persons | no permission in the build maps to it |
| Covered personal identifiers (202.212) | 100,000 U.S. persons | permissions reach it: Advertising ID (can be used for cross-app tracking). SDKs that use the network typically receive the device's IP address, and many receive device or advertising identifiers. These are listed identifiers (202.234(c), (e), (g)); linked to another listed identifier or to sensitive data they are covered personal identifiers (202.212(a)), subject to the exclusions in 202.212(b) (for example a network-based identifier linked only to other such data as necessary to provide a telecommunications, networking or similar service). A build cannot rule this out. |

- Combined data: a set holding more than one of these categories, or a listed identifier linked to another category, counts as bulk when any one data type reaches the lowest threshold among them. (28 CFR 202.205(g))
- Government-related data (precise geolocation in areas on the Government-Related Location Data List, or sensitive personal data marketed as linked to current or recent former U.S. Government employees or contractors, or former senior officials) is covered regardless of volume. (28 CFR 202.222)
- Human 'omic data has its own thresholds (more than 1,000 U.S. persons; human genomic data more than 100). App permissions do not reach it, so sdklens does not check for it. (28 CFR 202.205(a))
- The rule prohibits data brokerage with a country of concern or covered person (202.301). It also prohibits data brokerage with any other foreign person, unless the U.S. person contractually requires that foreign person not to pass the same data on through data brokerage to a country of concern or covered person, and reports any known or suspected breach of that requirement (202.302). It prohibits transactions giving a country of concern or covered person access to bulk human 'omic data or to biospecimens from which it could be derived (202.303). It allows vendor, employment and investment agreements only under security requirements (202.401), and exempts some transactions (subpart E). The Attorney General can designate covered persons (subpart G); sdklens does not check designations. (28 CFR 202.301-202.303; 202.401; part 202 subparts E and G)

## US government lists

- These lists are separate from the country lists and never change the owner-chain country status. sdklens ties a company to a list entry only through a hand-written link in its registry, with sources and a written reason; it never matches names automatically, so a company not shown here may still be on a list. A company is checked when current facts name it as owner, parent, ultimate parent, data controller or publisher. Appearing on a list does not by itself mean that using an SDK is unlawful: what a listing means depends on the list, the facts and the law, which sdklens does not assess. This is evidence for review, not legal advice.
- **Commerce Entity List** (15 CFR Part 744, Supplement No. 4; [ecfr.gov](<https://www.ecfr.gov/current/title-15/subtitle-B/chapter-VII/subchapter-C/part-744/appendix-Supplement%20No.%204%20to%20Part%20744>), read 2026-12-02, as of 2026-12-01): A list of foreign companies, organisations and people for which exporting, re-exporting or transferring (in-country) items subject to the US Export Administration Regulations to them needs a licence from the Commerce Department's Bureau of Industry and Security; each entry states the licence requirement and the review policy for applications. The requirement concerns items going to the listed party. It does not by itself forbid buying from the party or using its products. Entries are added and changed by rules published in the Federal Register. A BIS interim final rule of 2025-09-30 (the Affiliates Rule) would apply Entity List restrictions to any entity owned 50 percent or more by one or more listed entities. That rule is suspended: it was stayed on 2025-11-10 and the suspension now runs through 2027-01-10. While it is suspended, a company that is not itself on the list is not covered just because a listed party owns it. sdklens does not apply that rule.
- **FCC Covered List** (Secure and Trusted Communications Networks Act of 2019 (47 U.S.C. 1601); 47 CFR 1.50002; [docs.fcc.gov](<https://docs.fcc.gov/public/attachments/DA-26-870A1.pdf>), read 2026-12-03, as of 2026-08-20): A list of communications equipment and services that US national security agencies have determined pose an unacceptable risk to US national security or to the security and safety of US persons. Its entries name equipment and services, not companies as such: some by who produces or provides them (for example 'Telecommunications equipment produced or provided by Huawei Technologies Company'), some by class (for example routers produced in a foreign country). The list says a named producer or provider includes its subsidiaries and affiliates. FCC rules tie limits to it, for example on using FCC-administered Universal Service Fund support for listed equipment or services and on FCC authorisation of listed equipment. The FCC publishes updates in public notices. sdklens has not matched any registry company against this list yet, so it shows no Covered List match for any SDK, including SDKs from companies the list names. No match here does not mean a company is absent from the list.
- **OFAC SDN List** (31 CFR Chapter V; [sanctionssearch.ofac.treas.gov](<https://sanctionssearch.ofac.treas.gov/>), read 2026-12-02, as of 2026-12-02): A list kept by the Treasury Department's Office of Foreign Assets Control of people and companies whose property and interests in property that are in the United States or in the possession or control of US persons are blocked under US sanctions programmes; US persons are generally prohibited from dealing with them unless OFAC authorises it (for example by a general licence). Each entry names the programmes it is listed under. Under OFAC's 50 Percent Rule, a company owned 50 percent or more by blocked persons is blocked too even when it is not listed; sdklens does not apply that rule.
- **OFAC non-SDN Consolidated Sanctions List** (31 CFR Chapter V; [sanctionssearch.ofac.treas.gov](<https://sanctionssearch.ofac.treas.gov/>), read 2026-12-02, as of 2026-11-04): OFAC's sanctions lists other than the SDN List, published together. Their restrictions are narrower than blocking and differ by list, as each entry's programme tags show. Two appear here. The Non-SDN Chinese Military-Industrial Complex Companies List (NS-CMIC List; tag CMIC-EO13959, under Executive Order 13959 as amended by Executive Order 14032) restricts US persons from buying or selling publicly traded securities of the listed companies (and securities derived from or designed to give exposure to them); it does not block property or bar other dealings. The Sectoral Sanctions Identifications List (tag UKRAINE-EO13662) names companies in sectors of Russia's economy that OFAC has made subject to a directive under Executive Order 13662. What is restricted depends on the directive each entry names: Directive 1, for example, covers dealings in certain new debt or new equity of the company, and Directive 4 covers providing goods, services or technology for certain deepwater, Arctic offshore or shale oil projects. A record can also carry directive listings under Executive Order 14024.
- **Section 1260H list** (Section 1260H of Pub. L. 116-283, as amended (10 U.S.C. 113 note); [federalregister.gov](<https://www.federalregister.gov/documents/2026/06/10/2026-11571/notice-of-availability-of-designation-of-chinese-military-companies>), read 2026-12-15, as of 2026-06-10): A list of companies the Defense Department has determined to be 'Chinese military companies' operating directly or indirectly in the United States. The law requires a new list every year until the end of 2030. Other laws tie limits on what the department itself may buy to this list. It does not by itself forbid anyone from using a listed company's software. Several listed companies dispute their listing, and some have sued.

## Children's data: rule context

This report lists SDKs from other companies and their settings that matter for children's data: settings their vendors document for children or COPPA, and general data-collection switches, told apart in the Purpose column. It does not decide whether your app is directed to children, whether a company is a 'third party' under COPPA, or whether any rule applies to your app. A vendor's setting changes what its SDK does; it does not replace your own notices, parental consent, written assurances from the vendor or retention policy (see the rule text).

Other SDKs from the registry found in the app: JPush (Jiguang push SDK) (push; found), Sentry SDK (crash; found).

These SDKs are not ad, analytics or attribution SDKs, but they are code from other companies in the app. sdklens does not see what they collect or send. Check each vendor's documentation for the data its SDK can receive (for example device identifiers, IP address or location), and whether that is a disclosure under the rule text below.

- COPPA's rule binds operators of websites or online services directed to children, and operators with actual knowledge that they collect or maintain personal information from a child. (16 CFR 312.3, [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.3>), read 2026-12-03)
- For such operators, the amended rule (effective 2025-06-23; compliance required by 2026-04-22) says an operator must give the parent the option to consent to the collection and use of the child's personal information without consenting to its disclosure to third parties, unless the disclosure is integral to the website or online service, and must obtain separate verifiable parental consent to such disclosure. (16 CFR 312.5(a)(2); 90 FR 16918, [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.5>), read 2026-12-03)
- No consent is needed where an operator collects a persistent identifier and no other personal information, and uses it only to support the internal operations of the website or online service (with notice under 312.4(d)(3)). (16 CFR 312.5(c)(7), [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.5>), read 2026-12-03)
- In the rule, a child is an individual under the age of 13. Personal information includes a persistent identifier that can be used to recognize a user over time and across different websites or online services, such as an IP address or a unique device identifier. A third party is any person other than (1) an operator of the website or online service, and (2) a person who provides support for its internal operations and does not use or disclose the information for any other purpose. (16 CFR 312.2, [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.2>), read 2026-12-03)
- The direct notice to the parent must give the identities or specific categories of the third parties the operator discloses personal information to, and the purposes of the disclosure. The online notice must give the identities and specific categories of any such third parties and the purposes, and the operator's data retention policy. (16 CFR 312.4(c)(1)(iv), (d)(2), [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.4>), read 2026-12-10)
- Before allowing other operators, service providers or third parties to collect or maintain personal information from children on its behalf, or releasing children's personal information to them, the operator must take reasonable steps to determine that they can maintain its confidentiality, security and integrity, and must obtain written assurances that they will. (16 CFR 312.8(c), [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.8>), read 2026-12-10)
- Personal information collected online from a child may be kept only as long as reasonably necessary for the purpose it was collected for, and never indefinitely. The operator must have a written data retention policy. (16 CFR 312.10, [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.10>), read 2026-12-10)

## How to read this report

- **Detection confidence** says how sure sdklens is that an SDK is in the app: high when strong evidence comes from two independent sources (for example the app's code and the project's lock file), medium from one source, low (shown as *possible*) when only weak hints were seen, such as a name in a string or a `<queries>` entry. *Set up only* means the app's manifest, Info.plist or a privacy manifest names the SDK (a setup key, a component whose class is not in the code, a URL scheme, app query or tracking domain) but its code was not seen: the app is set up for it, which does not show the SDK is in the app; such clues never raise the confidence of an SDK found by its code.
- **Fact confidence** says how strong the source of an ownership fact is: high for a regulator filing or a current LEI record, medium for the company's own site, low for news and other secondary sources. Low-confidence and news facts are shown as reported, not confirmed, and never set an owner-chain country status.
- Can reach, not sends: data reach comes from permissions and declarations, not from watching the app run.

---

Checked: example-weather.apk (sha256 2d10434695f5f7aa71522f7896707585be1718871c62102d9d31bb97922f8d6f).

sdklens 0.1.1; registry 2026.12.22 (sha256 c1b2fa0874fd, 254 SDKs); scanned 2026-12-22T19:47:17Z in 0.202 s; scan complete. Facts reflect their sources as of the dates shown; a source last checked more than 12 months before the scan is marked. sdklens is not affiliated with or endorsed by any SDK vendor or government; names are used only to identify the SDKs. Registry data under CC-BY-4.0; credit it as "sdklens registry, https://github.com/msr2604/mobile-sdklens".

To report a wrong or outdated fact: [CORRECTIONS.md](<https://github.com/msr2604/mobile-sdklens/blob/main/CORRECTIONS.md>), or open a [registry correction issue](<https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml>).
