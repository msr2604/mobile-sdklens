"""Source input in the core: matches a project's dependencies with the registry, and compares
them with a scan of the finished app.

- `code_queries(registry)`: the settings made in code that the source input looks for.
- `match_source(signals, registry)`: the registry SDKs the dependency files name.
- `combine(scan, source)`: the app's scan with the source added: findings seen in both get the
  dependency evidence (two independent kinds, so HIGH), settings made in code show what the
  source sets, and `comparison` lists what is in one but not the other.
- `source_only(source, registry)`: a scan result from the source alone, when no app is given.

Matching uses the registry's `lockfile_names`: an exact `ecosystem:name` match, ignoring the
version. A Maven entry may name a whole group with `maven:<group>:*`. CocoaPods subspecs match
their pod (`Firebase/Analytics` is `Firebase`); Swift package identities and Carthage repository
names match `spm:` entries without regard to case.
"""

from __future__ import annotations

import dataclasses
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence

from sdklens.core.app import AppIdentity, InputKind
from sdklens.core.confidence import make_finding
from sdklens.core.evidence import Signal, SignalKind
from sdklens.core.matcher import (
    AGE_SIGNAL_SDKS,
    AgeSignalCheck,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
)
from sdklens.core.source import (
    CodeHit,
    CodeQuery,
    ComparedSdk,
    Comparison,
    Dependency,
    Ecosystem,
    Presence,
    Scope,
    SourceResult,
    SourceSdk,
    SourceSignals,
)
from sdklens.registry.schema import Registry, Sdk, Setting

SOURCE_LIMITS = (
    "sdklens read the project's dependency files and searched its code for known settings; "
    "it did not build or run anything. Build files are read with simple patterns, not by "
    "Gradle, so flavours, conditions and plugins that add dependencies can be missed or "
    "over-counted; lock files and a saved Gradle dependency tree (--gradle-deps) are exact. "
    "Declared is not the same as shipped: compare with the finished app for that. This is "
    "evidence for review, not legal advice."
)
SOURCE_REACH_NOTE = (
    "Not read: permissions are in the built app's manifest or Info.plist. Scan the finished "
    "app (with --source) to see them."
)
MAX_EVIDENCE = 8  # evidence items per SDK from the source; JSON `source.dependencies` has all

EXPLANATIONS: dict[str, str] = {
    Presence.BOTH.value: (
        "Declared in the source and found in the finished app. The two are read "
        "independently, so these findings are HIGH confidence."
    ),
    Presence.ONLY_IN_SOURCE.value: (
        "Declared in the source but not found in the finished app. Common reasons: the build "
        "removed it (a flavour or a patch, as F-Droid does), it is only for tests, debug "
        "builds or build tools, it is declared for another platform or flavour, the code was "
        "renamed by a shrinker, or sdklens missed it in the app."
    ),
    Presence.ONLY_IN_BUILD.value: (
        "Found in the finished app but not named in the source's dependency files. Common "
        "reasons: another library pulls it in (a transitive dependency, which build files do "
        "not list), it is a library file kept in the project (a vendored .aar, .jar or "
        ".xcframework), or a build plugin adds it."
    ),
    "version_mismatch": (
        "Seen in both, with different versions. The lock file states what the build resolved; "
        "the app states what was packed. A difference can mean the app was built from another "
        "commit, or that another library forced a newer version."
    ),
}


# --- registry index ------------------------------------------------------------------------


@dataclasses.dataclass
class _Index:
    exact: dict[str, str] = dataclasses.field(default_factory=dict)  # "pod:x" -> sdk id
    folded: dict[str, str] = dataclasses.field(default_factory=dict)  # lower-cased spm/pod
    maven_groups: dict[str, str] = dataclasses.field(default_factory=dict)  # group -> sdk id


def _index(registry: Registry) -> _Index:
    index = _Index()
    for sdk in sorted(registry.sdks, key=lambda s: s.id):
        for entry in sdk.signals.lockfile_names:
            ecosystem, _, name = entry.partition(":")
            if ecosystem == "maven" and name.endswith(":*"):
                index.maven_groups.setdefault(name[:-2], sdk.id)
                continue
            index.exact.setdefault(entry, sdk.id)
            if ecosystem in ("spm", "pod"):
                index.folded.setdefault(f"{ecosystem}:{name.lower()}", sdk.id)
    return index


def _owner(index: _Index, dep: Dependency) -> str | None:
    if dep.ecosystem is Ecosystem.MAVEN:
        found = index.exact.get(dep.key)
        if found is None:
            found = index.maven_groups.get(dep.name.partition(":")[0])
        return found
    if dep.ecosystem is Ecosystem.POD:
        root = dep.name.split("/", 1)[0]
        return index.exact.get(f"pod:{root}") or index.folded.get(f"pod:{root.lower()}")
    if dep.ecosystem is Ecosystem.SPM:
        return index.folded.get(f"spm:{dep.name.lower()}")
    if dep.ecosystem is Ecosystem.CARTHAGE:
        repo = dep.name.rsplit("/", 1)[-1].removesuffix(".git")
        return index.folded.get(f"spm:{repo.lower()}")
    return index.exact.get(dep.key)


