# 📊 Detection accuracy: method and full results

The short version is in [Accuracy](accuracy.md). This page has every table and how each number was made.

> **In short** (sdklens 0.1.1, registry 2026.12.22, measured 2026-12-23)
>
> | Test set | Precision | Recall |
> |---|---|---|
> | 54 SDKs in plain synthetic Android apps | **100%** (54/54) | **100%** (54/54) |
> | Same SDKs after R8 shrinking | **100%** (51/51) | **94%** (51/54) |
> | 31 real F-Droid apps (false-positive control) | **100%** (4/4; 0 false positives) | 4 of 5 shipped SDKs |
> | Real store apps | not measured yet ([why](#real-store-apps-the-first-hand-check)) | not measured yet |
>
> The R8 figure includes Facebook, which this benchmark first missed and whose signals were then
> added ([issue 1](#issues-found)). Before that it was 50/54 (93%).
>
> Synthetic apps are not real apps, and the intervals below are indicative. Every limit is at
> the [end of this page](#limits-of-these-numbers).

How often sdklens finds the SDKs that are really in an app, and how often it names SDKs that
are not. Measured on 2026-12-23 with sdklens 0.1.1 and registry 2026.12.22 (APKs built 2026-12-02).
Every table here was made again that day; the counts are the same as on 2026-12-15. The lock-file
table had been older than this page said: its scans were from 2026-12-02. Its numbers did not change.

Two ground truths are used, because neither is enough alone:

1. **Synthetic Android apps** (primary, [mobile-sdklens-bench](https://github.com/msr2604/mobile-sdklens-bench)): 177 APKs built on purpose with 54 registry
   SDKs (ads, attribution, analytics, crash, push, payments and others) at pinned versions,
   with and without R8. The answer is known exactly. The apps are small and have no real app
   code.
2. **The F-Droid corpus** (31 real FOSS apps): a false-positive control. It has almost no
   commercial SDKs, so it cannot measure recall for the SDKs that matter most.

A small iOS bundle-structure test is added at the end. How the apps were made, and every
limit, is in the [benchmark README](https://github.com/msr2604/mobile-sdklens-bench#readme).

Intervals are Wilson 95% intervals. A "miss" is a declared SDK with no finding at any level.
The units are not independent: the same 54 SDKs appear in the plain, r8 and r8agg variants and
again in the mixes. So the intervals are indicative and too narrow, not exact. Counted once per
SDK (n=54), recall after R8 is 51/54 = 0.944 [0.85, 0.98]: 51 SDKs were found in at least one R8
app; 50/54 = 0.926 [0.82, 0.97] were found in every R8 app they were built into.

## Synthetic Android apps (54 commercial and OSS SDKs)

The benchmark builds every APK without Gradle: the SDK's AAR/JAR and runtime dependencies from Maven
Central, Google Maven and vendor repositories (Pangle, Mintegral, Huawei, Getui), a one-Activity
app that calls each SDK's init method, `aapt2`, D8 or R8 9.5.34, `apksigner`. 177 APKs:

| Kind | APKs | What |
|---|---|---|
| single | 126 | one SDK; `plain` (no shrinking) and `r8` for all 54, `r8agg` for the first 18 |
| multi | 40 | 20 seeded mixes of 3 to 6 SDKs plus one non-tracker library; plain and r8 |
| negative | 8 | okhttp, Glide, AppCompat alone and together; plain and r8 |
| decoy | 3 | app code in look-alike packages (see below) |

SDKs covered, by registry category: ads 14 (AdMob, UMP, AppLovin, Unity Ads, ironSource/LevelPlay,
Yandex Mobile Ads, myTarget, Pangle, Mintegral, Tencent GDT, Liftoff/Vungle, InMobi, Chartboost,
DT FairBid), analytics 13, crash 8, push 7, attribution 5, payments 2, other 2, auth, social and
platform 1 each. With registry 2026.12.22, 19 of the 54 have a country on the DOJ list (28 CFR
202.601) somewhere in their registry facts, for any company, date, confidence or source. For 18
of them that country is in the owner chain and sets the origin report's status (`listed` or
`review`). For the other one it does not: Mintegral's is only in companies outside the owner
chain and in history. Mintegral's status is still `review`: those countries are listed to check,
and a recorded 20.17% stake, held through a company owned by one in China, meets PADFA's 20%
test.
These counts change as the registry changes; `origin_counts.py` in the benchmark repository recomputes them from the
same code the report uses. Exact versions are in its `sdks.toml`; every SDK's init call
compiled against its pinned version.

### Overall

TP: declared SDK found. FN: declared SDK not found. FP: a finding for an SDK that is neither
declared nor pulled in by the build's dependencies.

| apps | variant | APKs | TP | FN | FP | precision [95% CI] | recall [95% CI] |
|---|---|---|---|---|---|---|---|
| single | plain | 54 | 54 | 0 | 0 | 54/54 = 1.000 [0.93, 1.00] | 54/54 = 1.000 [0.93, 1.00] |
| single | r8 | 54 | 51 | 3 | 0 | 51/51 = 1.000 [0.93, 1.00] | 51/54 = 0.944 [0.85, 0.98] |
| single | r8agg | 18 | 17 | 1 | 0 | 17/17 = 1.000 [0.82, 1.00] | 17/18 = 0.944 [0.74, 0.99] |
| single | all | 126 | 122 | 4 | 0 | 122/122 = 1.000 [0.97, 1.00] | 122/126 = 0.968 [0.92, 0.99] |
| multi | plain | 20 | 94 | 0 | 0 | 94/94 = 1.000 [0.96, 1.00] | 94/94 = 1.000 [0.96, 1.00] |
| multi | r8 | 20 | 88 | 6 | 0 | 88/88 = 1.000 [0.96, 1.00] | 88/94 = 0.936 [0.87, 0.97] |
| multi | all | 40 | 182 | 6 | 0 | 182/182 = 1.000 [0.98, 1.00] | 182/188 = 0.968 [0.93, 0.99] |
| all | plain | 74 | 148 | 0 | 0 | 148/148 = 1.000 [0.97, 1.00] | 148/148 = 1.000 [0.97, 1.00] |
| all | r8 | 74 | 139 | 9 | 0 | 139/139 = 1.000 [0.97, 1.00] | 139/148 = 0.939 [0.89, 0.97] |
| all | r8agg | 18 | 17 | 1 | 0 | 17/17 = 1.000 [0.82, 1.00] | 17/18 = 0.944 [0.74, 0.99] |
| all | all | 166 | 304 | 10 | 0 | 304/304 = 1.000 [0.99, 1.00] | 304/314 = 0.968 [0.94, 0.98] |

Without shrinking, every SDK was found in every app. With R8, 10 of 166 declared SDK instances
were missed; all are explained below (issues 2 and 3). The aggressive variant (`-repackageclasses ''
-allowaccessmodification -overloadaggressively`) gave exactly the same findings and evidence
kinds as plain R8 for all 18 SDKs it was run on, because what survives R8 is what keep rules and
the manifest keep, and those names are not repackaged; it was not run for the other 36.

Recall after R8 by the share of classes R8 renamed in the app:

| renamed classes | declared SDKs found |
|---|---|
| under 50% | 65/68 |
| 50 to 80% | 40/42 |
| 80 to 90% | 11/11 |
| 90% and more | 40/45 |

### Confidence levels

| level | findings | precision [95% CI] | by variant |
|---|---|---|---|
| HIGH | 0 | n/a |  |
| MEDIUM | 430 | 430/430 = 1.000 [0.99, 1.00] | plain 208, r8 194, r8agg 28 |
| LOW | 0 | n/a |  |

This 1.000 is measured on synthetic apps that contain little besides the SDKs the registry
chose, plus 11 negative and decoy apps. It is not a real-world precision. For false positives in
real apps, see the F-Droid control below.

Every finding in a binary-only Android scan is MEDIUM: by design (`core/confidence.py`) all
Android binary evidence is one origin, so HIGH needs a second, independent origin such as a lock
file. So the binary scans can only test that MEDIUM is precise (430/430, including the transitive
SDKs below), not that the levels are ordered. No LOW finding occurred.

With a synthetic `gradle.lockfile` listing exactly the resolved dependencies (`evaluate.py source`):

| variant | declared SDKs | HIGH | MEDIUM | LOW | only in source (not seen in the APK) | missed |
|---|---|---|---|---|---|---|
| plain | 54 | 54 | 0 | 0 | 0 | 0 |
| r8 | 54 | 51 | 0 | 0 | 3 | 0 |

Binary plus lock file gives HIGH for every SDK seen in the APK. The 3 SDKs that R8 left no trace
of are reported by the comparison as "only in source", not as findings. These lock files list
what was built, so they confirm the levels rather than test them.

### SDKs in the build that were not declared

Some SDKs bring other registry SDKs as dependencies, or compile one into their own library: ad
SDKs ship IAB Open Measurement as `com.iab.omid.library.<partner>`. The benchmark lists these by
hand (`in_build.toml`), from the pinned files and not from the registry. Finding these is
correct, but they were not asked for.

30 of the 430 findings are IAB Open Measurement copies of this kind. Until 2026-12-13 the
benchmark counted them as false positives, which would make precision 400/430 = 0.930. From then
until 2026-12-23 it used the registry's own package names to decide what was in an app, so a wrong
registry entry could have been scored as right. With the hand-made list the counts are the same.

| SDK | variant | found / in build |
|---|---|---|
| firebase_messaging | plain | 2/2 |
| firebase_messaging | r8 | 2/2 |
| firebase_messaging | r8agg | 1/1 |
| google_ads_identifier | plain | 22/22 |
| google_ads_identifier | r8 | 22/22 |
| google_ads_identifier | r8agg | 4/4 |
| google_sign_in | plain | 3/3 |
| google_sign_in | r8 | 3/3 |
| google_ump | plain | 3/3 |
| google_ump | r8 | 3/3 |
| google_ump | r8agg | 1/1 |
| iab_open_measurement | plain | 19/19 |
| iab_open_measurement | r8 | 15/19 |
| iab_open_measurement | r8agg | 2/3 |
| mytracker | plain | 2/2 |
| mytracker | r8 | 2/2 |
| play_integrity | plain | 3/3 |
| play_integrity | r8 | 3/3 |
| play_integrity | r8agg | 1/1 |
| tiktok_business_sdk | plain | 2/2 |
| tiktok_business_sdk | r8 | 2/2 |
| yandex_appmetrica | plain | 1/1 |
| yandex_appmetrica | r8 | 1/1 |
| yandex_appmetrica | r8agg | 1/1 |
| yandex_varioqub | plain | 2/2 |
| yandex_varioqub | r8 | 2/2 |
| yandex_varioqub | r8agg | 1/1 |

After R8, `google_ads_identifier` and `google_ump` are often found from their
`*.properties` version files alone, with their code removed by R8. sdklens reports them because
the library was packaged; whether the app uses them cannot be told from that file.

### Per SDK

Cells: found / built (confidence counts: M = MEDIUM). "Evidence kinds left after R8" lists what
carried the finding in R8 builds. "init" is how the synthetic app calls the SDK: `snippet` means
it runs the SDK's init code from `sdks.toml`; `class-ref` would mean that code did not
compile and the app only references one SDK class (no SDK needed this). Sentry has 2 plain
builds but 1 R8 build because its second plain build is `decoy-prefix-sentry-plain`, and the
decoy apps are built plain only.

| SDK | plain | R8 | R8 aggressive | evidence kinds left after R8 | version exact | init |
|---|---|---|---|---|---|---|
| adjust | 1/1 (M1) | 1/1 (M1) | 1/1 (M1) | class_prefix, manifest_component | 0/3, 3 none | snippet |
| airship | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component, meta_data | 0/6, 6 none | snippet |
| alipay_sdk | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component | 0/4, 4 none | snippet |
| amplitude | 1/1 (M1) | 1/1 (M1) | 1/1 (M1) | class_prefix | 0/3, 3 none | snippet |
| applovin | 4/4 (M4) | 4/4 (M4) | 1/1 (M1) | class_prefix, manifest_component, native_lib | 0/9, 9 none | snippet |
| appsflyer | 3/3 (M3) | 3/3 (M3) | 1/1 (M1) | class_prefix | 0/7, 7 none | snippet |
| baidu_location | 3/3 (M3) | 3/3 (M3) | 0/0 | native_lib | 0/6, 6 none | snippet |
| branch | 4/4 (M4) | 0/4 | 0/1 | - | 0/4, 4 none | snippet |
| braze | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component | 0/6, 6 none | snippet |
| bugsnag | 2/2 (M2) | 2/2 (M2) | 1/1 (M1) | class_prefix, manifest_component, native_lib | 0/5, 5 none | snippet |
| bytedance_applog | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component, meta_data | 0/6, 6 none | snippet |
| chartboost | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component | 0/6, 6 none | snippet |
| clevertap | 6/6 (M6) | 6/6 (M6) | 0/0 | class_prefix, manifest_component | 0/12, 12 none | snippet |
| countly | 4/4 (M4) | 4/4 (M4) | 0/0 | class_prefix, manifest_component | 0/8, 8 none | snippet |
| datadog_rum | 4/4 (M4) | 4/4 (M4) | 1/1 (M1) | class_prefix, manifest_component | 0/9, 9 none | snippet |
| digital_turbine_fyber | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component, maven_artifact | 0/6, 6 none | snippet |
| facebook_sdk | 1/1 (M1) | 1/1 (M1) | 1/1 (M1) | manifest_component | 0/3, 3 none | snippet |
| firebase_analytics | 2/2 (M2) | 2/2 (M2) | 1/1 (M1) | manifest_component, meta_data, version_file | 5/5 | snippet |
| firebase_crashlytics | 1/1 (M1) | 1/1 (M1) | 1/1 (M1) | class_prefix, meta_data | 0/3, 3 none | snippet |
| flurry | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component | 0/6, 6 none | snippet |
| gaode_amap_location | 2/2 (M2) | 0/2 | 0/0 | - | 0/2, 2 none | snippet |
| getui | 5/5 (M5) | 5/5 (M5) | 0/0 | class_prefix, manifest_component, meta_data | 0/10, 10 none | snippet |
| google_mobile_ads | 3/3 (M3) | 3/3 (M3) | 1/1 (M1) | class_prefix, manifest_component, meta_data, version_file | 7/7 | snippet |
| google_ump | 2/2 (M2) | 2/2 (M2) | 1/1 (M1) | version_file | 5/5 | snippet |
| heap | 1/1 (M1) | 1/1 (M1) | 0/0 | class_prefix, manifest_component | 0/2, 2 none | snippet |
| huawei_hms_core | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component, meta_data | 0/4, 4 none | snippet |
| inmobi | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component | 0/6, 6 none | snippet |
| instabug | 6/6 (M6) | 6/6 (M6) | 0/0 | class_prefix, manifest_component | 0/12, 12 none | snippet |
| ironsource | 3/3 (M3) | 3/3 (M3) | 1/1 (M1) | class_prefix, manifest_component, maven_artifact | 0/7, 7 none | snippet |
| jpush | 4/4 (M4) | 4/4 (M4) | 0/0 | class_prefix, manifest_component | 0/8, 8 none | snippet |
| kochava | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix | 0/4, 4 none | snippet |
| liftoff_vungle | 4/4 (M4) | 4/4 (M4) | 0/0 | class_prefix, manifest_component | 0/8, 8 none | snippet |
| microsoft_app_center | 5/5 (M5) | 5/5 (M5) | 0/0 | class_prefix | 0/10, 10 none | snippet |
| microsoft_clarity | 4/4 (M4) | 4/4 (M4) | 0/0 | class_prefix, manifest_component | 0/8, 8 none | snippet |
| mintegral | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component | 0/4, 4 none | snippet |
| mixpanel | 2/2 (M2) | 1/2 (M1) | 1/1 (M1) | class_prefix | 0/4, 4 none | snippet |
| mytarget | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component | 0/4, 4 none | snippet |
| mytracker | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix | 0/6, 6 none | snippet |
| new_relic | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component | 0/6, 6 none | snippet |
| onesignal | 2/2 (M2) | 2/2 (M2) | 1/1 (M1) | class_prefix, manifest_component, meta_data | 0/5, 5 none | snippet |
| pangle | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component, maven_artifact | 0/4, 4 none | snippet |
| posthog | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, maven_artifact | 0/4, 4 none | snippet |
| pushwoosh | 4/4 (M4) | 4/4 (M4) | 0/0 | class_prefix, manifest_component | 0/8, 8 none | snippet |
| revenuecat | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component, meta_data | 0/4, 4 none | snippet |
| sensors_data | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component, meta_data | 0/6, 6 none | snippet |
| sentry | 2/2 (M2) | 1/1 (M1) | 1/1 (M1) | class_prefix, manifest_component, maven_artifact, native_lib | 0/4, 4 none | snippet |
| tencent_bugly | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, native_lib | 0/4, 4 none | snippet |
| tencent_gdt | 3/3 (M3) | 3/3 (M3) | 0/0 | class_prefix, manifest_component | 0/6, 6 none | snippet |
| umeng | 2/2 (M2) | 0/2 | 0/0 | - | 0/2, 2 none | snippet |
| unity_ads | 1/1 (M1) | 1/1 (M1) | 1/1 (M1) | class_prefix, manifest_component, meta_data | 0/3, 3 none | snippet |
| vk_sdk | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix, manifest_component | 0/4, 4 none | snippet |
| wechat_open_sdk | 2/2 (M2) | 2/2 (M2) | 0/0 | class_prefix | 0/4, 4 none | snippet |
| yandex_appmetrica | 4/4 (M4) | 4/4 (M4) | 0/0 | class_prefix, manifest_component, maven_artifact | 0/8, 8 none | snippet |
| yandex_mobile_ads | 2/2 (M2) | 2/2 (M2) | 1/1 (M1) | class_prefix, manifest_component, maven_artifact | 0/5, 5 none | snippet |

### Version detection

| outcome | count |
|---|---|
| exact | 17/305 = 0.056 [0.04, 0.09] |
| none reported | 288 |
| different | 0 |

No version was ever wrong, but only Google SDKs (AdMob, UMP, Firebase Analytics) state one: they
ship `<artifact>.properties` files. None of the other 51 SDKs ship a `META-INF/*.version` or
properties file with a version, so sdklens reports no version for them on Android, with or
without R8 (issue 6). The Google Play SDK Index files that seven of them ship name the Maven
artifact but hold only a token, and no registry SDK's artifact has a `pom.properties`, so
neither changes this.

### Negative and decoy apps

`decoy-own-plain`: the app's package is `com.example.sentrylike`, with app classes under
`com.example.sentrylike.appsflyer`. `decoy-prefix-plain`: app classes in 12 packages that share
a string prefix, not a package prefix, with registry SDKs (`io.sentryx.client`,
`com.applovinx.core`, `com.adjust.sdkx.util`, `com.my.targeting.engine`, `com.qq.ex.widget`,
`com.umengx.helper`, `com.flurryx.metrics`, `com.igexinx.push`, `com.mixpanelx.events`,
`com.appsflyerx.tools`, `com.bugsnagger.log`, `com.onesignalx.notify`).
`decoy-prefix-sentry-plain` adds the real Sentry SDK to the same app.

| APK | libraries | declared SDKs | decoy packages | findings |
|---|---|---|---|---|
| decoy-own-plain | okhttp | - | 2 | none |
| decoy-prefix-plain | okhttp | - | 12 | none |
| decoy-prefix-sentry-plain | - | sentry | 12 | sentry (medium) |
| neg-appcompat-plain | appcompat | - | 0 | none |
| neg-appcompat-r8 | appcompat | - | 0 | none |
| neg-glide-plain | glide | - | 0 | none |
| neg-glide-r8 | glide | - | 0 | none |
| neg-libs-plain | okhttp, glide, appcompat | - | 0 | none |
| neg-libs-r8 | okhttp, glide, appcompat | - | 0 | none |
| neg-okhttp-plain | okhttp | - | 0 | none |
| neg-okhttp-r8 | okhttp | - | 0 | none |

No false positive in 11 negative and decoy apps, and none in the 166 SDK apps.

### Exodus-style detection on the same APKs

Exodus Privacy's tracker code signatures (428 with a code signature; a copy dated 2026-11-06,
read locally and not stored in this repository, ODbL) matched against the class names in each
APK's DEX files, as Exodus does. Only SDKs for which Exodus has a tracker are counted.

This is a check of one matching rule, not of Exodus. The comparison uses our own
re-implementation of Exodus's code-signature matching, not the Exodus tool, which also uses
network signatures. The decoy apps were written for this test, to probe string-prefix matching.

**Most of the gap comes from old signatures.** For four SDKs (AppMetrica, Liftoff/Vungle, Braze and
Kochava) the Exodus list names older packages than the versions built here use. The benchmark
builds only recent versions, so it cannot show where those signatures still work. Without these
four, both find every SDK in plain apps, and the difference after R8 is small.

| SDKs | variant | declared SDKs with an Exodus tracker | sdklens recall | Exodus-style recall |
|---|---|---|---|---|
| all | plain | 119 | 119/119 = 1.000 [0.97, 1.00] | 106/119 = 0.891 [0.82, 0.94] |
| all | r8 | 119 | 110/119 = 0.924 [0.86, 0.96] | 93/119 = 0.782 [0.70, 0.85] |
| all | r8agg | 16 | 15/16 = 0.938 [0.72, 0.99] | 14/16 = 0.875 [0.64, 0.97] |
| without the four | plain | 106 | 106/106 = 1.000 [0.97, 1.00] | 106/106 = 1.000 [0.97, 1.00] |
| without the four | r8 | 106 | 97/106 = 0.915 [0.85, 0.95] | 93/106 = 0.877 [0.80, 0.93] |
| without the four | r8agg | 16 | 15/16 = 0.938 [0.72, 0.99] | 14/16 = 0.875 [0.64, 0.97] |

Ten of the 54 SDKs have no tracker in the list and are not compared: Alipay, ByteDance AppLog,
Datadog, Getui, Google UMP, Microsoft Clarity, PostHog, RevenueCat, Tencent GDT and WeChat.

Exodus-style trackers named in single-SDK apps that are not the SDK in the build (APKs, all
variants). IAB Open Measurement, which Exodus names in many ad SDK apps, is no longer here: its
code is compiled into those SDKs, so it is in the build.

| SDK built | Exodus tracker reported | APKs |
|---|---|---|
| bytedance_applog | Pangle | 2 |
| google_mobile_ads | Google Firebase Analytics | 1 |
| yandex_mobile_ads | AppMonet | 3 |

Exodus-style hits on negative/decoy apps: decoy-prefix-plain: Adjust, AppLovin (MAX and SparkLabs), AppsFlyer, Bugsnag, Flurry, MixPanel, OneSignal, Sentry, myTarget, decoy-prefix-sentry-plain: Adjust, AppLovin (MAX and SparkLabs), AppsFlyer, Bugsnag, Flurry, MixPanel, OneSignal, Sentry, myTarget


## F-Droid corpus (31 FOSS apps): false-positive control

`fdroid_eval.py` (benchmark repository). The corpus itself is not published, so others cannot
repeat this test exactly. It is 31 F-Droid packages, listed in the corpus's
`manifest.json`, which the script reads; this page gives totals only, not findings per named
app. Expected SDKs are the registry SDKs whose `lockfile_names` match a
dependency the app ships (runtime or transitive, not removed by the F-Droid recipe).

| | Count |
|---|---|
| Apps | 31 (13 native, 6 Flutter, 6 React Native, 2 KMP, 2 Capacitor, 2 Cordova) |
| Findings | 4, all MEDIUM, in 3 apps: sentry 2, matomo 1, countly 1 |
| Found and declared | 4 |
| Found but not declared (false positives) | **0** |
| Declared in another flavour or removed by F-Droid, correctly absent | 8 (sentry 1, firebase_analytics 2, firebase_crashlytics 2, revenuecat 1, google_mobile_ads 1, google_ump 1) |
| Declared and shipped, not found | 2, see below |

Precision on this corpus: 4/4 = 1.00 [0.51, 1.00]. The interval is wide because there are only
4 true positives; it is a check that sdklens does not invent SDKs in ordinary apps (14 of the
31 have more than 40% of their classes renamed by R8), not a precision estimate for commercial
SDKs.

The two declared-but-not-found entries:

- **One native app**: a corpus truth error. The store's build recipe removes the SDK's module,
  but our truth file still listed the dependency. The APK has none of the SDK's code.
- **One React Native app**: a probable real miss, still open. The SDK is a JavaScript-only
  dependency in that build. sdklens names npm packages in a bundle only from module paths and
  error strings, which release bundles mostly drop, and the registry has no field for weak
  string signals such as a vendor's network endpoint. Reading endpoints as low evidence is
  future work.

We do not describe the apps further: findings about a specific app go to its maintainers
privately, not into this document.

### Framework package recovery (same corpus)

Packages that sdklens names from Flutter and React Native files, compared with the app's
declared dependencies and lock files. (The 4 Capacitor and Cordova apps in the corpus still get
their native SDKs scanned, but sdklens no longer reads their plugin lists.)

| Framework (apps) | Packages named: strong / weak | Strong ones in declared or lock files | Weak ones in declared or lock files | Recall of declared runtime packages |
|---|---|---|---|---|
| Flutter (6) | 501 / 0 | 501/501 | - | 222/247 = 0.90 |
| React Native (6) | 16 / 33 | 16/16 | 29/33 | 37/245 = 0.15 |
| KMP (2) | 0 | - | - | - |

What a named package is, is always right when the evidence is strong (517/517). Recall is high
for Flutter (the Dart snapshot keeps `package:` URIs) and low for React Native (release bundles
drop module paths).

## iOS: bundle-structure test (not a linking test)

`ios_bundles.py` (benchmark repository). Vendor dynamic frameworks (device slice) were copied into a synthetic
`.app` folder with an Info.plist and **no main executable**. Nothing was linked; statically
linked SDKs are not tested. This measures only what sdklens reads from embedded framework
bundles.

| SDK (version) | Frameworks | Found | Confidence | Version reported | Evidence kinds |
|---|---|---|---|---|---|
| AppsFlyer (7.0.4) | AppsFlyerLib | yes | MEDIUM | 7.0.4 | framework_bundle, objc_class, swift_module, tracking_domain |
| Adjust (5.8.2) | AdjustSdk | yes | MEDIUM | 5.8.2 | framework_bundle, objc_class, tracking_domain |
| Facebook (19.0.1) | FBSDKCoreKit, FBSDKCoreKit_Basics, FBAEMKit | yes | MEDIUM | 19.0.1 | framework_bundle, linked_library, objc_class, swift_module, tracking_domain |
| Bugsnag (7.1.0) | Bugsnag | yes | MEDIUM | 7.1.0 | framework_bundle, objc_class |
| OneSignal (5.8.1) | OneSignalCore, OneSignalFramework | yes | MEDIUM | none | framework_bundle, linked_library, objc_class, swift_module |

All five were found, alone and together in one app, with no other SDK named, and all 8 privacy
manifests were read. Four versions are exact and OneSignal's is reported as unknown (its
frameworks state `1.0` and `1`); all five are MEDIUM, since nothing outside the vendors' own
frameworks refers to them (issues 4 and 5, fixed). Before the fixes three versions read `1.0`
and Facebook and OneSignal were HIGH.

## Real store apps: the first hand-check

**This check is not used as an accuracy figure.** It is described here so nobody has to wonder
what happened to it.

**What was done (2026-12-13, registry 2026.12.13).** From the apps of a study of free store apps
with at least one listed or review finding, 50 were drawn at random (25 per store). One person
answered yes, no or unsure for each such finding in them (129 findings for 37 SDKs) and for each
owner, parent, stake and country fact of 69 SDKs (635 facts, each shown with its source link). A
second person did the same for 36 findings and 243 facts. Every answer was "yes".

**Why it does not count.**

- **Too fast.** The first person took about 25 minutes for 764 answers, the second about 5
  minutes for 279. Nobody can read a source in two seconds.
- **The wrong question.** The check looked for the names the scan had reported in the app's
  files. A finding resting on a leftover manifest line passes that test even when the app holds
  none of the SDK's code. 6 of the 72 Android findings rested only on manifest lines, and the 15
  low-confidence iOS findings only on settings, and all were answered "yes".
- **Hints.** An AI pre-check had re-read the sources first and flagged 59 of 615 claims as partly
  or not supported. The registry was corrected where needed, and the first person saw the flags.

**What changed because of it (2026-12-15).** A component that the manifest declares but no code
defines, and a `<meta-data>` key on its own, are now set-up clues: *possible*, never *found*. In
100 real apps this moved 44 of 1,128 findings from found to possible, 25 of them in three packed
apps, which the scan now says it could not read.

**What comes next.** A slower check by two people: open the source of each fact, look for the
SDK's classes or libraries for each finding, log the time, and mix in some false items to see
whether they are caught.

## Issues found

1. **Facebook SDK missed after R8 (fixed in the registry).** `facebook-core` keeps no
   `com.facebook.appevents` names under R8, and the registry's manifest signals
   (`FacebookActivity`, `com.facebook.sdk.ApplicationId`) are not in facebook-core. The AAR's own
   manifest declares `com.facebook.internal.FacebookInitProvider`,
   `com.facebook.CurrentAccessTokenExpirationBroadcastReceiver` and
   `com.facebook.AuthenticationTokenManager$CurrentAuthenticationTokenChangedBroadcastReceiver`
   (facebook-core 19.0.1). They were added to `facebook_sdk.toml`; R8 recall for Facebook went
   from 0/2 to 2/2, with no new false positive.
2. **SDKs that leave nothing after R8 unless the app follows the setup guide** (9 of the 10
   misses):
   - Branch 5.22.0: the AAR manifest is empty and its consumer rules keep no `io.branch` class.
     Real apps must add `io.branch.sdk.BranchKey` to their manifest, which the registry already
     lists; the synthetic app does not. Missed in 4 of 4 R8 apps and in r8agg.
   - Umeng common 10.0.2 and AMap location 11.3.101: plain JARs, so no manifest and no consumer
     rules. The vendors' guides ask apps to add keep rules (and, for AMap, the
     `com.amap.api.location.APSService` service, which the registry lists).
   With the synthetic lock file all three are reported as "only in source". Added since, none of
   which the synthetic apps contain, so the numbers above do not change: Umeng's
   `UMENG_APPKEY` and `UMENG_CHANNEL` meta-data (read by `UMUtils` in common 10.0.2; its
   integration guide refers to an appkey and channel set in `AndroidManifest.xml`), and AMap's
   `libapssdk.so`, which the location jar carries under `lib/<abi>/` (the benchmark does not
   package native libraries from plain jars). AMap's `com.amap.api.v2.apikey` is not used: every
   AMap SDK reads it and the registry has only the location SDK, so it would name the location
   SDK in a map-only app. Branch's `io.branch.sdk.BranchKey` was already listed. Keys the app
   adds stay in the `android_library` origin (see `core/confidence.py`), so they give MEDIUM at
   most; a key left after the dependency is dropped would be a false positive.
3. **Detections that rest on a few unrenamed classes after R8** (fragile): Mixpanel (3 classes,
   no manifest entries, consumer rules only `-dontwarn`) was found in 1 of 2 R8 apps and missed
   in `multi19-r8`; App Center (1 class), Bugly (1), Kochava (4) and Crashlytics (2, now also its
   `ComponentDiscoveryService` registrar meta-data) were found, but only because R8 happened to
   keep a name. AppsFlyer, Amplitude, PostHog, myTracker and WeChat also rest on class names
   alone after R8, with more classes kept. Checked since in the artifacts: Bugly ships
   `libBugly_Native.so` (now in the registry; it carries Bugly in all its R8 apps alongside the
   one class), PostHog an SDK Index file (issue 6). Mixpanel 8.13.0, App Center 5.0.6 and
   Kochava 5.7.1 ship no manifest components, native libraries, version or SDK Index files;
   App Center's and Kochava's consumer rules keep some class names, Mixpanel's keep none, so
   Mixpanel stays fragile.
4. **iOS versions read as 1.0 (fixed).** AppsFlyerLib 7.0.4, FBSDKCoreKit 19.0.1 and
   OneSignalCore 5.8.1 all have `CFBundleShortVersionString = 1.0` in the framework Info.plist;
   AppsFlyer and Facebook put the real version in `CFBundleVersion` (OneSignal has `1`). sdklens
   reported 1.0. Now a placeholder short version (`1`, `1.0`, `0.0.0` and the like) gives way to
   a `CFBundleVersion` that looks like a dotted release, and otherwise the version is unknown:
   7.0.4, 19.0.1 and none for OneSignal. A real release `1.0` is now reported as unknown too.
5. **iOS HIGH from one vendor's own frameworks (fixed).** Facebook and OneSignal reached HIGH in
   an app with no main executable, from `FBSDKCoreKit` linking `FBAEMKit` and
   `FBSDKCoreKit_Basics` (and `OneSignalFramework` linking `OneSignalCore`). These frameworks
   ship in one vendor release, so they are correlated evidence of one SDK. Now every framework,
   dylib and resource bundle that the registry gives an SDK is one origin
   (`ios:FBAEMKit+FBSDKCoreKit+FBSDKCoreKit_Basics`); code in another binary (the app's
   executable defining or importing the SDK's classes) is still a second one. Both are MEDIUM.
6. **No version for 51 of 54 Android SDKs (SDK Index files now read; versions still
   missing).** Commercial SDKs do not ship `META-INF/<group>_<artifact>.version`. Seven of them
   (ironSource mediation and ad-quality, Sentry replay, Yandex Mobile Ads, AppMetrica, PostHog,
   DT FairBid, Pangle) ship Google Play SDK Index files,
   `META-INF/<group path>/<artifact>/verification.properties`. Each holds a comment naming
   `group:artifact` and a token, no version (checked in all eight in the Maven cache). They are
   packaged as Java resources and survive R8. sdklens now reads them as `maven_artifact`
   evidence, matched through the registry's `maven:` names (Pangle's file says
   `com.pangle.global:pag-sdk` although its Maven artifact is `pag-sdk-ad`). They are in the
   same `android_library` origin as the classes, since they sit in the same jar, so they change
   no level. On this benchmark they add evidence to 7 SDKs and change no count, because none of
   the missed SDKs ships one; they would keep those 7 found if R8 removed every class name. On
   the F-Droid corpus they add evidence to the two Sentry findings, and the 5 other
   SDK Index files there (kotlinx-serialization, AboutLibraries, Landscapist) match no registry
   SDK.
7. **Exodus-style matching over-matches on string prefixes** (our re-implementation of its
   code-signature rule; see above). On the decoy app, written for this test, it named 9
   trackers (Adjust, AppLovin, AppsFlyer, Bugsnag, Flurry, Mixpanel, OneSignal, Sentry,
   myTarget) from look-alike packages such as `com.applovinx.core`; sdklens named none. It also
   names Pangle in ByteDance AppLog apps (signature `com.bytedance`) and Firebase Analytics in an
   AdMob app (`com.google.android.gms.measurement.`, which AdMob depends on). Its "IAB Open
   Measurement" hits in 9 ad SDKs are real: those SDKs bundle the OM SDK, which the registry now
   lists too.
8. **Benchmark-side bug found and fixed:** the first manifest merger kept only the first copy of a
   component declared by several libraries, losing Firebase's per-library registrar meta-data
   (Crashlytics then had no manifest evidence). 71 APKs were rebuilt; all numbers above are from
   the rebuilt set.
9. **Tooling note:** the benchmark scans with `reports = []` (`scan-config.toml`)
   because reports do not change findings.

## Limits of these numbers

For the synthetic and F-Droid sets:

- **Synthetic apps are not real apps.** Each calls one init method per SDK. Real apps call more
  of the SDK, and add manifest entries the SDK's setup guide asks for (API keys in
  `<meta-data>`, services, keep rules copied from the vendor's docs). The synthetic apps add none
  of that, so the R8 numbers are a lower bound for apps that follow vendor setup guides, and
  three of the misses (Branch, Umeng, AMap location) come from exactly that.
- **No obfuscation beyond R8.** One R8 version (9.5.34), full mode, with library consumer rules
  and a small default rule set. No ProGuard, DexGuard, string encryption, packers or
  hand-written `-repackageclasses` setups in real apps.
- **Library resources are not compiled.** Manifest attributes pointing at library resources are
  dropped and no R classes exist. sdklens does not read resources, so this should not change
  findings, but it is a difference from real builds.
- **Our own manifest merger and resolver**, not AGP's and Gradle's. The first run of the merger
  kept only the first copy of a component declared by several libraries (it lost Firebase's
  per-library `ComponentDiscoveryService` registrars); it was fixed and the 71 affected APKs
  rebuilt before the numbers above.
- **Binary-only Android scans are MEDIUM at most by design** (`core/confidence.py`), so the
  per-level table can only check MEDIUM; HIGH appears only with a lock file, and the synthetic
  lock files list exactly what was built, so they confirm rather than test.
- **iOS static linking is untested**, and the iOS test has no app binary: no app-to-framework
  links, no classes in the main executable.
- **Server-side settings are unseen.** sdklens reads what is in the app. Which SDK features are
  on, and what data is sent, can be decided by the vendor's server.
- **54 SDKs, one version each.** The registry has 254 SDKs; only these 54 have benchmark apps. Of the 77
  SDKs the benchmark was planned for, the other 23 are not on public Maven repositories (Baidu Mobile Ads, Sigmob, Kuaishou, TalkingData, ShareSDK, Xiaomi, OPPO, vivo
  and QQ SDKs ship as vendor downloads), or were too large (Yandex MapKit), or are KMP-only.
  Version accuracy is measured on one version per SDK.
- The F-Droid corpus truth comes from build files read by regex, and Gradle transitive
  dependencies were not resolved there.
