"""How sure sdklens is about a finding: counted in independent sources of evidence, not in kinds
of signal.

Why sources and not kinds: one Android library (an AAR) brings its classes, its manifest
entries, its native libraries and its `META-INF/*.version` file into the app together. Seeing
all four is not four confirmations; it is one library seen four ways, and a library whose
name merely collides with a registry SDK shows all of them just the same. So signals are first
grouped by the artifact they come from (their *origin*), and only distinct origins count.

Origins (`origins_of`):

- `android_library`: everything a library contributes to an Android build: DEX classes,
  manifest components and `<meta-data>`, native libraries, version files, and the Google Play
  SDK Index file (`META-INF/<group path>/<artifact>/verification.properties`, MAVEN_ARTIFACT).
  One origin, however many of these were seen. The SDK Index file survives R8 where classes
  do not, but it is packed in the same library jar as the classes, so it is the same artifact
  seen another way, not a second confirmation.
  `<meta-data>` keys are in this origin too, including keys the *app* adds because the vendor's
  setup guide says so (`UMENG_APPKEY`, `io.branch.sdk.BranchKey`). Such a key shows the app is
  set up for the SDK, not that the SDK's code is in the build: an app can keep it after
  dropping the dependency. They stay strong (the registry cannot yet tell app keys from
  library entries), but since everything in an Android binary is one origin they never reach
  HIGH on their own: a finding resting only on such keys is MEDIUM.
- `ios:<name>`: one iOS code or resource bundle: the framework or `.dylib` itself, the app's
  link to it (LC_LOAD_DYLIB), and the Swift modules and Objective-C classes inside its binary.
  A resource bundle (`X.bundle`) is its own origin, as is code in another binary (classes of a
  statically linked SDK in the app's executable, or the app's imports of an SDK's classes).
- `ios:binary:<path>`: code in the app's executable and in its extensions' executables
  (`PlugIns/Widget.appex/Widget`). They are built together from one project and often compile
  the same code in, so together they are one origin, named after the binary nearest the top
  of the app (its main executable when the code is there).
- `ios:<name>+<name>...`: when the SDK is known (`make_finding` with `bundle_of`), every iOS
  framework, dylib and resource bundle that the registry names as that SDK's own is one origin,
  named after all of them (`ios:FBAEMKit+FBSDKCoreKit`).
  A vendor ships them in one release (FBSDKCoreKit, FBSDKCoreKit_Basics and FBAEMKit; or
  OneSignalCore and OneSignalFramework), and they link each other, so seeing several is one
  SDK seen several ways. Code in another binary (the app's executable defining or importing
  the SDK's classes, or another vendor's framework) stays its own origin.
- `source`: the project's dependency files (lock files, build files, a Gradle dependency
  tree). They are read independently of the built app, but agree with each other by
  construction, so together they are one origin.
- `framework`: a cross-platform framework's own record of its packages (`package:` URIs in
  a Dart snapshot, Flutter's plugin registrant, npm module paths in a React Native bundle).
  Written by the framework's tooling, apart from the native library the plugin wraps.

Levels (docs/design.md, Confidence):

- HIGH: strong evidence from two or more independent origins (for example the app's classes
  and the project's lock file; or a statically linked SDK's classes in the executable and its
  own resource bundle).
- MEDIUM: strong evidence from one origin, however many signals or kinds it has. A binary scan
  of a native Android app therefore gives MEDIUM at most: everything in it comes from the
  library itself. A manifest entry with no classes is MEDIUM too.
- LOW: only weak signals (a plain string, a `<queries>` entry, an entitlement), or only
  configuration clues (below).
- UNKNOWN: no evidence.

A weak signal never raises the level. The matcher also lowers to LOW a finding whose only
strong evidence is a name the app's own code could carry: a common-word framework name that
no vendor bundle identifier confirms, or class names under a short or word-like Objective-C
prefix (sdklens.core.ios).

Configuration clues (`CONFIG_KINDS`): an iOS app's own Info.plist names SDKs it is *set up*
for: setup keys (`GADApplicationIdentifier`, `FacebookAppID`), URL schemes (`fb<app id>`),
`LSApplicationQueriesSchemes` entries (`fbapi`) and SKAdNetwork identifiers; and a privacy
manifest's tracking domains (`NSPrivacyTrackingDomains`) that the registry lists as a vendor's.
App Store builds encrypt the code but not these files, so they are often the only clue left. A
tracking domain is in this group because the manifest that lists it can be the app's own, or a
bundle that only declares a dependency's domains. But the app maker writes them, not the SDK:
they can outlive the dependency, and an SKAdNetwork ID is often listed for ad networks the app
reaches only through a mediation partner. So:

- they have no origin: they never count as an independent source, and never raise a finding
  that code evidence supports (code MEDIUM plus a clue stays MEDIUM);
- a finding resting only on them is LOW (*possible*), and every output says "the app is set
  up for <SDK>", never that its code is in the app (`set_up_only`);
- SKAdNetwork identifiers never make a finding at all: the matcher lists them apart, as ad
  networks the app is set up for (sdklens.core.result.AdNetworkClue).

Test, debug and build-only dependencies never reach this function as evidence
(sdklens.core.compare leaves them out). Each finding carries its raw signal vector
(`signal_counts`) and its origins (`sources`) so the levels can be calibrated
against apps with known answers.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable

from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind

# Each of these names one SDK on its own, when the registry value is specific to that SDK.
STRONG_KINDS: frozenset[SignalKind] = frozenset(
    {
        SignalKind.CLASS_PREFIX,
        SignalKind.MANIFEST_COMPONENT,
        SignalKind.META_DATA,
        SignalKind.NATIVE_LIB,
        SignalKind.VERSION_FILE,
        SignalKind.MAVEN_ARTIFACT,
        SignalKind.FRAMEWORK_BUNDLE,
        SignalKind.OBJC_CLASS,
        SignalKind.LOCKFILE,
        SignalKind.DECLARED_DEPENDENCY,
        SignalKind.LINKED_LIBRARY,
        SignalKind.NPM_PACKAGE,
        SignalKind.PUB_PACKAGE,
        SignalKind.SWIFT_MODULE,
    }
)

# These can appear for many reasons (a URL in a comment, a name in a list of SDKs, an app
# the app only asks to see). An entitlement never names a third-party SDK on its own; it is
# listed here so every kind has a level.
WEAK_KINDS: frozenset[SignalKind] = frozenset(
    {SignalKind.STRING, SignalKind.MANIFEST_QUERY, SignalKind.ENTITLEMENT}
)

# Info.plist clues that the app is set up for an SDK (see the module docstring). Never strong.
CONFIG_KINDS: frozenset[SignalKind] = frozenset(
    {
        SignalKind.PLIST_KEY,
        SignalKind.URL_SCHEME,
        SignalKind.QUERY_SCHEME,
        SignalKind.SKADNETWORK_ID,
        SignalKind.TRACKING_DOMAIN,
    }
)

ANDROID_LIBRARY = "android_library"
SOURCE = "source"
FRAMEWORK = "framework"
IOS = "ios:"

_ANDROID_KINDS = frozenset(
    {
        SignalKind.CLASS_PREFIX,
        SignalKind.MANIFEST_COMPONENT,
        SignalKind.META_DATA,
        SignalKind.NATIVE_LIB,
        SignalKind.VERSION_FILE,
        SignalKind.MAVEN_ARTIFACT,
    }
)
SOURCE_KINDS: frozenset[SignalKind] = frozenset(
    {SignalKind.LOCKFILE, SignalKind.DECLARED_DEPENDENCY}
)
_FRAMEWORK_KINDS = frozenset({SignalKind.NPM_PACKAGE, SignalKind.PUB_PACKAGE})


def _ios_binary(path: str) -> str:
    """The iOS artifact a binary path belongs to: the innermost framework or dylib it sits
    in (`Frameworks/Sentry.framework/Sentry` -> `ios:Sentry`), else the binary itself (the
    app's executable, an extension's)."""
    parts = path.strip().split("/")
    for part in reversed(parts):
        for suffix in (".framework", ".dylib"):
            if part.endswith(suffix):
                return IOS + part.removesuffix(suffix)
    return IOS + "binary:" + path.strip()


def origins_of(signal: Signal) -> frozenset[str]:
    """The artifacts a strong signal comes from (see the module docstring); empty for a weak
    signal. A signal that sums up several binaries (classes seen in two of them) has one
    origin per binary; sources_of counts the app's and its extensions' binaries once."""
    kind = signal.kind
    if kind not in STRONG_KINDS:
        return frozenset()
    if kind in _ANDROID_KINDS:
        return frozenset({ANDROID_LIBRARY})
    if kind in SOURCE_KINDS:
        return frozenset({SOURCE})
    if kind in _FRAMEWORK_KINDS:
        return frozenset({FRAMEWORK})
    if kind is SignalKind.FRAMEWORK_BUNDLE:
        name = signal.location.rstrip("/").rsplit("/", 1)[-1]
        for suffix in (".framework", ".dylib"):
            if name.endswith(suffix):
                return frozenset({IOS + name.removesuffix(suffix)})
        return frozenset({IOS + name})  # a resource bundle: X.bundle
    if kind is SignalKind.LINKED_LIBRARY:
        return frozenset({IOS + signal.value.removeprefix("lib")})
    # SWIFT_MODULE, OBJC_CLASS: the binaries the names were read from
    return frozenset(_ios_binary(p) for p in signal.location.split(", ") if p.strip())


def _normal(origin: str) -> str:
    # `libFoo.dylib` and a link to `Foo` are the same artifact
    return IOS + origin[len(IOS) :].removeprefix("lib") if origin.startswith(IOS) else origin


def sources_of(
    evidence: Iterable[Signal], bundle_of: Callable[[str], bool] | None = None
) -> tuple[str, ...]:
    """The independent origins of the strong signals, sorted. `bundle_of(name)` says whether
    an iOS framework, dylib (without `lib`) or resource bundle name is one of the SDK's own;
    those are one origin, named after all of them. The app's executable and its extensions'
    are one origin too."""
    origins = {_normal(o) for s in evidence for o in origins_of(s)}
    binaries = sorted(
        (o for o in origins if o.startswith(IOS + "binary:")), key=lambda o: (o.count("/"), o)
    )
    origins -= set(binaries[1:])
    if bundle_of is not None:
        own = {
            o
            for o in origins
            if o.startswith(IOS) and not o.startswith(IOS + "binary:") and bundle_of(o[len(IOS) :])
        }
        if own:
            origins -= own
            origins.add(IOS + "+".join(sorted(o[len(IOS) :] for o in own)))
    return tuple(sorted(origins))


def signal_counts(evidence: Iterable[Signal]) -> dict[str, int]:
    """How many signals of each kind: the raw vector behind the level."""
    return dict(sorted(Counter(s.kind.value for s in evidence).items()))


def confidence_of(
    evidence: Iterable[Signal], bundle_of: Callable[[str], bool] | None = None
) -> Confidence:
    """The confidence level that a set of signals supports (`bundle_of`: see sources_of)."""
    signals = list(evidence)
    sources = sources_of(signals, bundle_of)
    if len(sources) >= 2:
        return Confidence.HIGH
    if sources:
        return Confidence.MEDIUM
    if any(s.kind in WEAK_KINDS or s.kind in CONFIG_KINDS for s in signals):
        return Confidence.LOW
    return Confidence.UNKNOWN


def set_up_only(evidence: Iterable[Signal]) -> bool:
    """True when the evidence is configuration clues only (no other kind of signal): the app
    is set up for the SDK, but nothing shows the SDK's code is in it."""
    signals = list(evidence)
    return bool(signals) and all(s.kind in CONFIG_KINDS for s in signals)


def make_finding(
    sdk_id: str,
    version: str | None,
    evidence: Iterable[Signal],
    bundle_of: Callable[[str], bool] | None = None,
) -> Finding:
    """A finding whose confidence and independent sources are computed from its evidence.
    `bundle_of` names the SDK's own iOS bundles (see sources_of); pass it whenever the SDK is
    known, so a vendor's frameworks count once."""
    signals = tuple(evidence)
    return Finding(
        sdk_id,
        version,
        signals,
        confidence_of(signals, bundle_of),
        sources_of(signals, bundle_of),
    )
