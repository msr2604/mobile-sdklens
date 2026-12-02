# sdklens scan: com.example.weather

- Platform: android, version 1.2.3 (42)
- Input: apk (example-weather.apk)
- sdklens 0.0.1, registry of 77 SDKs

> sdklens reads the finished app without running it. It shows which SDKs are present and what the app can reach, not what runs or what data is sent. Code renamed by a shrinker (R8 or ProGuard), loaded at run time, or inside parts listed as unreadable can be missed. Owner facts come from the registry, each with its source and date. This is evidence for review, not legal advice.

## SDKs found

| SDK | Category | Version | Confidence | Owner |
|---|---|---|---|---|
| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | unknown | high | Google LLC; Google |
| Sentry SDK (`sentry`) | crash | unknown | high | Functional Software, Inc. |

### Google Mobile Ads SDK (AdMob)

- class_prefix: `com.google.android.gms.ads` in classes.dex (1 classes in 1 packages)
- manifest_component: `com.google.android.gms.ads.AdActivity` in AndroidManifest.xml (<activity>)

Ownership, as the sources state it:

- Owner: Google LLC; Google
- Ultimate parent: Alphabet Inc.
- Countries named: US

Facts:

- owner: Google LLC - Google's consumer Terms of Service state that Google services are provided by Google LLC (Delaware, USA); the Mobile Ads SDK page states SDK use is subject to the terms governing AdMob. Source: https://policies.google.com/terms?hl=en&gl=us (vendor_site, read 2026-12-01, confidence medium).
- owner: Google - Google's developer page states: 'Your use of the Google Mobile Ads SDK is subject to the terms governing your use of AdMob.' Source: https://developers.google.com/admob/terms (vendor_site, read 2026-12-01, confidence medium). Note: This page names no legal entity; it points to the AdMob terms.
- lei: 7ZW8QJWVPR4P1J1KQY45 (Google LLC) - GLEIF lists LEI 7ZW8QJWVPR4P1J1KQY45 for GOOGLE LLC (US-DE), with direct and ultimate parent ALPHABET INC. Source: https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45/ultimate-parent (lei_registry, read 2026-12-01, confidence high).
- parent: Alphabet Inc. (Google LLC) - Alphabet's FY2025 10-K Exhibit 21.01 lists Google LLC (Delaware) as a subsidiary of Alphabet Inc. Source: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/googexhibit2101q42025.htm (official_filing, read 2026-12-01, confidence high).
- ultimate_parent: Alphabet Inc. (Google LLC) - GLEIF reports ALPHABET INC. (LEI 5493006MHB84DD0ZWV18, US-DE) as ultimate parent of GOOGLE LLC. Source: https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45/ultimate-parent (lei_registry, read 2026-12-01, confidence high).
- country_incorporation: US (Google LLC and Alphabet Inc. (Delaware)) - Google LLC and Alphabet Inc. are both registered in Delaware (US-DE) per GLEIF. Source: https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18 (lei_registry, read 2026-12-01, confidence high).
- country_hq: US (Alphabet Inc.) - GLEIF lists Alphabet Inc.'s headquarters in Mountain View, US. Source: https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18 (lei_registry, read 2026-12-01, confidence high).
- owner: Google - The FTC announced on May 21, 2010 that it closed its investigation of Google's proposed acquisition of AdMob. Source: https://www.ftc.gov/news-events/press-releases/2010/05/ftc-closes-its-investigation-google-admob-deal (government, read 2026-12-01, confidence medium). Note: Google acquired AdMob in 2010. The date is from search results; the FTC page itself was not fetched.

### Sentry SDK

- class_prefix: `io.sentry` in classes.dex (1 classes in 1 packages)
- manifest_component: `io.sentry.android.core.SentryInitProvider` in AndroidManifest.xml (<provider>)
- meta_data: `io.sentry.send-default-pii` in AndroidManifest.xml <application> (true)

Ownership, as the sources state it:

- Owner: Functional Software, Inc.
- Ultimate parent: not stated
- Countries named: US

Facts:

- owner: Functional Software, Inc. - Sentry's Terms of Service are entered into by Functional Software, Inc. d/b/a Sentry, with notices to 45 Fremont Street, 8th Floor, San Francisco, CA. Source: https://sentry.io/terms/ (vendor_site, read 2026-12-01, confidence medium).
- owner: Functional Software, Inc. - Sentry's Privacy Policy names Functional Software, Inc. d/b/a Sentry as data controller and its registered company name, with Sentry Software Netherlands B.V. as EU representative. Source: https://sentry.io/privacy/ (vendor_site, read 2026-12-01, confidence medium).
- lei: 254900HAQRSOM0F0QT50 (Functional Software, Inc.; LEI status: issued) - GLEIF lists LEI 254900HAQRSOM0F0QT50 for FUNCTIONAL SOFTWARE, INC. (trading name Sentry), jurisdiction US-DE, HQ San Francisco, status ISSUED. Source: https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50 (lei_registry, read 2026-12-01, confidence high). Note: GLEIF reports parent reporting exception NON_PUBLIC (direct and ultimate): parent data not disclosed, not 'no parent'.
- country_incorporation: US (Functional Software, Inc. (Delaware)) - Functional Software, Inc. is registered in Delaware (jurisdiction US-DE) per GLEIF. Source: https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50 (lei_registry, read 2026-12-01, confidence high).
- country_hq: US (Functional Software, Inc.) - GLEIF lists Functional Software, Inc.'s headquarters at 45 Fremont Street, San Francisco, US. Source: https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50 (lei_registry, read 2026-12-01, confidence high).

