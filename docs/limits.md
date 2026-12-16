# 🚧 What a scan cannot see

sdklens reads files. It does not run the app. Keep these limits in mind when you use a report.

## It can miss an SDK

| Why | What happens |
|---|---|
| **Not in the registry** | Only the 243 SDKs in the registry are reported. Other code is listed as "not in the registry", with no owner |
| **iOS App Store builds** | Their code is encrypted. sdklens finds fewer SDKs there than in the Android app of the same product |
| **Renamed code** | Android shrinkers (R8) rename code. Most SDKs are still found; some are not |
| **Packed apps** | Some apps encrypt their own code. sdklens says so when it sees one, and cannot name the SDKs inside |
| **Code loaded later** | Code an app downloads after install is not in the file |
| **Game engines and web code** | Unity, .NET and JavaScript-only SDKs are mostly not seen |

So: **finding none is not proof there is none.**

## It does not see data

- It shows what the app *can* reach (from permissions), not what it sends.
- It does not watch the network. For that, run a network traffic test.
- It cannot tell which SDK uses which permission.

## Owner facts have limits too

- **One person gathered the facts**, with AI tools. They have had no careful second review yet
  ([Accuracy](accuracy.md)).
- Each fact is true for its source on the date shown. Companies change.
- For about a third of the SDKs, no parent company is on record.
- Stakes are shown as the source states them. They are not added up, and where a person
  lives is not recorded.

Found a wrong fact? See [Corrections](../CORRECTIONS.md).

## It is not a legal answer

The rules ask things a file cannot show: who you have a contract with, what data you share, how
much, and under which deal. sdklens gives you the SDK list, the owner facts and
[questions to ask](why.md#what-a-finding-makes-you-ask). The answer stays with you and your
counsel.

Numbers behind these limits: [Accuracy](accuracy.md).
