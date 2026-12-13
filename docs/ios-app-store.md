# 🍎 iOS apps from the App Store

Apps downloaded from the App Store are encrypted (FairPlay). sdklens never decrypts them or
bypasses any protection. It still reads the parts that are not encrypted, such as embedded
framework names, their `Info.plist` files and privacy manifests, and it lists what it could not
read. The report says so once at the top ("🔒 App Store build") and lists each encrypted
binary under "Not read". For a full scan, use your own development, ad hoc or archive build,
which is not encrypted.

### What are "Info.plist clues" and "set up only"?

The app's own `Info.plist` is never encrypted. Many SDKs ask the app maker to add things to it,
and sdklens reads them:

- **setup keys**, such as `GADApplicationIdentifier` (AdMob) or `FacebookAppID` (sdklens notes
  the key, not its value);
- **URL schemes** the app registers, such as `fb1234567890` for Facebook Login;
- **apps the app asks about** (`LSApplicationQueriesSchemes`), such as `fbapi`;
- **SKAdNetwork IDs** of ad networks (`SKAdNetworkItems`), such as `cstr6suwn9.skadnetwork`
  (Google).

Privacy manifests (`PrivacyInfo.xcprivacy`) are not encrypted either. Their **tracking domains**
(`NSPrivacyTrackingDomains`) often name a vendor, such as `consent.adjust.com` (Adjust), even
when the SDK is linked into the app's own code and leaves no framework behind. sdklens treats
them the same way as the Info.plist clues.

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

The registry records only each network's own SKAdNetwork ID, only setup keys and URL
schemes that the vendor's own setup guide names, and only tracking domains from the vendor's own
privacy manifest, each with its source and the date it was read.
Generic app queries that any app may make (`twitter`, `snapchat`, `weixin`) are left out.


### Flutter apps from the App Store

The Dart code of a Flutter app (`App.framework`) is encrypted too, so its package names cannot be
read. The app's license notices (`flutter_assets/NOTICES.Z`) are not encrypted: Flutter writes
one entry for every Dart package the project resolved. sdklens reads them instead. The list is
wider than what was compiled in (it includes dev packages and packages for other platforms), and
the Flutter section of the report says so.
