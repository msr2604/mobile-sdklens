"""The matcher: compares what a platform module saw (AppSignals) with the registry, and builds
the scan result every output and report reads.

Package names match on package boundaries (`com.facebook.ads` matches `com.facebook.ads.x` but
not `com.facebook.adsx`), and each package goes to the most specific registry prefix only.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from sdklens.core.app import (
    REFERENCE,
    AppIdentity,
    AppSignals,
    CodePackage,
    MetaData,
    ObjcClass,
    Permission,
    PrivacyManifest,
)
from sdklens.core.confidence import make_finding
from sdklens.core.data_reach import (
    APP,
    APP_LEVEL_NOTE,
    BUNDLE_PREFIX,
    IOS_NOTE,
    DataReach,
    data_reach,
    declared_reach,
)
from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind
from sdklens.core.framework import (
    FrameworkResult,
    FrameworkSignals,
    framework_evidence,
    framework_results,
)
from sdklens.core.namespaces import (
    is_platform,
    is_under,
    looks_obfuscated,
    prefixes,
    root_of,
)
from sdklens.core.source import Comparison, SourceResult
from sdklens.registry.schema import Platform, Registry, Sdk, Setting

LIMITS = (
    "sdklens reads the finished app without running it. It shows which SDKs are present and "
    "what the app can reach, not what runs or what data is sent. Code renamed by a shrinker "
    "(R8 or ProGuard), loaded at run time, or inside parts listed as unreadable can be missed. "
    "Owner facts come from the registry, each with its source and date. This is evidence for "
    "review, not legal advice."
)

# Registry SDKs that give an app the platform's age signals (Google Play Age Signals).
AGE_SIGNAL_SDKS: tuple[str, ...] = ("google_play_age_signals",)


@dataclass(frozen=True, slots=True)
class PlatformAgeApi:
    """An age-signal API that is part of the operating system rather than a library the app
    bundles, so it is not a registry SDK. Seen through the system library the app links or the
    entitlement it is signed with."""

    id: str
    name: str
    platform: str
    libraries: tuple[str, ...]  # LINKED_LIBRARY values (framework names)
    entitlements: tuple[str, ...]  # ENTITLEMENT keys
    doc_url: str


PLATFORM_AGE_APIS: tuple[PlatformAgeApi, ...] = (
    PlatformAgeApi(
        id="apple_declared_age_range",
        name="Apple Declared Age Range",
        platform="ios",
        libraries=("DeclaredAgeRange",),
        entitlements=("com.apple.developer.declared-age-range",),
        doc_url="https://developer.apple.com/documentation/declaredagerange",
    ),
)


class SettingStatus(StrEnum):
    SAFE = "safe"  # set, to the value that is safer for children's data
    NOT_SAFE = "not_safe"  # set, to another value
    NOT_SET = "not_set"  # not in the manifest, so the SDK's default applies
    UNRESOLVED = "unresolved"  # set from a resource that sdklens does not resolve
    NOT_VISIBLE = "not_visible"  # made in code, which a manifest check cannot see
    NOT_CHECKED = "not_checked"  # a kind of setting sdklens does not check yet
    IN_SOURCE = "in_source"  # made in code, and the call was found in the source (--source)


@dataclass(frozen=True, slots=True)
class SdkFinding:
    """One registry SDK found in the app: the finding and the registry record behind it."""

    finding: Finding
    sdk: Sdk  # name, category, owner facts... for the reports
    version_source: str | None  # the file the version was read from

    @property
    def sdk_id(self) -> str:
        return self.finding.sdk_id

    @property
    def version(self) -> str | None:
        return self.finding.version

    @property
    def confidence(self) -> Confidence:
        return self.finding.confidence

    @property
    def evidence(self) -> tuple[Signal, ...]:
        return self.finding.evidence


@dataclass(frozen=True, slots=True)
class SettingResult:
    sdk_id: str
    setting: Setting
    status: SettingStatus
    value: str | None  # the value found, if any
    location: str | None  # where it was found, if anywhere


@dataclass(frozen=True, slots=True)
class PackageRoot:
    """Third-party code the registry does not know: worth a look when growing the registry."""

    root: str
    classes: int
    packages: int
    locations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AgeSignalCheck:
    """Whether the app uses a platform age-signal API: a registry SDK ("sdk", for example
    Google Play Age Signals) or an operating-system API ("platform_api", for example Apple's
    Declared Age Range)."""

    sdk_id: str  # the registry id, or the PlatformAgeApi id
    name: str
    found: bool
    kind: str = "sdk"
    evidence: tuple[Signal, ...] = ()


@dataclass(frozen=True, slots=True)
class DeclaredPrivacy:
    """A privacy manifest and who it speaks for: APP for the app's own bundles, an SDK id when
    the manifest lives inside that SDK's bundle (the SDK's own declaration), or BUNDLE_PREFIX
    and the bundle path for a third-party bundle the registry does not know."""

    manifest: PrivacyManifest
    attributed_to: str


@dataclass(frozen=True, slots=True)
class ScanResult:
    identity: AppIdentity
    findings: tuple[SdkFinding, ...]
    unmatched_roots: tuple[PackageRoot, ...]
    unmatched_version_files: tuple[Signal, ...]
    unmatched_native_libs: tuple[Signal, ...]
    permissions: tuple[Permission, ...]
    data_reach: tuple[DataReach, ...]
    settings: tuple[SettingResult, ...]
    age_signals: tuple[AgeSignalCheck, ...]
    queries: tuple[Signal, ...]
    unreadable: tuple[str, ...]
    notes: tuple[str, ...]
    stats: tuple[tuple[str, int], ...]
    registry_size: int
    data_reach_note: str = APP_LEVEL_NOTE
    limits: str = LIMITS
    own_namespaces: tuple[str, ...] = field(default=())
    privacy_manifests: tuple[DeclaredPrivacy, ...] = ()
    entitlements: tuple[Signal, ...] = ()
    # iOS: framework and resource bundles and Swift modules not in the registry.
    unmatched_bundles: tuple[Signal, ...] = ()
    # The project's source (--source): its dependencies and the SDKs they name; and, when a
    # finished app was scanned too, the two compared. See sdklens.core.compare.
    source: SourceResult | None = None
    comparison: Comparison | None = None
    # Cross-platform frameworks (React Native, Flutter...) and their npm or pub packages,
    # each linked to the registry SDK it names. See sdklens.core.framework.
    frameworks: tuple[FrameworkResult, ...] = ()


# --- registry indexes ----------------------------------------------------------------------


# Maven groups whose libraries ship <artifact>.properties (with `version=` and `client=`
# lines) at the APK root: Google Play services, Firebase, ML Kit, Play libraries. Seen on real
# APKs. Other groups do not follow it, and short artifact names ("common") would collide.
PROPERTIES_GROUP_PREFIX = "com.google."


def maven_version_files(sdk: Sdk) -> tuple[str, ...]:
    """Version files named after the SDK's Maven artifacts: Gradle copies a library's
    META-INF/<group>_<artifact>.version file into the APK when the library has one, and
    Google libraries ship <artifact>.properties (see PROPERTIES_GROUP_PREFIX)."""
    names: list[str] = []
    for entry in sdk.signals.lockfile_names:
        ecosystem, _, rest = entry.partition(":")
        group, _, artifact = rest.partition(":")
        if ecosystem == "maven" and group and artifact and artifact != "*":
            names.append(f"META-INF/{group}_{artifact}.version")
            if group.startswith(PROPERTIES_GROUP_PREFIX):
                names.append(f"{artifact}.properties")
    return tuple(names)


@dataclass
class _Index:
    prefixes: dict[str, str] = field(default_factory=dict)  # package prefix -> sdk id
    manifest: dict[str, str] = field(default_factory=dict)  # component / meta-data name -> id
    setting_keys: dict[str, str] = field(default_factory=dict)  # meta-data setting key -> id
    native_libs: dict[str, str] = field(default_factory=dict)
    version_files: dict[str, str] = field(default_factory=dict)
    explicit_version_files: set[str] = field(default_factory=set)
    ios_frameworks: dict[str, str] = field(default_factory=dict)  # framework / module -> id
    ios_bundles: dict[str, str] = field(default_factory=dict)  # resource bundle name -> id
    objc_prefixes: dict[str, str] = field(default_factory=dict)  # ObjC class prefix -> id


def _index(registry: Registry, platform: str) -> _Index:
    index = _Index()
    if platform == Platform.IOS:
        for sdk in sorted(registry.sdks, key=lambda s: s.id):
            for name in sdk.signals.ios_frameworks:
                index.ios_frameworks.setdefault(name, sdk.id)
            for name in sdk.signals.ios_bundles:
                index.ios_bundles.setdefault(name, sdk.id)
            for prefix in sdk.signals.ios_objc_prefixes:
                index.objc_prefixes.setdefault(prefix, sdk.id)
        return index
    if platform != Platform.ANDROID:
        return index
    # Sorted by id, so when two SDKs list the same value the first id wins, every run.
    for sdk in sorted(registry.sdks, key=lambda s: s.id):
        signals = sdk.signals
        for prefix in signals.android_packages:
            index.prefixes.setdefault(prefix, sdk.id)
        for name in signals.android_manifest:
            index.manifest.setdefault(name, sdk.id)
        for setting in sdk.settings:
            if setting.platform == platform and setting.where.startswith("manifest meta-data"):
                index.setting_keys.setdefault(setting.key, sdk.id)
        for lib in signals.android_native_libs:
            index.native_libs.setdefault(lib, sdk.id)
        for name in signals.android_version_files:
            index.version_files.setdefault(name, sdk.id)
            index.explicit_version_files.add(name)
        for name in maven_version_files(sdk):
            index.version_files.setdefault(name, sdk.id)
    return index


def _by_prefix(index: _Index, name: str) -> tuple[str, str] | None:
    """The most specific registry prefix that `name` is under, and its SDK id."""
    for candidate in prefixes(name):
        sdk_id = index.prefixes.get(candidate)
        if sdk_id is not None:
            return candidate, sdk_id
    return None


# --- matching ------------------------------------------------------------------------------


@dataclass
class _Hits:
    classes: int = 0
    packages: int = 0
    locations: set[str] = field(default_factory=set)


def _package_evidence(
    index: _Index, packages: Sequence[CodePackage]
) -> tuple[dict[str, list[Signal]], set[str]]:
    hits: dict[tuple[str, str], _Hits] = defaultdict(_Hits)
    matched: set[str] = set()
    for package in packages:
        found = _by_prefix(index, package.name)
        if found is None:
            continue
        prefix, sdk_id = found
        hit = hits[(sdk_id, prefix)]
        hit.classes += package.classes
        hit.packages += 1
        hit.locations.update(package.locations)
        matched.add(package.name)
    evidence: dict[str, list[Signal]] = defaultdict(list)
    for (sdk_id, prefix), hit in sorted(hits.items()):
        evidence[sdk_id].append(
            Signal(
                SignalKind.CLASS_PREFIX,
                prefix,
                ", ".join(sorted(hit.locations)),
                f"{hit.classes} classes in {hit.packages} packages",
            )
        )
    return evidence, matched


def _bundle_owner(index: _Index, name: str) -> str | None:
    """The SDK an iOS bundle name points to. A framework or dylib is named without its
    suffix (FBSDKCoreKit, libFoo). A resource bundle (X.bundle) matches the registry's bundle
    names, or a registry framework X as X.bundle, X_<target>.bundle, X_Privacy.bundle (the
    CocoaPods and Swift Package Manager naming) or XResources.bundle (as Google and Unity name
    theirs); the longest framework name wins."""
    if not name.endswith(".bundle"):
        return index.ios_frameworks.get(name) or index.ios_frameworks.get(name.removeprefix("lib"))
    if name in index.ios_bundles:
        return index.ios_bundles[name]
    stem = name.removesuffix(".bundle")
    best: tuple[str, str] | None = None
    for framework, sdk_id in index.ios_frameworks.items():
        named = stem in (framework, framework + "Resources") or stem.startswith(framework + "_")
        if named and (best is None or len(framework) > len(best[0])):
            best = (framework, sdk_id)
    return best[1] if best else None


def _objc_owner(index: _Index, name: str) -> tuple[str, str] | None:
    """The longest registry prefix an ObjC class name starts with, on a word boundary (the
    next character is not lower case: GAD matches GADBannerView, not GADget)."""
    best: tuple[str, str] | None = None
    for prefix, sdk_id in index.objc_prefixes.items():
        if not name.startswith(prefix) or (best is not None and len(prefix) <= len(best[0])):
            continue
        rest = name[len(prefix) :]
        if not rest or not rest[0].islower():
            best = (prefix, sdk_id)
    return best


def _objc_evidence(index: _Index, classes: Sequence[ObjcClass]) -> dict[str, list[Signal]]:
    """One OBJC_CLASS signal per (SDK, prefix), counting defined and imported classes."""
    defined: dict[tuple[str, str], set[str]] = defaultdict(set)
    imported: dict[tuple[str, str], set[str]] = defaultdict(set)
    locations: dict[tuple[str, str], set[str]] = defaultdict(set)
    for cls in classes:
        found = _objc_owner(index, cls.name)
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


def _signal_owner(index: _Index, signal: Signal) -> str | None:
    """The SDK a non-code signal points to, if any."""
    kind, value = signal.kind, signal.value
    if kind in (SignalKind.FRAMEWORK_BUNDLE, SignalKind.PRIVACY_MANIFEST):
        return _bundle_owner(index, value)
    if kind in (SignalKind.LINKED_LIBRARY, SignalKind.SWIFT_MODULE):
        return index.ios_frameworks.get(value)
    if kind is SignalKind.ENTITLEMENT:
        return None
    if kind is SignalKind.NATIVE_LIB:
        return index.native_libs.get(value)
    if kind is SignalKind.VERSION_FILE:
        return index.version_files.get(value)
    if kind in (SignalKind.MANIFEST_COMPONENT, SignalKind.META_DATA, SignalKind.MANIFEST_QUERY):
        if value in index.manifest:
            return index.manifest[value]
        if kind is SignalKind.META_DATA and value in index.setting_keys:
            return index.setting_keys[value]
        # Firebase-style discovery entries name a class after a colon:
        # "com.google.firebase.components:com.example.sdk.Registrar".
        for name in (value.rpartition(":")[2], value) if ":" in value else (value,):
            found = _by_prefix(index, name)
            if found:
                return found[1]
    return None


def _version(index: _Index, evidence: Iterable[Signal], sdk: Sdk) -> tuple[str | None, str | None]:
    """The version from the SDK's version files: files the registry names first, then files
    named after its Maven artifacts. On iOS, from the Info.plist of the SDK's framework that
    the registry lists first (its core framework)."""
    signals = list(evidence)
    files = [s for s in signals if s.kind is SignalKind.VERSION_FILE and s.detail]
    files.sort(key=lambda s: s.value not in index.explicit_version_files)
    if files:
        return files[0].detail, files[0].location
    order = {name: i for i, name in enumerate(sdk.signals.ios_frameworks)}
    stated = [s for s in signals if s.version]
    stated.sort(key=lambda s: order.get(s.value, len(order)))
    if stated:
        return stated[0].version, f"{stated[0].location}/Info.plist"
    return None, None


def _settings(
    found: Sequence[SdkFinding], meta_data: Sequence[MetaData], platform: str
) -> tuple[SettingResult, ...]:
    by_name: dict[str, MetaData] = {}
    for entry in meta_data:
        by_name.setdefault(entry.name, entry)
    results: list[SettingResult] = []
    for item in found:
        for setting in item.sdk.settings:
            if setting.platform != platform:
                continue
            results.append(_setting(item.sdk_id, setting, by_name))
    return tuple(results)


def _setting(sdk_id: str, setting: Setting, by_name: dict[str, MetaData]) -> SettingResult:
    where = setting.where
    if where.startswith("code"):
        return SettingResult(sdk_id, setting, SettingStatus.NOT_VISIBLE, None, None)
    if not where.startswith(("manifest meta-data", "Info.plist")):
        return SettingResult(sdk_id, setting, SettingStatus.NOT_CHECKED, None, None)
    entry = by_name.get(setting.key)
    if entry is None:
        return SettingResult(sdk_id, setting, SettingStatus.NOT_SET, None, None)
    if entry.value is None or entry.value == REFERENCE:
        status = SettingStatus.UNRESOLVED
    elif entry.value.strip().lower() == setting.safe_value.strip().lower():
        status = SettingStatus.SAFE
    else:
        status = SettingStatus.NOT_SAFE
    return SettingResult(sdk_id, setting, status, entry.value, entry.location)


def _unmatched_roots(
    packages: Sequence[CodePackage], matched: set[str], own: Sequence[str]
) -> tuple[PackageRoot, ...]:
    roots: dict[str, _Hits] = defaultdict(_Hits)
    for package in packages:
        name = package.name
        if (
            name in matched
            or looks_obfuscated(name)
            or is_platform(name)
            or any(is_under(name, ns) for ns in own)
        ):
            continue
        hit = roots[root_of(name)]
        hit.classes += package.classes
        hit.packages += 1
        hit.locations.update(package.locations)
    ordered = sorted(roots.items(), key=lambda item: (-item[1].classes, item[0]))
    return tuple(
        PackageRoot(root, hit.classes, hit.packages, tuple(sorted(hit.locations)))
        for root, hit in ordered
    )


def _is_platform_version_file(name: str) -> bool:
    """META-INF/androidx.core_core.version -> androidx.core, a platform library."""
    stem = name.removeprefix("META-INF/").rsplit(".", 1)[0]
    return is_platform(stem.split("_", 1)[0])


def _platform_age_checks(app: AppSignals) -> tuple[AgeSignalCheck, ...]:
    checks = []
    for api in PLATFORM_AGE_APIS:
        if api.platform != app.identity.platform:
            continue
        seen = tuple(
            s
            for s in app.signals
            if (s.kind is SignalKind.LINKED_LIBRARY and s.value in api.libraries)
            or (
                s.kind is SignalKind.ENTITLEMENT
                and s.value in api.entitlements
                and (s.detail or "").lower() != "false"
            )
        )
        checks.append(AgeSignalCheck(api.id, api.name, bool(seen), "platform_api", seen))
    return tuple(checks)


def _attribute(index: _Index, manifest: PrivacyManifest) -> str:
    if manifest.own:
        return APP
    return _bundle_owner(index, manifest.bundle_name) or BUNDLE_PREFIX + manifest.bundle


def _unmatched_bundles(app: AppSignals, used: set[Signal]) -> tuple[Signal, ...]:
    own = set(app.own_namespaces)
    return tuple(
        s
        for s in app.signals
        if s.kind in (SignalKind.FRAMEWORK_BUNDLE, SignalKind.SWIFT_MODULE)
        and s not in used
        and s.value not in own
    )


def _is_setting_key_only(index: _Index, signal: Signal) -> bool:
    """True when a signal points to an SDK only because it is one of the SDK's settings keys."""
    return (
        signal.kind is SignalKind.META_DATA
        and signal.value in index.setting_keys
        and signal.value not in index.manifest
        and _by_prefix(index, signal.value) is None
    )


