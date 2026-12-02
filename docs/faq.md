# Frequently asked questions

## What does sdklens do, and what does it not do?

It reads an app's files, lists the third-party SDKs it can recognise, and links each one to
sourced facts about who owns it. It also shows the data the app can reach and the SDK settings
that matter for children's data.

It does not run the app, watch network traffic, judge whether a law applies to you, detect
malware, or decrypt anything. See [index.md](index.md#what-it-does-not-do).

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
| low (shown as *possible*) | Only weak evidence, such as a string match, a `<queries>` entry, or an iOS framework with a common-word name (Segment, Heap) that the registry cannot confirm by its vendor's bundle id |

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

## Is this legal advice? Does a finding mean my app breaks the law?

No. sdklens shows evidence: which SDKs are present, what sources say about their owners, and
which country lists name those countries. Whether a rule applies depends on facts sdklens
cannot see, such as how many users you have, what data you actually share, and with whom. The
`origin` report explains the DOJ rule's thresholds in plain words but never says one is met.
The `kids` report never decides whether an app is directed to children. Talk to someone who
knows your obligations.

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
