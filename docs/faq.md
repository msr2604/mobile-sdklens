# ❓ Frequently asked questions

- [What does sdklens do, and what does it not do?](#what-does-sdklens-do-and-what-does-it-not-do)
- [Why does it say "can reach" and not "sends"?](#why-does-it-say-can-reach-and-not-sends)
- [How does confidence work?](#how-does-confidence-work)
- [Why is the version "unknown"?](#why-is-the-version-unknown)
- [It found nothing, or it missed an SDK. Why?](#it-found-nothing-or-it-missed-an-sdk-why)
- [What about iOS apps from the App Store?](#what-about-ios-apps-from-the-app-store)
- [Is this legal advice? Does a finding mean my app breaks the law?](#is-this-legal-advice-does-a-finding-mean-my-app-breaks-the-law)
- [US government lists](#us-government-lists)
- [Where do the ownership facts come from?](#where-do-the-ownership-facts-come-from)
- [Why is a group I think of as based in country X not shown with country X?](#why-is-a-group-i-think-of-as-based-in-country-x-not-shown-with-country-x)
- [How do I dispute a fact?](#how-do-i-dispute-a-fact)
- [Can I scan apps I did not build?](#can-i-scan-apps-i-did-not-build)
- [Is any data uploaded?](#is-any-data-uploaded)
- [Under what licence can I use the registry data?](#under-what-licence-can-i-use-the-registry-data)

## What does sdklens do, and what does it not do?

It reads an app's files, lists the third-party SDKs it can recognise, and links each one to
sourced facts about who owns it. It also shows the data the app can reach and the SDK settings
that matter for children's data.

It does not run the app, watch network traffic, judge whether a law applies to you, detect
malware, or decrypt anything. See [the overview](index.md#what-it-does--and-does-not-do-).

## Why does it say "can reach" and not "sends"?

Because static analysis cannot see behaviour. sdklens sees that an SDK is in the build and what
the app is allowed to access (for example, location permission). It cannot see whether the SDK
is ever called, which features are turned on at run time, or what goes over the network.

On Android, the build merges every library's permissions into one manifest, so a scan of the
finished app also cannot tell which SDK uses which permission. Reports say "attributed to: the
app" for that reason.

To learn what an SDK actually sends, you need run-time testing, the vendor's documentation and
data-processing terms, and your own configuration.

## How does confidence work?

There are two separate levels.

**Detection confidence** says how sure sdklens is that an SDK is present:

| Level | Meaning |
|---|---|
| high | Strong evidence from two independent sources, for example the app's code and the project's lock file |
| medium | Strong evidence from one source, however many kinds of it, for example the SDK's classes and its manifest component |
| low (shown as *possible*) | Only weak evidence, such as a string match, a `<queries>` entry, an iOS framework with a common-word name (Segment, Heap) that the registry cannot confirm by its vendor's bundle id, fewer than five Objective-C classes under a short prefix other code also uses, or only iOS Info.plist clues (shown as *possible, set up only*; see the App Store question) |

sdklens counts sources, not kinds of signal. Everything one Android library brings into a build
(classes, manifest entries, native libraries, version files) is one source, so a scan of an
Android app alone is medium at most. An iOS framework, its link and its classes are one source;
a vendor's frameworks that ship together count once. A lock file and a build file from the same
project count as one source. A weak signal never raises the level. The rules are in
`src/sdklens/core/confidence.py`.

**Source confidence** belongs to each ownership fact in the registry and says how strong its
source is:

| Level | Source |
|---|---|
| high | An official filing or registry (for example GLEIF), read within the last 12 months |
| medium | The company's own site, terms or policy |
| low | News or another secondary source |

Detection accuracy is measured on synthetic and F-Droid apps in [accuracy.md](accuracy.md),
per SDK, with its limits. Binary-only Android scans are medium at most, so the benchmark's
findings are medium.

## Why is the version "unknown"?

Most Android libraries do not leave their version in the built app. sdklens reports a version
only when it sees one: a library version file, a framework's `Info.plist`, a lock file, or a
plugin's metadata. Scanning with `--source` usually gives exact versions.

## It found nothing, or it missed an SDK. Why?

Common reasons:

- the SDK is not in the registry yet (open a detection issue, or add it: see CONTRIBUTING.md);
- R8 or ProGuard renamed the SDK's classes; the report says what share of classes it could not
  name;
- the code is in a split APK you did not pass (pass the base APK and its splits, or the `.aab`);
- a Flutter app was built with `--obfuscate`, or a React Native release bundle kept few module
  paths;
- an iOS App Store download is encrypted (next question).

## What about iOS apps from the App Store?

Apps downloaded from the App Store are encrypted (FairPlay). sdklens never decrypts them or
bypasses any protection. It still reads the parts that are not encrypted, such as embedded
framework names, their `Info.plist` files and privacy manifests, and it lists what it could not
read. For a full scan, use your own development, ad hoc or archive build, which is not
encrypted.

### What are "Info.plist clues" and "set up only"?

The app's own `Info.plist` is never encrypted. Many SDKs ask the app maker to add things to it,
and sdklens reads them:

- **setup keys**, such as `GADApplicationIdentifier` (AdMob) or `FacebookAppID` (sdklens notes
  the key, not its value);
- **URL schemes** the app registers, such as `fb1234567890` for Facebook Login;
- **apps the app asks about** (`LSApplicationQueriesSchemes`), such as `fbapi`;
- **SKAdNetwork IDs** of ad networks (`SKAdNetworkItems`), such as `cstr6suwn9.skadnetwork`
  (Google).

These show the app is **set up for** an SDK. They do not show the SDK's code is in the app: the
app maker writes them, and they can stay after the SDK is removed. So sdklens:

- reports an SDK known only from these clues as *possible, set up only* (low confidence), with
  the words "the app is set up for ...";
- never lets a clue raise the confidence of an SDK found by its code (code at medium plus a
  clue stays medium);
- never turns an SKAdNetwork ID into an SDK finding. Apps often list dozens of these IDs, one
  for every ad network a mediation partner (AdMob, AppLovin MAX, LevelPlay) may buy ads from.
  They appear in a separate list, "Ad networks the app is set up for", which says the network's
  SDK may not be in the app.

The registry records only each network's own SKAdNetwork ID, and only setup keys and URL
schemes that the vendor's own setup guide names, each with its source and the date it was read.
Generic app queries that any app may make (`twitter`, `snapchat`, `weixin`) are left out.

## Is this legal advice? Does a finding mean my app breaks the law?

No. sdklens shows evidence: which SDKs are present, what sources say about their owners,
which country lists name those countries, and which US government lists name those companies. Whether a rule applies depends on facts sdklens
cannot see, such as how many users you have, what data you actually share, and with whom. The
`origin` report explains the DOJ rule's thresholds in plain words but never says one is met.
The `kids` report never decides whether an app is directed to children. Talk to someone who
knows your obligations.

## US government lists

### Which lists does the origin report check, and what are they?

Apart from the country lists, the `origin` report checks four US government lists that name
companies. Each is published by a US agency; sdklens keeps only the entries linked to a company
in its registry, with the source and the day it was read.

| List | Kept by | Legal basis | What it is |
|---|---|---|---|
| Entity List | Commerce Department, Bureau of Industry and Security | [15 CFR Part 744, Supplement No. 4](https://www.ecfr.gov/current/title-15/subtitle-B/chapter-VII/subchapter-C/part-744/appendix-Supplement%20No.%204%20to%20Part%20744) | Foreign parties to which exporting, re-exporting or transferring items subject to the Export Administration Regulations needs a licence. The requirement concerns items going to the listed party; it does not by itself forbid buying from it or using its products. Entries are added by rules in the Federal Register. A 2025 rule that would also apply these restrictions to companies owned 50 percent or more by listed parties ([90 FR 47201](https://www.federalregister.gov/d/2025-19001)) is suspended through January 10, 2027 ([91 FR 70789](https://www.federalregister.gov/d/2026-22793), read 2026-12-03); sdklens does not apply it |
| Covered List | Federal Communications Commission | Secure and Trusted Communications Networks Act of 2019; [47 CFR 1.50002](https://www.ecfr.gov/current/title-47/section-1.50002) | Communications equipment and services found to pose an unacceptable national security risk. It names equipment and services, often by the company that makes them ([fcc.gov](https://www.fcc.gov/supplychain/coveredlist)). A named producer or provider includes its subsidiaries and affiliates, and some entries cover whole classes of foreign-produced equipment (list as updated August 20, 2026, [DA 26-870](https://docs.fcc.gov/public/attachments/DA-26-870A1.pdf), read 2026-12-03) |
| SDN List | Treasury, Office of Foreign Assets Control (OFAC) | 31 CFR Chapter V | People and companies whose property and interests in property under US jurisdiction are blocked under a sanctions programme; US persons are generally prohibited from dealing with them unless OFAC authorises it. Companies owned 50 percent or more by blocked persons are blocked too (OFAC's 50 Percent Rule), even when not listed; sdklens does not apply that rule |
| Non-SDN lists | Treasury, OFAC | 31 CFR Chapter V | OFAC's other lists, each with narrower restrictions that do not block property. The Non-SDN Chinese Military-Industrial Complex Companies List (tag CMIC-EO13959) restricts US persons from buying or selling publicly traded securities of the listed companies; the [Sectoral Sanctions Identifications List](https://ofac.treasury.gov/other-ofac-sanctions-lists) (tag UKRAINE-EO13662) names persons in sectors of the Russian economy, and the directive named in each entry says which dealings with that person are prohibited |

OFAC's lists can be searched at [sanctionssearch.ofac.treas.gov](https://sanctionssearch.ofac.treas.gov/).

### How does sdklens decide that a company is on a list?

It never matches names. A company in the registry is tied to a list entry only by a written,
hand-written link (in `us_lists.toml`), with its own sources and a statement of why the
listed party and the company are the same: for example the OFAC entry gives the company's
registration number or LEI, or the Entity List entry gives the company's registered street
address. When that is not clear, there is no link, even if the names look alike. For example,
the Entity List entry "Megvii Technology" is not linked to Beijing Megvii Technology Co., Ltd.
(the listed addresses differ from the company's), and OFAC's "LIMITED LIABILITY COMPANY
YOOMONEY" entry is not linked to the YooKassa operator NBCO YooMoney LLC (the entry gives a
different registration number).

So a company missing from the report may still be on a list. Check the lists yourself when it
matters.

A company is checked when current facts name it as the SDK's owner, parent, ultimate parent,
data controller or publisher. When that role is given only for a region or for one company
(for example a contracting entity for Chinese-mainland accounts only), the sentence says so,
and it names the source and date the role rests on. The result is shown in its own section and
never changes the owner-chain country status.

### What does it mean if a company appears on a list?

The report says only which list names the company and how ("The owner's parent, X, appears on
the OFAC non-SDN Consolidated Sanctions List as 'Y' (OFAC record 32087; programs CMIC-EO13959;
listed 2021-06-03)"). Appearing on a list does not by itself mean that using an SDK is
unlawful: each list has its own rules about what it restricts, and whether any of them apply
depends on your facts. This is not legal advice; ask someone who knows these rules.

Choose the lists with `--us-lists` or `us_lists` in `sdklens.toml`
([configuration.md](configuration.md)).

## Where do the ownership facts come from?

From primary sources where possible: company registries and filings, LEI records from GLEIF,
government publications, and the company's own terms and policies. Every fact has a link, a
source type, the date it was read, and a confidence level. Reports print each fact's own
source and mark a source last checked more than 12 months before the scan; the registry
validator warns maintainers about the same facts. See [registry/README.md](../registry/README.md).

## Why is a group I think of as based in country X not shown with country X?

The origin report uses recorded facts only: where each company is incorporated and where its
records say it is headquartered, for the owner, its parent and its ultimate parent. Many groups
put their top company in another country (for example a Cayman Islands holding company), and
company registries often give the registered office as the headquarters. In that case the
report shows the registered country, even if the group's main operations are elsewhere. Other
companies the vendor names, such as a regional publisher or data controller, are listed
separately and do not set the status. Read the facts and their sources, not only the status.

## How do I dispute a fact?

Open a [registry correction](https://github.com/msr2604/mobile-sdklens/issues/new?template=registry-correction.yml)
issue, or write privately as described in [CORRECTIONS.md](../CORRECTIONS.md). Give the fact,
what you believe is wrong, and a primary source. We acknowledge within 5 business days, mark the
fact as under review, and reply with the sources we checked.

## Can I scan apps I did not build?

Scan builds you have the right to analyse. The project does not publish findings about
specific third-party apps. If you find something about someone else's app, tell its maintainers
privately and give them a chance to respond before you publish anything.

## Is any data uploaded?

No. sdklens reads files on your machine or CI runner and writes reports locally. It makes no
network requests during a scan.

## Under what licence can I use the registry data?

CC-BY-4.0 ([LICENSE-DATA](../LICENSE-DATA)): you may use and share it, also commercially, with
credit to the sdklens registry. The code is Apache-2.0.
