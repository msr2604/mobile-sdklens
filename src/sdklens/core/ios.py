"""iOS naming rules the matcher uses: which SDK a framework, dylib or resource bundle name
points to (CocoaPods and Swift Package Manager naming), Objective-C class prefixes, and
the vendor check by bundle identifier for generic framework names."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from sdklens.core.app import AppSignals, ObjcClass
from sdklens.core.evidence import Signal, SignalKind
from sdklens.registry.schema import Registry, Sdk
from sdklens.registry.validator import GENERIC_FRAMEWORK_WORDS, MIN_OBJC_PREFIX

if TYPE_CHECKING:
    from sdklens.core.index import SignalIndex

_BUNDLE_ID = re.compile(r"(?:^|, )bundle id ([^\s,]+)")
_NOT_RFC1034 = re.compile(r"[^A-Za-z0-9.-]")
_PLAIN_WORDS = re.compile(r"(?:[A-Z][a-z]+)+")


def bundle_owner(index: SignalIndex, name: str) -> str | None:
    """The SDK an iOS bundle name points to. A framework or dylib is named without its
    suffix (FBSDKCoreKit, libFoo). A resource bundle (X.bundle) matches the registry's bundle
    names, or a registry framework X as X.bundle, X_<target>.bundle, X_Privacy.bundle (the
    CocoaPods naming), <package>_X.bundle (the Swift Package Manager naming, package then
    target) or XResources.bundle (as Google and Unity name theirs); the longest framework name
    wins."""
    if not name.endswith(".bundle"):
        return index.ios_frameworks.get(name) or index.ios_frameworks.get(name.removeprefix("lib"))
    if name in index.ios_bundles:
        return index.ios_bundles[name]
    stem = name.removesuffix(".bundle")
    best: tuple[str, str] | None = None
    for framework, sdk_id in index.ios_frameworks.items():
        if _names_framework(stem, framework) and (best is None or len(framework) > len(best[0])):
            best = (framework, sdk_id)
    return best[1] if best else None


def own_bundles(sdk: Sdk) -> Callable[[str], bool]:
    """Whether an iOS bundle name (a framework or dylib without its suffix or `lib`, or a
    resource bundle `X.bundle`) is one of the SDK's own, by the same naming rules as
    bundle_owner. For sdklens.core.confidence: a vendor's bundles are one origin."""
    frameworks = frozenset(sdk.signals.ios_frameworks)
    bundles = frozenset(sdk.signals.ios_bundles)

    def check(name: str) -> bool:
        if not name.endswith(".bundle"):
            return name in frameworks or name.removeprefix("lib") in frameworks
        if name in bundles:
            return True
        stem = name.removesuffix(".bundle")
        return any(_names_framework(stem, f) for f in frameworks)

    return check


def _names_framework(stem: str, framework: str) -> bool:
    """Whether a resource bundle name (without .bundle) is framework's own: X, XResources,
    X_<target> (CocoaPods) or <package>_X (Swift Package Manager)."""
    return (
        stem in (framework, framework + "Resources")
        or stem.startswith(framework + "_")
        or stem.endswith("_" + framework)
    )


def objc_owner(index: SignalIndex, name: str) -> tuple[str, str] | None:
    """The longest registry prefix an ObjC class name starts with, on a word boundary (the
    next character is not lower case: GAD matches GADBannerView, not GADget). One dictionary
    lookup per prefix length, longest first."""
    for length, table in index.objc_by_length.items():
        if length > len(name):
            continue
        sdk_id = table.get(name[:length])
        if sdk_id is None:
            continue
        rest = name[length:]
        if not rest or not rest[0].islower():
            return name[:length], sdk_id
    return None


def objc_evidence(index: SignalIndex, classes: Sequence[ObjcClass]) -> dict[str, list[Signal]]:
    """One OBJC_CLASS signal per (SDK, prefix), counting defined and imported classes."""
    defined: dict[tuple[str, str], set[str]] = defaultdict(set)
    imported: dict[tuple[str, str], set[str]] = defaultdict(set)
    locations: dict[tuple[str, str], set[str]] = defaultdict(set)
    for cls in classes:
        found = objc_owner(index, cls.name)
        if found is None:
            continue
        key = (found[1], found[0])
        (imported if cls.imported else defined)[key].add(cls.name)
        locations[key].add(cls.location)
    evidence: dict[str, list[Signal]] = defaultdict(list)
    for key in sorted(locations):
        sdk_id, prefix = key
        parts = []
        if defined[key]:
            parts.append(f"{len(defined[key])} classes defined")
        if imported[key]:
            parts.append(f"{len(imported[key])} classes imported")
        example = sorted(defined[key] or imported[key])[0]
        evidence[sdk_id].append(
            Signal(
                SignalKind.OBJC_CLASS,
                prefix,
                ", ".join(sorted(locations[key])),
                f"{', '.join(parts)}, for example {example}",
            )
        )
    return evidence