## Settings

| SDK | Setting | Key | Status | Value | Safer value | Docs |
|---|---|---|---|---|---|---|
| google_mobile_ads | Child age treatment for ad requests | `setAgeRestrictedTreatment` | not visible in the manifest; set in code | - | AgeRestrictedTreatment.CHILD | https://developers.google.com/admob/android/targeting |
| google_mobile_ads | Child-directed treatment tag (deprecated) | `setTagForChildDirectedTreatment` | not visible in the manifest; set in code | - | TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE | https://developers.google.com/admob/android/targeting |
| sentry | Send default PII (deprecated; replaced by Data Collection) | `io.sentry.send-default-pii` | set, not to the safer value | true | false | https://docs.sentry.io/platforms/android/configuration/options/#sendDefaultPii |
| sentry | Data Collection: user info | `io.sentry.data-collection.user-info` | not in the manifest (the SDK's default applies) | - | false | https://docs.sentry.io/platforms/android/configuration/options/#dataCollection |
| sentry | Automatic SDK initialization | `io.sentry.auto-init` | not in the manifest (the SDK's default applies) | - | false | https://docs.sentry.io/platforms/android/manual-setup/ |
| sentry | Session Replay: mask all text | `io.sentry.session-replay.mask-all-text` | not in the manifest (the SDK's default applies) | - | true | https://docs.sentry.io/platforms/android/session-replay/ |
| sentry | Session Replay: mask all images | `io.sentry.session-replay.mask-all-images` | not in the manifest (the SDK's default applies) | - | true | https://docs.sentry.io/platforms/android/session-replay/ |

## Age signals

- Google Play Age Signals API: not found

## Data the app can reach

Data reach comes from the permissions the whole app asks for. The build merges the permissions of every library into one manifest, so a scan of the finished app cannot tell which SDK uses which permission.

| Data | From | Attributed to |
|---|---|---|
| Precise location | android.permission.ACCESS_FINE_LOCATION | the app |

## Origin report: owners and country lists

> Evidence for review, not legal advice. Owner facts come from the sdklens registry, each with its source and the day it was read; they can be out of date. The report shows which lists name a country; it does not say that any rule applies to your app.

Country lists applied:

- DOJ 28 CFR 202.601 list (28 CFR 202.601): CN, HK, MO, CU, IR, KP, RU, VE. Source: https://www.ecfr.gov/current/title-28/chapter-I/part-202/subpart-F, retrieved 2026-12-01. The rule names China including the Hong Kong and Macau special administrative regions.
- PADFA list (15 U.S.C. 9901 note; 10 U.S.C. 4872(d)(2)): CN, RU, IR, KP. Source: https://www.law.cornell.edu/uscode/text/10/4872, retrieved 2026-12-01. PADFA uses the covered nations of 10 U.S.C. 4872(d)(2). The statute text was not re-read when this entry was written; re-check it.

### Summary

| Status | SDKs |
|---|---|
| Owner's country is on a chosen list | 0 |
| Owner's country is not on a chosen list | 2 |
| Owner or owner's country unknown | 0 |
| Sources disagree | 0 |

### Google Mobile Ads SDK (AdMob) (`google_mobile_ads`)

- Category: ads; detection confidence: high
- Status: Owner's country is not on a chosen list
- Current owner chain:
  - Owner: Google LLC. Source: https://policies.google.com/terms?hl=en&gl=us (vendor_site, read 2026-12-01, confidence medium).
  - Owner: Google. Source: https://developers.google.com/admob/terms (vendor_site, read 2026-12-01, confidence medium); https://www.ftc.gov/news-events/press-releases/2010/05/ftc-closes-its-investigation-google-admob-deal (government, read 2026-12-01, confidence medium). Note: This page names no legal entity; it points to the AdMob terms.
  - Parent: Alphabet Inc. (Google LLC). Source: https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/googexhibit2101q42025.htm (official_filing, read 2026-12-01, confidence high).
  - Ultimate parent: Alphabet Inc. (Google LLC). Source: https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45/ultimate-parent (lei_registry, read 2026-12-01, confidence high).
- Countries:
  - Country of incorporation (Google LLC and Alphabet Inc. (Delaware)) is US (United States), which is not on the DOJ 28 CFR 202.601 list or the PADFA list. Fact source: https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18 (lei_registry, read 2026-12-01, confidence high).
  - Headquarters country (Alphabet Inc.) is US (United States), which is not on the DOJ 28 CFR 202.601 list or the PADFA list. Fact source: https://api.gleif.org/api/v1/lei-records/5493006MHB84DD0ZWV18 (lei_registry, read 2026-12-01, confidence high).

### Sentry SDK (`sentry`)

- Category: crash; detection confidence: high
- Status: Owner's country is not on a chosen list
- Current owner chain:
  - Owner: Functional Software, Inc. Source: https://sentry.io/terms/ (vendor_site, read 2026-12-01, confidence medium); https://sentry.io/privacy/ (vendor_site, read 2026-12-01, confidence medium).
- Countries:
  - Country of incorporation (Functional Software, Inc. (Delaware)) is US (United States), which is not on the DOJ 28 CFR 202.601 list or the PADFA list. Fact source: https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50 (lei_registry, read 2026-12-01, confidence high).
  - Headquarters country (Functional Software, Inc.) is US (United States), which is not on the DOJ 28 CFR 202.601 list or the PADFA list. Fact source: https://api.gleif.org/api/v1/lei-records/254900HAQRSOM0F0QT50 (lei_registry, read 2026-12-01, confidence high).

### Ownership tests behind the lists

- Under the DOJ rule, a covered person includes a foreign entity that is 50% or more owned, directly or indirectly, individually or in the aggregate, by countries of concern or covered persons, or that is organized under the laws of, or has its principal place of business in, a country of concern. (28 CFR 202.211(a)(1), https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.211, retrieved 2026-12-01)
- Under PADFA, control includes an entity in which persons domiciled in, headquartered in, with their principal place of business in, or organized under the laws of a listed country directly or indirectly own at least a 20 percent stake, as well as entities subject to their direction or control. (15 U.S.C. 9901(c)(2), https://www.law.cornell.edu/uscode/text/15/9901, retrieved 2026-12-01)

The registry gives percentages only where a source states them; compare them with these tests yourself.

### The DOJ data rule in plain words

Not legal advice. The DOJ rule counts some kinds of US personal data as sensitive and sets bulk thresholds for them (28 CFR 202.205, https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.205, retrieved 2026-12-01). sdklens does not know how many users or devices your app has, so it never says whether a threshold is met.

| Kind of data | Applies if | The app can reach it | Defined in |
|---|---|---|---|
| Precise geolocation data | This applies if your app has this data on more than 1,000 US devices at any point in the preceding 12 months. | yes: Precise location | 28 CFR 202.242 (location within 1,000 meters) |
| Biometric identifiers | This applies if your app has this data on more than 1,000 US persons at any point in the preceding 12 months. | not seen. No permission maps to biometric identifiers on its own. Camera and microphone access are in the data reach list. | 28 CFR 202.204 |
| Personal health data | This applies if your app has this data on more than 10,000 US persons at any point in the preceding 12 months. | not seen | 28 CFR 202.241 |
| Personal financial data | This applies if your app has this data on more than 10,000 US persons at any point in the preceding 12 months. | not seen | 28 CFR 202.240 |
| Covered personal identifiers (for example advertising IDs and device IDs, combined with other identifiers) | This applies if your app has this data on more than 100,000 US persons at any point in the preceding 12 months. | not seen | 28 CFR 202.212 and 202.234 |

- Human 'omic data (including genomic data) has its own thresholds, but mobile app permissions do not reach it, so sdklens does not check for it. (28 CFR 202.205(a), https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.205)
- Government-related data (for example precise location in listed government areas, or data marketed as linked to US government staff) counts regardless of volume: there is no threshold. (28 CFR 202.222, https://www.ecfr.gov/current/title-28/chapter-I/part-202/section-202.222)


## Kids report: third parties and child-safety settings

> This report helps you list third parties and check their settings. It does not decide whether your app is directed to children. Evidence for review, not legal advice.

- The amended COPPA Rule needs separate verifiable parental consent before an operator discloses a child's personal information to third parties (for example for targeted advertising), unless the disclosure is integral to the service. (16 CFR 312.5(a)(2), https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312/section-312.5)
- FTC press release of January 16, 2025 announcing the final changes to the COPPA Rule, including separate consent for disclosure to third parties. (FTC press release, 2025-01-16, https://www.ftc.gov/news-events/news/press-releases/2025/01/ftc-finalizes-changes-childrens-privacy-rule-limiting-companies-ability-monetize-kids-data)

Ad, analytics, attribution and tracking SDKs found: 1. Settings: 0 not at the safer value, 0 not found in the build, 2 set in code (not visible in a built app).

### Google Mobile Ads SDK (AdMob) (`google_mobile_ads`)

- Why listed: registry category: ads
- Detection confidence: high

| Setting | Key | Status | Value | Safer value | Docs |
|---|---|---|---|---|---|
| Child age treatment for ad requests | `setAgeRestrictedTreatment` | set in code: not visible in a built app (see the docs link) | - | AgeRestrictedTreatment.CHILD | https://developers.google.com/admob/android/targeting |
| Child-directed treatment tag (deprecated) | `setTagForChildDirectedTreatment` | set in code: not visible in a built app (see the docs link) | - | TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE | https://developers.google.com/admob/android/targeting |

### Age-signal APIs

- Google Play Age Signals API: not found

### Data the app can reach that matters for children

- Precise location (from: permission; attributed to: the whole app)

Can reach, not sends: this shows what the app's permissions and declarations allow.
