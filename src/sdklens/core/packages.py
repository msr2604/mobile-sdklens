"""Package names from the registry's `lockfile_names`, parsed once, and the one index that maps
a package of any ecosystem to the registry SDK that names it.

Every part of sdklens that compares a package name with the registry uses this index: the
source input (dependency files), the framework analyzers' npm and pub packages, the Android
version files named after Maven artifacts, and the code-settings anchors. So a name matches
the same way wherever it was seen.

Matching rules (`PackageIndex.owner`):

- Every ecosystem: the exact `ecosystem:name`.
- `maven:<group>:<artifact>` matches that artifact; `maven:<group>:*` matches every artifact
  of the group (an exact artifact entry wins over a group entry).
- `pod`: a subspec matches its pod (`Firebase/Analytics` is `Firebase`); then without regard
  to case.
- `spm`: without regard to case (Swift package identities are lower case). A Carthage
  repository (`owner/repo`) matches the `spm:` entry named like the repository.
- `npm` and `pub`: exact (both ecosystems use lower-case names).

When two SDKs list the same name, the first SDK id in alphabetical order wins, every run.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from sdklens.registry.schema import Registry, Sdk

MAVEN = "maven"
POD = "pod"
SPM = "spm"
PUB = "pub"
NPM = "npm"
CARTHAGE = "carthage"  # not a registry ecosystem: matched with the spm: names
ECOSYSTEMS = frozenset({MAVEN, POD, SPM, PUB, NPM})
WILDCARD = "*"


@dataclass(frozen=True, slots=True)
class PackageName:
    """One `lockfile_names` entry. For Maven, `name` is `group:artifact` (or `group:*`)."""

    ecosystem: str
    name: str
    group: str | None = None  # Maven only
    artifact: str | None = None  # Maven only; None for a whole group (`group:*`)

    @property
    def wildcard(self) -> bool:
        return self.ecosystem == MAVEN and self.artifact is None

    @property
    def key(self) -> str:
        return f"{self.ecosystem}:{self.name}"


def parse_package_name(entry: str) -> PackageName | None:
    """`maven:g:a`, `maven:g:*`, `pod:X`, `spm:x`, `npm:x`, `pub:x` -> a PackageName; None for
    an entry no index can match (an unknown ecosystem, a Maven entry without an artifact)."""
    ecosystem, _, rest = entry.partition(":")
    if ecosystem not in ECOSYSTEMS or not rest:
        return None
    if ecosystem != MAVEN:
        return PackageName(ecosystem, rest)
    group, _, artifact = rest.partition(":")
    if not group or not artifact or ":" in artifact:
        return None
    return PackageName(MAVEN, rest, group, None if artifact == WILDCARD else artifact)


def package_names(sdk: Sdk) -> tuple[PackageName, ...]:
    """The SDK's lockfile_names, parsed; entries that cannot match anything are left out."""
    parsed = (parse_package_name(entry) for entry in sdk.signals.lockfile_names)
    return tuple(p for p in parsed if p is not None)


@dataclass
class PackageIndex:
    """Package name -> registry SDK id, for every ecosystem (see the module docstring)."""

    exact: dict[str, str] = field(default_factory=dict)  # "pod:Firebase" -> sdk id
    folded: dict[str, str] = field(default_factory=dict)  # "spm:firebase-ios-sdk" -> sdk id
    maven_groups: dict[str, str] = field(default_factory=dict)  # group -> sdk id
    by_sdk: dict[str, tuple[PackageName, ...]] = field(default_factory=dict)

    @classmethod
    def build(cls, sdks: Iterable[Sdk]) -> PackageIndex:
        index = cls()
        for sdk in sorted(sdks, key=lambda s: s.id):
            names = package_names(sdk)
            index.by_sdk[sdk.id] = names
            for name in names:
                if name.wildcard:
                    assert name.group is not None
                    index.maven_groups.setdefault(name.group, sdk.id)
                    continue
                index.exact.setdefault(name.key, sdk.id)
                if name.ecosystem in (POD, SPM):
                    index.folded.setdefault(f"{name.ecosystem}:{name.name.lower()}", sdk.id)
        return index

    def owner(self, ecosystem: str, name: str) -> str | None:
        """The SDK a package is part of, or None."""
        if ecosystem == MAVEN:
            found = self.exact.get(f"{MAVEN}:{name}")
            return found or self.maven_groups.get(name.partition(":")[0])
        if ecosystem == POD:
            root = name.split("/", 1)[0]
            return self.exact.get(f"{POD}:{root}") or self.folded.get(f"{POD}:{root.lower()}")
        if ecosystem == SPM:
            return self.folded.get(f"{SPM}:{name.lower()}")
        if ecosystem == CARTHAGE:
            repo = name.rsplit("/", 1)[-1].removesuffix(".git")
            return self.folded.get(f"{SPM}:{repo.lower()}")
        return self.exact.get(f"{ecosystem}:{name}")

    def names(self, sdk_id: str) -> tuple[PackageName, ...]:
        return self.by_sdk.get(sdk_id, ())


_CACHE: dict[int, tuple[Registry, PackageIndex]] = {}


def package_index(registry: Registry) -> PackageIndex:
    """The index for a registry, built once per registry object."""
    cached = _CACHE.get(id(registry))
    if cached is not None and cached[0] is registry:
        return cached[1]
    index = PackageIndex.build(registry.sdks)
    _CACHE.clear()  # one registry per run; do not keep old ones alive
    _CACHE[id(registry)] = (registry, index)
    return index
