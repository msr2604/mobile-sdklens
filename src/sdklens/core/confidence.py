"""How sure sdklens is about a finding: counted in independent sources of evidence, not in kinds
of signal.

Why sources and not kinds: one Android library (an AAR) brings its classes, its manifest
entries, its native libraries and its `META-INF/*.version` file into the app together. Seeing
all four is not four confirmations; it is one library seen four ways, and a library whose
name merely collides with a registry SDK shows all of them just the same. So signals are first
grouped by the artifact they come from (their *origin*), and only distinct origins count.

Origins (`origins_of`):

- `android_library`: everything a library contributes to an Android build: DEX classes,
  manifest components and `<meta-data>`, native libraries, version files. One origin, however
  many of these were seen.
- `ios:<name>`: one iOS code or resource bundle: the framework or `.dylib` itself, the app's
  link to it (LC_LOAD_DYLIB), and the Swift modules and Objective-C classes inside its binary.
  A resource bundle (`X.bundle`) is its own origin, as is code in another binary (classes of a
  statically linked SDK in the app's executable, or the app's imports of an SDK's classes).
- `source`: the project's dependency files (lock files, build files, a Gradle dependency
  tree). They are read independently of the built app, but agree with each other by
  construction, so together they are one origin.
- `framework`: a cross-platform framework's own record of its packages (a Capacitor or
  Cordova plugin list, `package:` URIs in a Dart snapshot, Flutter's plugin registrant, npm
  module paths in a React Native bundle). Written by the framework's tooling, apart from the
  native library the plugin wraps.

Levels (REQUIREMENTS.md section 7):

- HIGH: strong evidence from two or more independent origins (for example the app's classes
  and the project's lock file; or a statically linked SDK's classes in the executable and its
  own resource bundle).
- MEDIUM: strong evidence from one origin, however many signals or kinds it has. A binary scan
  of a native Android app therefore gives MEDIUM at most: everything in it comes from the
  library itself. A manifest entry with no classes is MEDIUM too.
- LOW: only weak signals (a plain string, a `<queries>` entry, an entitlement).
- UNKNOWN: no evidence.

A weak signal never raises the level. Test, debug and build-only dependencies never reach
this function as evidence (sdklens.core.compare leaves them out). Each finding carries its raw
signal vector (`signal_counts`) and its origins (`sources`) so the levels can be calibrated
against apps with known answers.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind

# Each of these names one SDK on its own, when the registry value is specific to that SDK.
STRONG_KINDS: frozenset[SignalKind] = frozenset(
    {
        SignalKind.CLASS_PREFIX,
        SignalKind.MANIFEST_COMPONENT,
        SignalKind.META_DATA,
        SignalKind.NATIVE_LIB,
        SignalKind.VERSION_FILE,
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
    origin per binary."""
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


def sources_of(evidence: Iterable[Signal]) -> tuple[str, ...]:
    """The independent origins of the strong signals, sorted."""
    return tuple(sorted({_normal(o) for s in evidence for o in origins_of(s)}))


def signal_counts(evidence: Iterable[Signal]) -> dict[str, int]:
    """How many signals of each kind: the raw vector behind the level."""
    return dict(sorted(Counter(s.kind.value for s in evidence).items()))


def confidence_of(evidence: Iterable[Signal]) -> Confidence:
    """The confidence level that a set of signals supports."""
    signals = list(evidence)
    sources = sources_of(signals)
    if len(sources) >= 2:
        return Confidence.HIGH
    if sources:
        return Confidence.MEDIUM
    if any(s.kind in WEAK_KINDS for s in signals):
        return Confidence.LOW
    return Confidence.UNKNOWN


def make_finding(sdk_id: str, version: str | None, evidence: Iterable[Signal]) -> Finding:
    """A finding whose confidence and independent sources are computed from its evidence."""
    signals = tuple(evidence)
    return Finding(sdk_id, version, signals, confidence_of(signals), sources_of(signals))