# --- code settings -------------------------------------------------------------------------


def _anchors(sdk: Sdk) -> tuple[str, ...]:
    """Names, one of which a file must mention for a settings call in it to count: package
    prefixes (Kotlin/Java imports), framework names (Swift/ObjC imports), and package names
    (Dart `package:x/`, JS imports, pod names)."""
    names: list[str] = [*sdk.signals.android_packages, *sdk.signals.ios_frameworks]
    for entry in sdk.signals.lockfile_names:
        ecosystem, _, name = entry.partition(":")
        if ecosystem == "maven":
            continue  # the package prefixes cover Kotlin/Java imports
        names.append(name)
    return tuple(dict.fromkeys(n for n in names if len(n) >= 3))


def code_queries(registry: Registry) -> tuple[CodeQuery, ...]:
    """One query per (SDK, key) for registry settings made in code (`where` starts with
    "code:")."""
    queries: dict[tuple[str, str], CodeQuery] = {}
    for sdk in sorted(registry.sdks, key=lambda s: s.id):
        anchors = _anchors(sdk)
        for setting in sdk.settings:
            if setting.where.startswith("code") and anchors:
                queries.setdefault((sdk.id, setting.key), CodeQuery(sdk.id, setting.key, anchors))
    return tuple(queries.values())


def _hits_by_setting(hits: Iterable[CodeHit]) -> dict[tuple[str, str], list[CodeHit]]:
    out: dict[tuple[str, str], list[CodeHit]] = defaultdict(list)
    for hit in hits:
        out[(hit.sdk_id, hit.key)].append(hit)
    return out


def _from_code(sdk_id: str, setting: Setting, hits: Sequence[CodeHit]) -> SettingResult:
    first = hits[0]
    values = list(dict.fromkeys(h.value for h in hits if h.value is not None))
    value = values[0] if values else None
    if len(values) > 1:
        value = " | ".join(values)
    location = first.location
    if len(hits) > 1:
        location += f" (and {len(hits) - 1} more)"
    return SettingResult(sdk_id, setting, SettingStatus.IN_SOURCE, value, location)


def _code_settings(
    settings: Iterable[SettingResult], hits: Iterable[CodeHit]
) -> tuple[SettingResult, ...]:
    by_setting = _hits_by_setting(hits)
    out = []
    for item in settings:
        found = by_setting.get((item.sdk_id, item.setting.key))
        if item.status is SettingStatus.NOT_VISIBLE and found:
            out.append(_from_code(item.sdk_id, item.setting, found))
        else:
            out.append(item)
    return tuple(out)


# --- matching the source -------------------------------------------------------------------

_SCOPE_TEXT = {
    Scope.TEST: "a test dependency",
    Scope.DEBUG: "a debug-build dependency",
    Scope.DEV: "a development dependency (devDependencies, dev_dependencies)",
    Scope.BUILD: "a build-time dependency (compileOnly, kapt, ksp, classpath)",
    Scope.BOM: "a bill of materials (BOM), which sets versions only",
    Scope.UNREFERENCED: (
        "an unused entry (a version catalog entry no build file read refers to, or a Cordova "
        "plugin kept in the repository that the app does not install)"
    ),
    Scope.OTHER_PLATFORM: "a dependency of a Kotlin Multiplatform source set for another target",
}


def _signal(dep: Dependency) -> Signal:
    parts = [dep.configuration or dep.scope.value]
    if dep.version:
        parts.append(f"version {dep.version}")
    if dep.flavor:
        parts.append(f"flavour {dep.flavor}")
    if dep.conditional:
        parts.append("inside a condition")
    if not dep.ships:
        parts.append("not shipped")
    kind = SignalKind.LOCKFILE if dep.locked else SignalKind.DECLARED_DEPENDENCY
    return Signal(kind, dep.key, dep.location, ", ".join(parts), dep.version)


def _hints(deps: Sequence[Dependency]) -> tuple[str, ...]:
    hints: list[str] = []
    shipping = [d for d in deps if d.ships]
    if not shipping:
        scopes = sorted({_SCOPE_TEXT.get(d.scope, d.scope.value) for d in deps})
        hints.append("not expected in the app: declared only as " + "; or ".join(scopes))
        return tuple(hints)
    flavors = {d.flavor for d in shipping}
    if None not in flavors:
        hints.append(
            "declared only for the product flavour(s) "
            + ", ".join(sorted(f for f in flavors if f))
            + "; a build of another flavour leaves it out"
        )
    if all(d.conditional for d in shipping):
        hints.append("declared inside a condition (`if`) in a build file; some builds skip it")
    return tuple(hints)