def loose_prefix(prefix: str) -> bool:
    """Whether an ObjC class prefix can easily start an app's own class names: shorter than
    the registry's usual minimum (GAD also starts GADGETController), or plain capitalised
    words with no acronym or digit (Sentry, LevelPlay: SentryModeView and LevelPlayScene read
    as ordinary names)."""
    return len(prefix) < MIN_OBJC_PREFIX or _PLAIN_WORDS.fullmatch(prefix) is not None


MIN_LOOSE_CLASSES = 5  # distinct classes defined under a loose prefix that settle it
_DEFINED = re.compile(r"(\d+) classes defined")


def loose_class_match(signal: Signal) -> bool:
    """An OBJC_CLASS signal that rests on a loose prefix (see loose_prefix) and on fewer than
    MIN_LOOSE_CLASSES classes defined in the app. One or two class names can be the app's own
    (SentryModeView); a statically linked SDK defines many under its prefix. A finding with no
    other strong evidence than such matches is `possible` (LOW)."""
    if signal.kind is not SignalKind.OBJC_CLASS or not loose_prefix(signal.value):
        return False
    defined = _DEFINED.search(signal.detail or "")
    return defined is None or int(defined.group(1)) < MIN_LOOSE_CLASSES


def bundle_id_of(signal: Signal) -> str | None:
    """The bundle identifier a FRAMEWORK_BUNDLE signal states in its detail, if any."""
    found = _BUNDLE_ID.search(signal.detail or "")
    return found.group(1) if found else None


def vendor_ids(sdk: Sdk) -> tuple[str, ...]:
    """The bundle-identifier prefixes the registry gives for an SDK's frameworks."""
    return sdk.signals.ios_bundle_ids


def generic_names(sdk: Sdk) -> frozenset[str]:
    """The SDK's framework names that are common words (Segment, Heap, Sentry). Such a name
    alone can be the app maker's own module, so a finding resting only on it is `possible`
    (LOW), unless a framework of that name states the vendor's bundle identifier
    (vendor_confirmed)."""
    return frozenset(
        n for n in sdk.signals.ios_frameworks if n.casefold() in GENERIC_FRAMEWORK_WORDS
    )


def generic_named(signal: Signal, sdk: Sdk) -> bool:
    """Whether a framework, link, Swift module or resource bundle points to the SDK only
    through one of its common-word framework names (generic_names): the name itself, or a
    resource bundle named after it (`Segment_Segment.bundle`, `HeapResources.bundle`) that
    the registry does not list by name."""
    generic = generic_names(sdk)
    value = signal.value
    if not generic or not value.endswith(".bundle"):
        return value in generic
    if value in sdk.signals.ios_bundles:
        return False
    stem = value.removesuffix(".bundle")
    return any(stem in (n, n + "Resources") or stem.startswith(n + "_") for n in generic)


def vendor_confirmed(signal: Signal, sdk: Sdk) -> bool:
    """Whether a signal is a framework bundle that states one of the bundle identifiers the
    registry gives for the SDK. A Swift module in the app's own executable, a link, a
    framework without a readable identifier or with the one CocoaPods assigns do not."""
    stated = bundle_id_of(signal) if signal.kind is SignalKind.FRAMEWORK_BUNDLE else None
    return stated is not None and any(stated.startswith(p) for p in vendor_ids(sdk))


def cocoapods_id(framework: str) -> str:
    """The bundle identifier CocoaPods gives a pod it builds as a framework:
    `org.cocoapods.${PRODUCT_NAME:rfc1034identifier}` (CocoaPods, target/build_settings.rb),
    where the product name is the framework's name."""
    return "org.cocoapods." + _NOT_RFC1034.sub("-", framework)


def foreign_frameworks(owner: dict[Signal, str], registry: Registry) -> set[str]:
    """Framework names whose bundle states a bundle identifier that is not the vendor's.

    A generic framework name (Segment, Branch, Heap) can be the app maker's own module or an
    unrelated open-source one. When the registry gives an SDK's bundle-identifier prefixes,
    an embedded framework of that name must have one of them, or the identifier CocoaPods
    gives a pod of that name (cocoapods_id: the vendor's own identifier is replaced when the
    app builds the pod from source); otherwise the framework, the link to it and its Swift
    module are not the SDK's evidence. A framework without a readable bundle identifier is
    kept (nothing contradicts it)."""
    names: set[str] = set()
    for signal, sdk_id in owner.items():
        if signal.kind is not SignalKind.FRAMEWORK_BUNDLE:
            continue
        stated = bundle_id_of(signal)
        prefixes = vendor_ids(registry.sdk(sdk_id))
        if not stated or not prefixes or stated == cocoapods_id(signal.value):
            continue
        if not any(stated.startswith(p) for p in prefixes):
            names.add(signal.value)
    return names


def unmatched_bundles(app: AppSignals, used: set[Signal]) -> tuple[Signal, ...]:
    """Framework and resource bundles and Swift modules no registry SDK claimed, apart from
    the app's own."""
    own = set(app.own_namespaces)
    return tuple(
        s
        for s in app.signals
        if s.kind in (SignalKind.FRAMEWORK_BUNDLE, SignalKind.SWIFT_MODULE)
        and s not in used
        and s.value not in own
    )
