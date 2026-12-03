# sdklens scan: com.example.weather

> **Not legal advice; evidence for review.** sdklens reads the finished app without running it. It shows which SDKs are present and what the app can reach, not what runs or what data is sent. Code renamed by a shrinker (R8 or ProGuard), loaded at run time, or inside parts listed as unreadable can be missed. Owner facts come from the registry, each with its source and date.

- App: android, version 1.2.3 (42); input apk (`example-weather.apk`)

## Summary

- **SDKs:** 3 from the registry: 3 found, 0 possible (weak evidence only). By category: ads 1, crash 1, push 1. Detection confidence: high 0, medium 3, low 0.
- **Owner countries** (rule set: owner, parent and ultimate parent; incorporation and headquarters; lists: DOJ 28 CFR 202.601 list, PADFA list): 1 with a country on a chosen list, 1 not on a chosen list, 1 parent not recorded, 0 owner not recorded.
- **US government lists** (separate from owner countries; lists: Commerce Entity List, FCC Covered List, OFAC SDN List, OFAC non-SDN Consolidated Sanctions List): 0 SDK(s) with a company in their ownership records linked to an entry on a chosen list.
- **Kids:** 1 ad, analytics, attribution or tracking SDK(s). Settings: 0 checked in the build (0 at the more protective value per the vendor's docs, 0 differ), 0 not found in the build, 2 set in code or not visible.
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

| SDK | Category | Detection | Owner (owner's countries) | Owner-country status | Settings |
|---|---|---|---|---|---|
| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | found (medium) | Google LLC (US) | not on a chosen list | 2 in code or not visible |
| JPush (Jiguang push SDK) (`jpush`) | push | found (medium) | 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.) (CN); Aurora Mobile Limited (CN, KY) | on a chosen list | none documented in the registry |
| Sentry SDK (`sentry`) | crash | found (medium) | Functional Software, Inc. (US) | parent not recorded | 2 checked (1 differ), 3 not found |

## Details

### Google Mobile Ads SDK (AdMob) (`google_mobile_ads`)

- Detection: **found**, confidence medium (independent sources: android\_library). Version: not visible in the build.
- Evidence: class\_prefix `com.google.android.gms.ads` in `classes.dex` (2 classes in 1 packages); manifest\_component `com.google.android.gms.ads.AdActivity` in `AndroidManifest.xml` (\<activity\>); meta\_data `com.google.android.gms.ads.APPLICATION_ID` in `AndroidManifest.xml <application>` (ca-app-pub-0000000000000000\~0000000000).
- Owner-country status: **no country recorded for the owner or its parents is on a chosen list**.
- Owner: Google LLC. Source: [policies.google.com](<https://policies.google.com/terms?hl=en&gl=us>) (vendor site, read 2026-12-01, fact confidence medium); [developers.google.com](<https://developers.google.com/admob/terms>) (vendor site, read 2026-12-01, fact confidence medium).
  - Incorporated: US (United States) (Google LLC and Alphabet Inc. (Delaware)). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18>) (lei registry, read 2026-12-01, reported as of 2026-09-17, fact confidence high).
- Parent: Alphabet Inc. (Google LLC). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/googexhibit2101q42025.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
  - HQ: US (United States) (Alphabet Inc.). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18>) (lei registry, read 2026-12-01, reported as of 2026-09-17, fact confidence high).
- Ultimate parent: Alphabet Inc. (Google LLC). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45/ultimate-parent>) (lei registry, read 2026-12-01, reported as of 2025-05-05, fact confidence high).
- Countries by rule: owner incorporation US; owner HQ not recorded; parent incorporation not recorded; parent HQ US; ultimate parent incorporation not recorded; ultimate parent HQ US.

