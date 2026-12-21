# sdklens scan: com.example.weather

> **Not legal advice; evidence for review.** A scan reads the finished app without running it. It shows which SDKs from the registry are in the app, not what data is sent. SDKs that are not in the registry are not named.

- App: android, version 1.2.3 (42); input apk (`example-weather.apk`)

## In short

- **3 SDKs** from other companies found.
- 🔴 **A country in the owner's or a parent's records is on a chosen list:** JPush (Jiguang push SDK) (CN).
- 🟡 **Not fully assessed (owner or parent not recorded):** Sentry SDK.
- 🔵 **No listed country recorded (not a clearance):** Google Mobile Ads SDK (AdMob).
- 📊 **Recorded ownership stake to check:** JPush (Jiguang push SDK).
- 🧒 **Kids:** 1 ad, analytics or attribution SDK. 1 setting differs from the more protective value in the vendor's docs; 2 could not be read from the build.

This is evidence to review, not a legal answer. [How to read this report](<https://github.com/msr2604/mobile-sdklens/blob/main/docs/read-a-report.md>).

## What to do next

1. Review the ownership records of JPush (Jiguang push SDK) (which company, which rule, which source) with counsel, and confirm the vendor's current corporate structure in its contract.
2. Ask the vendor of Sentry SDK about the owner or parent company, which the registry does not record.
3. Check the settings of Sentry SDK whose value differs from the more protective value in the vendor's docs, if your app is directed to children or has child users.
4. Confirm in source how the settings of Google Mobile Ads SDK (AdMob) and Sentry SDK are made: some are set in code or were not found in the build.
5. Check which server Sentry SDK is set up to send data to: an SDK that can be self-hosted may send data to a server the app maker runs, so its owner's country may not say where data goes.

## SDKs

| SDK | Category | Detection | Owner (owner's countries) | Owner-chain country status | Settings |
|---|---|---|---|---|---|
| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | found (medium) | Google LLC (US) | no listed country recorded (not a clearance) | 2 in code or not visible |
| JPush (Jiguang push SDK) (`jpush`) | push | found (medium) | 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.) (CN); Aurora Mobile Limited (CN, KY) | on a chosen list | none documented in the registry |
| Sentry SDK (`sentry`) | crash | found (medium) | Functional Software, Inc. (US) | parent not recorded | 2 checked (1 differ), 3 not found |

## SDKs to look at

### JPush (Jiguang push SDK)

- Found, confidence medium.
- Ownership records: owner 深圳市和讯华谷信息技术有限公司 (Shenzhen Hexun Huagu Information Technology Co., Ltd.); owner Aurora Mobile Limited; parent Aurora Mobile Limited; ultimate parent Aurora Mobile Limited.
- Status: **a country of the owner or one of its parents is on a chosen list**.
- Recorded stake to check: 76.2% of voting power (Weidong Luo, in Aurora Mobile Limited).

### Sentry SDK

- Found, confidence medium.
- Ownership records: owner Functional Software, Inc.
- Status: **owner's country is not on a chosen list; parent company or its country not recorded**.
- Setting `io.sentry.send-default-pii` is `true`; the more protective value in the vendor's docs is `false`.

The other 1 SDK in the table need no extra look here.

## What the app can reach

Data reach comes from the permissions the whole app asks for. The build merges the permissions of every library into one manifest, so a scan of the finished app cannot tell which SDK uses which permission.

| Data | From | Attributed to |
|---|---|---|
| Precise location | android.permission.ACCESS\_FINE\_LOCATION | the app |
| Advertising ID (can be used for cross-app tracking) | com.google.android.gms.permission.AD\_ID | the app |

- Age-signal APIs: Google Play Age Signals API: not found. Found means the library or entitlement is present, not that the app uses the signal or meets any law; not found is not a violation.

## Questions to ask

For your counsel and your vendors. They follow from what the scan found; they are not findings, and sdklens does not answer them.

- **JPush (Jiguang push SDK):** Which company do you contract with for this SDK? Is it organized under the laws of a country of concern, does it have its principal place of business there, or is it 50% or more owned by such persons? Is it on the DOJ Covered Persons List? (28 CFR 202.211(a); 202.701)
- **JPush (Jiguang push SDK):** Does the owner provide this SDK as goods or services under an agreement with you (a vendor agreement)? If so, are the security requirements, the data compliance program, the yearly audit and the 10-year records in place? (28 CFR 202.258; 202.401; 202.1001; 202.1002; 202.1101)
- **JPush (Jiguang push SDK):** Who holds the recorded stake, and where is that holder domiciled, headquartered or organized? PADFA's test is a stake of at least 20 percent held directly or indirectly; the DOJ rule's test is 50% or more. (15 U.S.C. 9901(c)(2)(B); 28 CFR 202.211(a))

## More

- Every fact with its source and date, the evidence for each SDK, and the rule text (country lists, ownership tests, DOJ thresholds, US government lists, COPPA): run the scan with `--full`, or read the JSON.
- [The rules in plain words](<https://github.com/msr2604/mobile-sdklens/blob/main/docs/why.md>) · [What a scan cannot see](<https://github.com/msr2604/mobile-sdklens/blob/main/docs/limits.md>)

---

Checked: example-weather.apk (sha256 3052718aaa42d6c1b02cab67fda0e50acc2f79580fe63a0871a54a8a5ebb1722).

sdklens 0.1.0; registry 2026.12.16 (sha256 1e05fdb4ae57, 254 SDKs); scanned 2026-12-21T07:39:42Z in 0.187 s; scan complete. Facts reflect their sources as of the dates shown; a source last checked more than 12 months before the scan is marked. sdklens is not affiliated with or endorsed by any SDK vendor or government; names are used only to identify the SDKs. Registry data under CC-BY-4.0; credit it as "sdklens registry, https://github.com/msr2604/mobile-sdklens".

To report a wrong or outdated fact: [CORRECTIONS.md](<https://github.com/msr2604/mobile-sdklens/blob/main/CORRECTIONS.md>), or open a [registry correction issue](<https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml>).
