"""What the source input (`inputs.source`) hands to the core: the dependencies a project
declares, and settings calls seen in its code. Nothing here is built or run.

The source input reads dependency files (lock files, build files, a saved Gradle dependency
tree) and returns `SourceSignals`. `sdklens.core.compare` matches them with the registry and,
when a finished app was scanned too, compares the two.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from sdklens.core.evidence import Signal
from sdklens.registry.schema import Sdk


class Ecosystem(StrEnum):
    """The package ecosystem a dependency comes from. The first five match the registry's
    `lockfile_names` prefixes."""

    MAVEN = "maven"  # name is group:artifact
    POD = "pod"  # CocoaPods; name is the pod's root name (Firebase, not Firebase/Analytics)
    SPM = "spm"  # Swift Package Manager; name is the package identity (lower case)
    PUB = "pub"  # Dart / Flutter
    NPM = "npm"  # JavaScript (React Native, Capacitor, Cordova)
    CARTHAGE = "carthage"  # name is owner/repo; matched with the registry's spm: names


class Scope(StrEnum):
    """What a declaration is for. Only RUNTIME and TRANSITIVE dependencies ship in the app."""

    RUNTIME = "runtime"  # implementation, api, runtimeOnly, direct main...
    TRANSITIVE = "transitive"  # pulled in by another dependency (lock files, trees)
    TEST = "test"  # testImplementation, androidTestImplementation...
    DEBUG = "debug"  # debugImplementation: in debug builds only
    DEV = "dev"  # devDependencies, direct dev
    BUILD = "build"  # compileOnly, kapt, ksp, annotationProcessor, classpath, build plugins
    BOM = "bom"  # platform(...): a bill of materials that sets versions, not code
    UNREFERENCED = "unreferenced"  # in a version catalog but not used by a build file read
    OTHER_PLATFORM = "other_platform"  # a Kotlin Multiplatform source set for another target


SHIPPING_SCOPES: frozenset[Scope] = frozenset({Scope.RUNTIME, Scope.TRANSITIVE})


@dataclass(frozen=True, slots=True)
class Dependency:
    """One dependency entry, as one file states it.

    `locked` is true when the version comes from a lock file or a resolved dependency tree:
    those versions are what the build used, so they win over versions in build files.
    `platform` is "android" or "ios" for native dependencies, None for cross-platform ones
    (pub, npm). `flavor` is the Gradle product flavour a declaration is limited to
    (`fdroidImplementation` -> "fdroid"). `conditional` is true when the declaration sits
    inside an `if` block of a build file, so it may not apply to every build.
    """

    ecosystem: Ecosystem
    name: str
    version: str | None
    location: str  # the file, relative to the project folder, and the line: "app/build.gradle:12"
    how: str  # how it was found, in plain words: "gradle.lockfile", "build file", ...
    scope: Scope
    locked: bool = False
    configuration: str | None = None  # implementation, releaseRuntimeClasspath, direct main...
    direct: bool | None = None  # None when the file does not say
    flavor: str | None = None
    platform: str | None = None
    conditional: bool = False

    @property
    def ships(self) -> bool:
        return self.scope in SHIPPING_SCOPES

    @property
    def key(self) -> str:
        """`ecosystem:name`, as the registry writes it."""
        return f"{self.ecosystem.value}:{self.name}"


@dataclass(frozen=True, slots=True)
class CodeQuery:
    """A setting made in code that the source input should look for: the registry key
    (`setTagForChildDirectedTreatment`) and the anchors (package prefixes, framework, pod,
    npm or pub names) of which one must appear in the same file, so a common word in
    unrelated code is not taken for the SDK's setting."""

    sdk_id: str
    key: str
    anchors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CodeHit:
    """A CodeQuery key seen in a source file. `value` is the argument or the assigned value
    when it is a literal (true, 1, "x", a CONSTANT, `called` for a call with no argument),
    else None."""

    sdk_id: str
    key: str
    location: str  # "app/src/main/java/App.kt:42"
    value: str | None


@dataclass(frozen=True, slots=True)
class SourceFile:
    path: str  # relative to the project folder (or the file name of --gradle-deps)
    kind: str  # "gradle.lockfile", "build.gradle", "Podfile.lock", ...
    entries: int  # dependency entries read from it


@dataclass(frozen=True, slots=True)
class SourceSignals:
    """Everything the source input read from one project, before any registry matching."""

    root: str  # the project folder's name (never a full path)
    files: tuple[SourceFile, ...] = ()
    dependencies: tuple[Dependency, ...] = ()
    code_hits: tuple[CodeHit, ...] = ()
    # Library files kept in the project itself (.aar, .jar, .xcframework, .framework):
    # SDKs shipped this way are in the build but in no dependency file.
    vendored: tuple[str, ...] = ()
    app_id: str | None = None  # applicationId, if a build file states it
    version_name: str | None = None
    platform: str | None = None  # "android" or "ios" when the project is for one of them
    unreadable: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    stats: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True, slots=True)
class SourceSdk:
    """A registry SDK that the project's dependency files name."""

    sdk: Sdk
    version: str | None  # from a lock file or tree when there is one, else from a build file
    version_source: str | None
    ships: bool  # some declaration of it ships (not only tests, dev or build tools)
    platforms: tuple[str, ...]  # "android", "ios", or both for cross-platform packages
    evidence: tuple[Signal, ...]
    dependencies: tuple[Dependency, ...]
    hints: tuple[str, ...]  # why it may not be in a build, in plain words

    @property
    def sdk_id(self) -> str:
        return self.sdk.id


@dataclass(frozen=True, slots=True)
class SourceResult:
    signals: SourceSignals
    sdks: tuple[SourceSdk, ...]


class Presence(StrEnum):
    BOTH = "both"
    ONLY_IN_SOURCE = "only_in_source"
    ONLY_IN_BUILD = "only_in_build"


@dataclass(frozen=True, slots=True)
class ComparedSdk:
    sdk_id: str
    name: str
    category: str
    presence: Presence
    build_version: str | None
    source_version: str | None
    # Whether the source declares it to ship in a build for the app's platform (not only for
    # tests, dev, build tools or the other platform); None when the source does not name it.
    source_ships: bool | None
    hints: tuple[str, ...]

    @property
    def version_mismatch(self) -> bool:
        if not self.build_version or not self.source_version:
            return False
        return _norm(self.build_version) != _norm(self.source_version)


def _norm(version: str) -> str:
    return version.strip().lower().removeprefix("v")


@dataclass(frozen=True, slots=True)
class Comparison:
    """The finished app and its source side by side, one item per SDK seen in either."""

    sdks: tuple[ComparedSdk, ...]

    def where(self, presence: Presence) -> tuple[ComparedSdk, ...]:
        return tuple(s for s in self.sdks if s.presence is presence)

    @property
    def version_mismatches(self) -> tuple[ComparedSdk, ...]:
        return tuple(s for s in self.sdks if s.version_mismatch)