def _platforms(deps: Iterable[Dependency], sdk: Sdk) -> tuple[str, ...]:
    seen: set[str] = set()
    for dep in deps:
        if dep.platform is None:
            seen.update(p.value for p in sdk.platforms)
        else:
            seen.add(dep.platform)
    return tuple(sorted(seen))


def _pick_version(deps: Sequence[Dependency]) -> tuple[str | None, str | None]:
    """A lock file's or tree's version first (what the build resolved), shipping ones first."""
    ordered = sorted(deps, key=lambda d: (not d.locked, not d.ships))
    for dep in ordered:
        if dep.version:
            return dep.version, dep.location
    return None, None


def _source_sdk(sdk: Sdk, deps: Sequence[Dependency]) -> SourceSdk:
    version, where = _pick_version(deps)
    ordered = sorted(deps, key=lambda d: (not d.ships, not d.locked, d.location))
    evidence = tuple(dict.fromkeys(_signal(d) for d in ordered))[:MAX_EVIDENCE]
    return SourceSdk(
        sdk=sdk,
        version=version,
        version_source=where,
        ships=any(d.ships for d in deps),
        platforms=_platforms(deps, sdk),
        evidence=evidence,
        dependencies=tuple(deps),
        hints=_hints(deps),
    )


def match_source(signals: SourceSignals, registry: Registry) -> SourceResult:
    index = _index(registry)
    by_sdk: dict[str, list[Dependency]] = defaultdict(list)
    for dep in signals.dependencies:
        sdk_id = _owner(index, dep)
        if sdk_id is not None:
            by_sdk[sdk_id].append(dep)
    sdks = tuple(_source_sdk(registry.sdk(i), by_sdk[i]) for i in sorted(by_sdk))
    return SourceResult(signals, sdks)


# --- comparing with the finished app -------------------------------------------------------


def _for_platform(item: SourceSdk, platform: str) -> SourceSdk | None:
    """The SDK as the source declares it for one platform, or None when it is declared only
    for the other one."""
    deps = [d for d in item.dependencies if d.platform in (None, platform)]
    if not deps:
        return None
    return _source_sdk(item.sdk, deps)


def _only_in_build_hints(signals: SourceSignals, platform: str) -> tuple[str, ...]:
    hints: list[str] = []
    locked = any(d.locked and d.platform in (None, platform) for d in signals.dependencies)
    if not locked:
        hints.append(
            "the source has no lock file or dependency tree for this platform, and build "
            "files list direct dependencies only: it is likely pulled in by another library"
            + (" (give --gradle-deps to see the full tree)" if platform == "android" else "")
        )
    else:
        hints.append("not in the lock files read: likely vendored, or added by a build plugin")
    if signals.vendored:
        hints.append(
            f"the project keeps {len(signals.vendored)} library file(s) in its tree "
            f"(for example {signals.vendored[0]}); it may be in one of them"
        )
    return tuple(hints)


def _with_source(finding: SdkFinding, item: SourceSdk) -> SdkFinding:
    evidence = finding.evidence + item.evidence
    version, where = finding.version, finding.version_source
    if version is None and item.version:
        version, where = item.version, item.version_source
    return dataclasses.replace(
        finding,
        finding=make_finding(finding.sdk_id, version, evidence),
        version_source=where,
    )


def _other_platform_hint(item: SourceSdk, platform: str) -> str:
    others = sorted({d.platform for d in item.dependencies if d.platform} - {platform})
    files = sorted({d.location.split(":", 1)[0] for d in item.dependencies})
    return (
        f"declared only for {', '.join(others) or 'another platform'} "
        f"({', '.join(files[:3])}), not for {platform}: not expected in this app"
    )


