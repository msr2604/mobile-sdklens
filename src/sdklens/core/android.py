"""Android naming rules the matcher uses: version files named after Maven artifacts, which
version files belong to the platform, and DEX packages matched to registry package prefixes
(or left over as third-party code the registry does not know)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sdklens.core.app import CodePackage
from sdklens.core.evidence import Signal, SignalKind
from sdklens.core.namespaces import is_platform, is_under, looks_obfuscated, root_of
from sdklens.core.packages import MAVEN, PackageName
from sdklens.core.result import PackageRoot

if TYPE_CHECKING:
    from sdklens.core.index import SignalIndex

# Maven groups whose libraries ship <artifact>.properties (with `version=` and `client=`
# lines) at the APK root: Google Play services, Firebase, ML Kit, Play libraries. Seen on real
# APKs. Other groups do not follow it, and short artifact names ("common") would collide.
PROPERTIES_GROUP_PREFIX = "com.google."


def maven_version_files(names: Iterable[PackageName]) -> tuple[str, ...]:
    """Version files named after an SDK's Maven artifacts: Gradle copies a library's
    META-INF/<group>_<artifact>.version file into the APK when the library has one, and
    Google libraries ship <artifact>.properties (see PROPERTIES_GROUP_PREFIX)."""
    out: list[str] = []
    for name in names:
        if name.ecosystem != MAVEN or name.artifact is None or name.group is None:
            continue
        out.append(f"META-INF/{name.group}_{name.artifact}.version")
        if name.group.startswith(PROPERTIES_GROUP_PREFIX):
            out.append(f"{name.artifact}.properties")
    return tuple(out)


def is_platform_version_file(name: str) -> bool:
    """META-INF/androidx.core_core.version -> androidx.core, a platform library."""
    stem = name.removeprefix("META-INF/").rsplit(".", 1)[0]
    return is_platform(stem.split("_", 1)[0])


@dataclass
class _Hits:
    classes: int = 0
    packages: int = 0
    locations: set[str] = field(default_factory=set)


def package_evidence(
    index: SignalIndex, packages: Sequence[CodePackage]
) -> tuple[dict[str, list[Signal]], set[str]]:
    """One CLASS_PREFIX signal per (SDK, registry prefix), and the packages matched."""
    hits: dict[tuple[str, str], _Hits] = defaultdict(_Hits)
    matched: set[str] = set()
    for package in packages:
        found = index.by_prefix(package.name)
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


def unmatched_roots(
    packages: Sequence[CodePackage], matched: set[str], own: Sequence[str]
) -> tuple[PackageRoot, ...]:
    """Third-party package roots no registry SDK matched, most classes first."""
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