| Setting | Key | Purpose | Status | Value | More protective value (vendor docs) |
|---|---|---|---|---|---|
| [Child age treatment for ad requests](<https://developers.google.com/admob/android/targeting>) | `setAgeRestrictedTreatment` | child-directed | set in code: not visible in a built app | - | `AgeRestrictedTreatment.CHILD` |
| [Child-directed treatment tag (deprecated)](<https://developers.google.com/admob/android/targeting>) | `setTagForChildDirectedTreatment` | child-directed | set in code: not visible in a built app | - | `TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE` |

### JPush (Jiguang push SDK) (`jpush`)

- Detection: **found**, confidence medium (independent sources: android\_library). Version: not visible in the build.
- Evidence: class\_prefix `cn.jpush.android.api` in `classes.dex` (1 classes in 1 packages).
- Owner-country status: **a country in the owner chain is on a chosen list**.
- Owner: 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.). Source: [jiguang.cn](<https://www.jiguang.cn/license/privacy>) (vendor site, read 2026-12-01, fact confidence medium).
  - Incorporated: CN (China), **on the DOJ 28 CFR 202.601 list and PADFA list** (Shenzhen Hexun Huagu (operating entity)). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231xex8d1.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
- Owner: Aurora Mobile Limited (Jiguang developer services (group level)). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-02, reported as of 2025-12-31, fact confidence high).
  - Incorporated: KY (Cayman Islands) (Aurora Mobile Limited (holding company)). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231xex8d1.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
  - HQ: CN (China), **on the DOJ 28 CFR 202.601 list and PADFA list** (Aurora Mobile Limited). Source: [data.sec.gov](<https://data.sec.gov/submissions/CIK0001737339.json>) (official filing, read 2026-12-01, fact confidence high).
- Parent: Aurora Mobile Limited (Shenzhen Hexun Huagu; control by contracts (VIE), not shares). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high); [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231xex8d1.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
- Ultimate parent: Aurora Mobile Limited (control by contracts (VIE), not shares). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
- Ownership: 76.2% of voting power (Weidong Luo, in Aurora Mobile Limited). Source: [sec.gov](<https://www.sec.gov/Archives/edgar/data/1737339/000110465926035657/jg-20251231x20f.htm>) (official filing, read 2026-12-01, reported as of 2025-12-31, fact confidence high).
- Countries by rule: owner incorporation CN, KY; owner HQ CN; parent incorporation KY; parent HQ CN; ultimate parent incorporation KY; ultimate parent HQ CN.
- Control by contracts (VIE) for Shenzhen Hexun Huagu: Aurora Mobile Limited controls Shenzhen Hexun Huagu through contracts, not shares. Other entities in this chain may be held by shares.
- Settings: no documented settings in the registry for this SDK.

### Sentry SDK (`sentry`)

- Detection: **found**, confidence medium (independent sources: android\_library). Version: not visible in the build.
- Evidence: class\_prefix `io.sentry` in `classes.dex` (2 classes in 2 packages); manifest\_component `io.sentry.android.core.SentryInitProvider` in `AndroidManifest.xml` (\<provider\>); meta\_data `io.sentry.auto-init` in `AndroidManifest.xml <application>` (false); and 1 more (see the JSON).
- Owner-country status: **owner's country is not on a chosen list; parent company or its country not recorded**.
- Owner: Functional Software, Inc. Source: [sentry.io](<https://sentry.io/terms/>) (vendor site, read 2026-12-01, fact confidence medium); [sentry.io](<https://sentry.io/privacy/>) (vendor site, read 2026-12-01, fact confidence medium).
  - Incorporated: US (United States) (Functional Software, Inc. (Delaware)). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50>) (lei registry, read 2026-12-01, reported as of 2026-01-12, fact confidence high).
  - HQ: US (United States) (Functional Software, Inc.). Source: [api.gleif.org](<https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50>) (lei registry, read 2026-12-01, reported as of 2026-01-12, fact confidence high).
- Countries by rule: owner incorporation US; owner HQ US; parent incorporation none recorded; parent HQ none recorded; ultimate parent incorporation none recorded; ultimate parent HQ none recorded.
- Hosting: This SDK can send data to a server the app maker runs; the owner's country may not say where data goes. Source: [develop.sentry.dev](<https://develop.sentry.dev/self-hosted/>).

| Setting | Key | Purpose | Status | Value | More protective value (vendor docs) |
|---|---|---|---|---|---|
| [Send default PII (deprecated; replaced by Data Collection)](<https://docs.sentry.io/platforms/android/configuration/options/#sendDefaultPii>) | `io.sentry.send-default-pii` | data collection | setting found; value differs from the more protective value per the vendor's docs | `true` | `false` |
| [Data Collection: user info](<https://docs.sentry.io/platforms/android/configuration/options/#dataCollection>) | `io.sentry.data-collection.user-info` | data collection | not found in build (the SDK's default applies; default not recorded) | - | `false` |
| [Automatic SDK initialization](<https://docs.sentry.io/platforms/android/manual-setup/>) | `io.sentry.auto-init` | data collection | setting found, at the more protective value per the vendor's docs. This setting turns automatic start on or off. With automatic start off, the app may still start the SDK in its own code; check the code. | `false` | `false` |
| [Session Replay: mask all text](<https://docs.sentry.io/platforms/android/session-replay/>) | `io.sentry.session-replay.mask-all-text` | data collection | not found in build (the SDK's default applies; default not recorded) | - | `true` |
| [Session Replay: mask all images](<https://docs.sentry.io/platforms/android/session-replay/>) | `io.sentry.session-replay.mask-all-images` | data collection | not found in build (the SDK's default applies; default not recorded) | - | `true` |

## What the app can reach

Data reach comes from the permissions the whole app asks for. The build merges the permissions of every library into one manifest, so a scan of the finished app cannot tell which SDK uses which permission.

| Data | From | Attributed to |
|---|---|---|
| Precise location | android.permission.ACCESS\_FINE\_LOCATION | the app |
| Advertising ID (can be used for cross-app tracking) | com.google.android.gms.permission.AD\_ID | the app |

- Age-signal APIs: Google Play Age Signals API: not found.

## Country lists and rules

- DOJ 28 CFR 202.601 list (28 CFR 202.601; 202.208, [ecfr.gov](<https://www.ecfr.gov/current/title-28/chapter-I/part-202/subpart-F>)): CN, HK, MO, CU, IR, KP, RU, VE. The DOJ rule's countries of concern: China, Cuba, Iran, North Korea, Russia and Venezuela (202.601). 202.208 defines China to include the Hong Kong and Macau Special Administrative Regions.
- PADFA list (15 U.S.C. 9901(c)(4); 10 U.S.C. 4872(f)(2), [law.cornell.edu](<https://www.law.cornell.edu/uscode/text/15/9901>)): CN, RU, IR, KP. PADFA's foreign adversary countries are those specified in 10 U.S.C. 4872(d)(2) (15 U.S.C. 9901(c)(4)); after Pub. L. 118-159 that list is at 4872(f)(2): North Korea, China, Russia and Iran. PADFA bars data brokers from making Americans' personally identifiable sensitive data available to these countries or entities they control (15 U.S.C. 9901(a)); it does not by itself regulate using an SDK.
- Default rule set: a country counts when it is the country of incorporation or headquarters of the owner, a parent or the ultimate parent, from current facts that are not low confidence and not news.

- Under the DOJ rule, a covered person includes a foreign person that is an entity 50% or more owned, directly or indirectly, individually or in the aggregate, by countries of concern or covered persons, or that is organized or chartered under the laws of, or has its principal place of business in, a country of concern (28 CFR 202.211(a)(1)-(2)). An entity organized solely under the laws of the United States is a U.S. person, not a covered person, whoever owns it (202.256). The rule also covers certain individuals (employees or contractors of such entities, and people primarily resident in a country of concern) and persons the Attorney General designates (202.211(a)(3)-(5)); sdklens does not check residence or designations.
- Under PADFA, 'controlled by a foreign adversary' covers a foreign person domiciled in, headquartered in, with its principal place of business in, or organized under the laws of a listed country; an entity in which such foreign persons directly or indirectly own at least a 20 percent stake; and a person subject to the direction or control of either (15 U.S.C. 9901(c)(2)). PADFA's prohibition applies to data brokers (9901(a)); service providers, and entities whose product or service is not the data, are excluded from that term (9901(c)(3)(B)).
- Percentages are shown as each source states them (equity, voting power or registered capital). They are not a covered-person or foreign-adversary-control determination; that depends on facts the registry does not hold. Consult counsel.

### DOJ data rule: context for the SDKs on the DOJ list

The DOJ rule (28 CFR part 202) prohibits or restricts certain covered data transactions (data brokerage, and vendor, employment and investment agreements) that give a country of concern or a covered person access to government-related data or bulk U.S. sensitive personal data (202.210, 202.301, 202.401). It regulates transactions by U.S. persons, not the data an app holds. "Bulk" is the rule's own definition: data meeting the amounts below at any point in the preceding 12 months, whether through a single covered data transaction or aggregated across covered data transactions involving the same U.S. person and the same foreign person or covered person (202.205). **sdklens cannot see transactions, counterparties or volumes, so this does not say that the rule applies to your app or that a threshold is met. Consult counsel.** (28 CFR 202.205, [ecfr.gov](<https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.205>), read 2026-12-02)

| Kind of data | "Bulk" means more than | What the build shows |
|---|---|---|
| Precise geolocation data (202.242: within 1,000 meters) | 1,000 U.S. devices | permissions reach it: Precise location |
| Biometric identifiers (202.204) | 1,000 U.S. persons | no permission in the build maps to it. No permission maps to biometric identifiers on their own; camera and microphone access are listed under data reach. |
| Personal health data (202.241) | 10,000 U.S. persons | no permission in the build maps to it |
| Personal financial data (202.240) | 10,000 U.S. persons | no permission in the build maps to it |
| Covered personal identifiers (202.212) | 100,000 U.S. persons | permissions reach it: Advertising ID (can be used for cross-app tracking). SDKs that use the network typically receive the device's IP address, and many receive device or advertising identifiers. These are listed identifiers (202.234(c), (e), (g)); linked to another listed identifier or to sensitive data they are covered personal identifiers (202.212). A build cannot rule this out. |

- Combined data: a set holding more than one of these categories, or a listed identifier linked to another category, counts as bulk when any one data type reaches the lowest threshold among them. (28 CFR 202.205(g))
- Government-related data (precise geolocation in areas on the Government-Related Location Data List, or sensitive personal data marketed as linked to current or recent former U.S. Government employees or contractors, or former senior officials) is covered regardless of volume. (28 CFR 202.222)
- Human 'omic data has its own thresholds (more than 1,000 U.S. persons; human genomic data more than 100). App permissions do not reach it, so sdklens does not check for it. (28 CFR 202.205(a))
- The rule prohibits some covered data transactions (data brokerage, 202.301; onward transfers, 202.302; transactions giving access to bulk human 'omic data or biospecimens, 202.303), allows vendor, employment and investment agreements only under security requirements (202.401), and exempts some transactions (subpart E). The Attorney General can designate covered persons (subpart G); sdklens does not check designations. (28 CFR 202.301-202.303; 202.401; part 202 subparts E and G)

## US government lists

- These lists are separate from the country lists and never change the owner-country status. sdklens ties a company to a list entry only through a hand-reviewed link in its registry, with sources and a written reason; it never matches names automatically, so a company not shown here may still be on a list. A company is checked when current facts name it as owner, parent, ultimate parent, data controller or publisher. Appearing on a list does not by itself mean that using an SDK is unlawful: what a listing means depends on the list, the facts and the law, which sdklens does not assess. This is evidence for review, not legal advice.
- **Commerce Entity List** (15 CFR Part 744, Supplement No. 4; [ecfr.gov](<https://www.ecfr.gov/current/title-15/subtitle-B/chapter-VII/subchapter-C/part-744/appendix-Supplement%20No.%204%20to%20Part%20744>), read 2026-12-02, as of 2026-12-01): A list of foreign companies, organisations and people for which exporting, re-exporting or transferring (in-country) items subject to the US Export Administration Regulations to them needs a licence from the Commerce Department's Bureau of Industry and Security; each entry states the licence requirement and the review policy for applications. The requirement concerns items going to the listed party. It does not by itself forbid buying from the party or using its products. Entries are added and changed by rules published in the Federal Register.
- **FCC Covered List** (Secure and Trusted Communications Networks Act of 2019 (47 U.S.C. 1601); 47 CFR 1.50002; [docs.fcc.gov](<https://docs.fcc.gov/public/attachments/DA-26-870A1.pdf>), read 2026-12-02, as of 2026-08-20): A list of communications equipment and services that US national security agencies have determined pose an unacceptable risk to US national security or to the security and safety of US persons. It names equipment and services (often by the company that makes or provides them), not companies as such. FCC rules tie limits to it, for example on using FCC-administered Universal Service Fund support for listed equipment or services and on FCC authorisation of listed equipment. The FCC publishes updates in public notices.
- **OFAC SDN List** (31 CFR Chapter V; [sanctionssearch.ofac.treas.gov](<https://sanctionssearch.ofac.treas.gov/>), read 2026-12-02, as of 2026-12-02): A list kept by the Treasury Department's Office of Foreign Assets Control of people and companies whose property and interests in property that are in the United States or in the possession or control of US persons are blocked under US sanctions programmes; US persons are generally prohibited from dealing with them unless OFAC authorises it (for example by a general licence). Each entry names the programmes it is listed under. Under OFAC's 50 Percent Rule, a company owned 50 percent or more by blocked persons is blocked too even when it is not listed; sdklens does not apply that rule.
- **OFAC non-SDN Consolidated Sanctions List** (31 CFR Chapter V; [sanctionssearch.ofac.treas.gov](<https://sanctionssearch.ofac.treas.gov/>), read 2026-12-02, as of 2026-11-04): OFAC's sanctions lists other than the SDN List, published together. Their restrictions are narrower than blocking and differ by list, as each entry's programme tags show. Two appear here. The Non-SDN Chinese Military-Industrial Complex Companies List (NS-CMIC List; tag CMIC-EO13959, under Executive Order 13959 as amended by Executive Order 14032) restricts US persons from buying or selling publicly traded securities of the listed companies (and securities derived from or designed to give exposure to them); it does not block property or bar other dealings. The Sectoral Sanctions Identifications List (tag UKRAINE-EO13662) restricts dealings in certain new debt or equity of the listed companies, as the directive named in each entry describes.

## Children's data: rule context

This report lists third parties and their settings that matter for children's data: settings their vendors document for children or COPPA, and general data-collection switches, told apart in the Purpose column. It does not decide whether your app is directed to children or whether any rule applies to it.

- COPPA's rule binds operators of websites or online services directed to children, and operators with actual knowledge that they collect or maintain personal information from a child. (16 CFR 312.3, [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.3>))
- For such operators, the amended rule (effective 2025-06-23; compliance required by 2026-04-22) says an operator must give the parent the option to consent to the collection and use of the child's personal information without consenting to its disclosure to third parties, unless the disclosure is integral to the website or online service, and must obtain separate verifiable parental consent to such disclosure. (16 CFR 312.5(a)(2); 90 FR 16918, [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.5>))
- No consent is needed where an operator collects a persistent identifier and no other personal information, and uses it only to support the internal operations of the website or online service (with notice under 312.4(d)(3)). (16 CFR 312.5(c)(7), [ecfr.gov](<https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.5>))

## How to read this report

- **Detection confidence** says how sure sdklens is that an SDK is in the app: high when strong evidence comes from two independent sources (for example the app's code and the project's lock file), medium from one source, low (shown as *possible*) when only weak hints were seen, such as a name in a string or a `<queries>` entry. *Set up only* means the app's Info.plist names the SDK (a setup key, URL scheme or app query) but its code was not seen: the app is set up for it, which does not show the SDK is in the app; such clues never raise the confidence of an SDK found by its code.
- **Fact confidence** says how strong the source of an ownership fact is: high for a regulator filing or a current LEI record, medium for the company's own site, low for news and other secondary sources. Low-confidence and news facts are shown as reported, not confirmed, and never set an owner-country status.
- Can reach, not sends: data reach comes from permissions and declarations, not from watching the app run.

---

sdklens 0.1.0; registry 2026.12.4 (sha256 c97995513740, 234 SDKs); scanned 2026-12-03T02:42:44Z in 0.171 s; scan complete. Facts reflect their sources as of the dates shown; a source last checked more than 12 months before the scan is marked. sdklens is not affiliated with or endorsed by any SDK vendor or government; names are used only to identify the SDKs.

To report a wrong or outdated fact: [CORRECTIONS.md](<https://github.com/msr2604/mobile-sdklens/blob/main/CORRECTIONS.md>), or open a [registry correction issue](<https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml>).