def combine(scan: ScanResult, source: SourceResult) -> ScanResult:
    """The app's scan with the source added and compared."""
    platform = scan.identity.platform
    declared: dict[str, SourceSdk] = {}
    elsewhere: dict[str, SourceSdk] = {}  # declared for the other platform only
    for item in source.sdks:
        relevant = _for_platform(item, platform)
        if relevant is None:
            elsewhere[item.sdk_id] = item
        else:
            declared[item.sdk_id] = relevant
    findings: list[SdkFinding] = []
    compared: list[ComparedSdk] = []
    for finding in scan.findings:
        declared_item = declared.get(finding.sdk_id)
        if declared_item is None:
            hints = _only_in_build_hints(source.signals, platform)
            if finding.sdk_id in elsewhere:
                hints += (_other_platform_hint(elsewhere[finding.sdk_id], platform),)
            findings.append(finding)
            compared.append(
                ComparedSdk(
                    finding.sdk_id,
                    finding.sdk.name,
                    finding.sdk.category,
                    Presence.ONLY_IN_BUILD,
                    finding.version,
                    None,
                    None,
                    hints,
                )
            )
            continue
        findings.append(_with_source(finding, declared_item))
        compared.append(
            ComparedSdk(
                finding.sdk_id,
                finding.sdk.name,
                finding.sdk.category,
                Presence.BOTH,
                finding.version,
                declared_item.version,
                declared_item.ships,
                () if declared_item.ships else declared_item.hints,
            )
        )
    found = {f.sdk_id for f in scan.findings}
    only_source: list[ComparedSdk] = []
    for sdk_id, item in sorted(declared.items()):
        if sdk_id not in found:
            only_source.append(
                ComparedSdk(
                    sdk_id,
                    item.sdk.name,
                    item.sdk.category,
                    Presence.ONLY_IN_SOURCE,
                    None,
                    item.version,
                    item.ships,
                    item.hints,
                )
            )
    for sdk_id, item in sorted(elsewhere.items()):
        if sdk_id not in found:
            only_source.append(
                ComparedSdk(
                    sdk_id,
                    item.sdk.name,
                    item.sdk.category,
                    Presence.ONLY_IN_SOURCE,
                    None,
                    item.version,
                    False,
                    (_other_platform_hint(item, platform),),
                )
            )
    # Declared to ship first: those are the differences worth a look.
    only_source.sort(key=lambda c: (not c.source_ships, c.sdk_id))
    return dataclasses.replace(
        scan,
        findings=tuple(findings),
        settings=_code_settings(scan.settings, source.signals.code_hits),
        unreadable=scan.unreadable + tuple(f"source: {u}" for u in source.signals.unreadable),
        notes=scan.notes + tuple(f"source: {n}" for n in source.signals.notes),
        limits=f"{scan.limits} With --source: {SOURCE_LIMITS}",
        source=source,
        comparison=Comparison(tuple(compared + only_source)),
    )


# --- the source alone ----------------------------------------------------------------------


def _source_settings(
    findings: Sequence[SdkFinding], platform: str, hits: Iterable[CodeHit]
) -> tuple[SettingResult, ...]:
    by_setting = _hits_by_setting(hits)
    results: list[SettingResult] = []
    for item in findings:
        for setting in item.sdk.settings:
            if platform in ("android", "ios") and setting.platform != platform:
                continue
            found = by_setting.get((item.sdk_id, setting.key))
            if found:
                results.append(_from_code(item.sdk_id, setting, found))
            elif setting.where.startswith("code"):
                results.append(
                    SettingResult(item.sdk_id, setting, SettingStatus.NOT_VISIBLE, None, None)
                )
            else:
                results.append(
                    SettingResult(item.sdk_id, setting, SettingStatus.NOT_CHECKED, None, None)
                )
    return tuple(results)


_SAFE_ID = re.compile(r"[^A-Za-z0-9._-]")


def source_only(source: SourceResult, registry: Registry) -> ScanResult:
    """A scan result from the source alone. Findings are the SDKs declared to ship (for the
    project's platform, when it has one); the rest are in `source.sdks`."""
    signals = source.signals
    platform = signals.platform or "unknown"
    findings: list[SdkFinding] = []
    for item in source.sdks:
        deps = [
            d
            for d in item.dependencies
            if d.ships and (platform == "unknown" or d.platform in (None, platform))
        ]
        if not deps:
            continue
        relevant = _source_sdk(item.sdk, deps)
        findings.append(
            SdkFinding(
                make_finding(item.sdk_id, relevant.version, relevant.evidence),
                item.sdk,
                relevant.version_source,
            )
        )
    found = {f.sdk_id for f in findings}
    known = {s.id for s in registry.sdks}
    age = tuple(
        AgeSignalCheck(sdk_id, registry.sdk(sdk_id).name, sdk_id in found)
        for sdk_id in AGE_SIGNAL_SDKS
        if sdk_id in known
    )
    identity = AppIdentity(
        platform=platform,
        app_id=signals.app_id or _SAFE_ID.sub("_", signals.root) or "source",
        version_name=signals.version_name,
        version_code=None,
        input_kind=InputKind.SOURCE,
        files=(signals.root,),
    )
    return ScanResult(
        identity=identity,
        findings=tuple(findings),
        unmatched_roots=(),
        unmatched_version_files=(),
        unmatched_native_libs=(),
        permissions=(),
        data_reach=(),
        settings=_source_settings(findings, platform, signals.code_hits),
        age_signals=age,
        queries=(),
        unreadable=signals.unreadable,
        notes=signals.notes,
        stats=signals.stats,
        registry_size=len(registry.sdks),
        data_reach_note=SOURCE_REACH_NOTE,
        limits=SOURCE_LIMITS,
        source=source,
    )