def match(
    app: AppSignals, registry: Registry, frameworks: Sequence[FrameworkSignals] = ()
) -> ScanResult:
    platform = app.identity.platform
    index = _index(registry, platform)
    evidence, matched_packages = _package_evidence(index, app.packages)
    for objc_owner, objc_signals in _objc_evidence(index, app.objc_classes).items():
        evidence[objc_owner].extend(objc_signals)
    used: set[Signal] = set()
    for signal in app.signals:
        sdk_id = _signal_owner(index, signal)
        if sdk_id is not None:
            evidence[sdk_id].append(signal)
            used.add(signal)
    native_ids = {sdk_id for sdk_id, signals in evidence.items() if signals}
    for fw_owner, fw_signals in framework_evidence(frameworks, registry).items():
        evidence[fw_owner].extend(fw_signals)

    findings: list[SdkFinding] = []
    for sdk_id in sorted(evidence):
        signals = evidence[sdk_id]
        if all(_is_setting_key_only(index, s) for s in signals):
            # A settings key on its own (often one that turns the SDK off) is not proof the
            # SDK is in the build: build tools can remove the SDK and leave its manifest keys.
            continue
        version, source = _version(index, signals, registry.sdk(sdk_id))
        findings.append(
            SdkFinding(make_finding(sdk_id, version, signals), registry.sdk(sdk_id), source)
        )

    found_ids = {f.sdk_id for f in findings}
    known_ids = {s.id for s in registry.sdks}
    age = tuple(
        AgeSignalCheck(sdk_id, registry.sdk(sdk_id).name, sdk_id in found_ids)
        for sdk_id in AGE_SIGNAL_SDKS
        if sdk_id in known_ids and platform in registry.sdk(sdk_id).platforms
    ) + _platform_age_checks(app)
    declared = tuple(DeclaredPrivacy(m, _attribute(index, m)) for m in app.privacy_manifests)
    reach = data_reach(app.permissions, platform) + tuple(
        r for d in declared for r in declared_reach(d.manifest, d.attributed_to)
    )
    unmatched_files = tuple(
        s
        for s in app.signals
        if s.kind is SignalKind.VERSION_FILE
        and s not in used
        and not _is_platform_version_file(s.value)
    )
    return ScanResult(
        identity=app.identity,
        findings=tuple(findings),
        unmatched_roots=_unmatched_roots(app.packages, matched_packages, app.own_namespaces),
        unmatched_version_files=unmatched_files,
        unmatched_native_libs=tuple(
            s for s in app.signals if s.kind is SignalKind.NATIVE_LIB and s not in used
        ),
        permissions=app.permissions,
        data_reach=reach,
        settings=_settings(findings, app.meta_data, platform),
        age_signals=age,
        queries=tuple(s for s in app.signals if s.kind is SignalKind.MANIFEST_QUERY),
        unreadable=app.unreadable + tuple(u for f in frameworks for u in f.unreadable),
        notes=app.notes + tuple(n for f in frameworks for n in f.notes),
        stats=app.stats,
        registry_size=len(registry.sdks),
        own_namespaces=app.own_namespaces,
        data_reach_note=IOS_NOTE if platform == Platform.IOS else APP_LEVEL_NOTE,
        privacy_manifests=declared,
        entitlements=tuple(s for s in app.signals if s.kind is SignalKind.ENTITLEMENT),
        unmatched_bundles=_unmatched_bundles(app, used),
        frameworks=framework_results(frameworks, registry, native_ids),
    )
