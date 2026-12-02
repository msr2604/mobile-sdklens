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

from sdklens.core.app import REFERENCE, AppIdentity, AppSignals, CodePackage, MetaData, Permission
from sdklens.core.confidence import make_finding
from sdklens.core.data_reach import APP_LEVEL_NOTE, DataReach, data_reach
from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind
from sdklens.core.namespaces import (
    is_platform,
    is_under,
    looks_obfuscated,
    prefixes,
    root_of,
)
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


class SettingStatus(StrEnum):
    SAFE = "safe"  # set, to the value that is safer for children's data
    NOT_SAFE = "not_safe"  # set, to another value
    NOT_SET = "not_set"  # not in the manifest, so the SDK's default applies
    UNRESOLVED = "unresolved"  # set from a resource that sdklens does not resolve
    NOT_VISIBLE = "not_visible"  # made in code, which a manifest check cannot see
    NOT_CHECKED = "not_checked"  # a kind of setting sdklens does not check yet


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
    sdk_id: str
    name: str
    found: bool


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
        if ecosystem == "maven" and group and artifact:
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


def _index(registry: Registry, platform: str) -> _Index:
    index = _Index()
    if platform != Platform.ANDROID:
        return index  # iOS signals arrive in phase 2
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


def _signal_owner(index: _Index, signal: Signal) -> str | None:
    """The SDK a non-code signal points to, if any."""
    kind, value = signal.kind, signal.value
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


def _version(index: _Index, evidence: Iterable[Signal]) -> tuple[str | None, str | None]:
    """The version from the SDK's version files: files the registry names first, then files
    named after its Maven artifacts."""
    files = [s for s in evidence if s.kind is SignalKind.VERSION_FILE and s.detail]
    files.sort(key=lambda s: s.value not in index.explicit_version_files)
    if not files:
        return None, None
    return files[0].detail, files[0].location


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
    if not where.startswith("manifest meta-data"):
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


def match(app: AppSignals, registry: Registry) -> ScanResult:
    platform = app.identity.platform
    index = _index(registry, platform)
    evidence, matched_packages = _package_evidence(index, app.packages)
    used: set[Signal] = set()
    for signal in app.signals:
        sdk_id = _signal_owner(index, signal)
        if sdk_id is not None:
            evidence[sdk_id].append(signal)
            used.add(signal)

    findings: list[SdkFinding] = []
    for sdk_id in sorted(evidence):
        signals = evidence[sdk_id]
        version, source = _version(index, signals)
        findings.append(
            SdkFinding(make_finding(sdk_id, version, signals), registry.sdk(sdk_id), source)
        )

    found_ids = {f.sdk_id for f in findings}
    known_ids = {s.id for s in registry.sdks}
    age = tuple(
        AgeSignalCheck(sdk_id, registry.sdk(sdk_id).name, sdk_id in found_ids)
        for sdk_id in AGE_SIGNAL_SDKS
        if sdk_id in known_ids and platform in registry.sdk(sdk_id).platforms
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
        data_reach=data_reach(app.permissions),
        settings=_settings(findings, app.meta_data, platform),
        age_signals=age,
        queries=tuple(s for s in app.signals if s.kind is SignalKind.MANIFEST_QUERY),
        unreadable=app.unreadable,
        notes=app.notes,
        stats=app.stats,
        registry_size=len(registry.sdks),
        own_namespaces=app.own_namespaces,
    )
