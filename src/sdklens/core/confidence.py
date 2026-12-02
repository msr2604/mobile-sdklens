"""How sure sdklens is about a finding, from the kinds of evidence behind it.

First draft of REQUIREMENTS.md section 7:

- HIGH: two or more different strong kinds agree (for example classes and a manifest
  component, or a lock file and classes).
- MEDIUM: one strong kind, however many values of it were seen.
- LOW: only weak kinds (a plain string match).
- UNKNOWN: no evidence at all.

A weak signal never raises the level: a string match next to one strong kind is still MEDIUM.
These levels are a starting point; they are checked against apps with known answers later.
"""

from __future__ import annotations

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
        SignalKind.PRIVACY_MANIFEST,
        SignalKind.LOCKFILE,
        SignalKind.DECLARED_DEPENDENCY,
        SignalKind.LINKED_LIBRARY,
        SignalKind.NPM_PACKAGE,
        SignalKind.PUB_PACKAGE,
        SignalKind.SWIFT_MODULE,
    }
)

# These can appear for many reasons (a URL in a comment, a name in a list of SDKs, an app
# the app only asks to see).
# An entitlement never names a third-party SDK on its own; it is listed here so every kind has
# a level.
WEAK_KINDS: frozenset[SignalKind] = frozenset(
    {SignalKind.STRING, SignalKind.MANIFEST_QUERY, SignalKind.ENTITLEMENT}
)


# Both read the project's source, so they are one source of evidence, not two: a lock file and
# a build file that agree do not make a finding HIGH on their own. Source evidence next to
# evidence from the built app does (the two are read independently).
SOURCE_KINDS: frozenset[SignalKind] = frozenset(
    {SignalKind.LOCKFILE, SignalKind.DECLARED_DEPENDENCY}
)


def confidence_of(evidence: Iterable[Signal]) -> Confidence:
    """The confidence level that a set of signals supports."""
    kinds = {
        SignalKind.LOCKFILE if signal.kind in SOURCE_KINDS else signal.kind for signal in evidence
    }
    strong = kinds & STRONG_KINDS
    if len(strong) >= 2:
        return Confidence.HIGH
    if strong:
        return Confidence.MEDIUM
    if kinds & WEAK_KINDS:
        return Confidence.LOW
    return Confidence.UNKNOWN


def make_finding(sdk_id: str, version: str | None, evidence: Iterable[Signal]) -> Finding:
    """A finding whose confidence is computed from its evidence."""
    signals = tuple(evidence)
    return Finding(sdk_id, version, signals, confidence_of(signals))
