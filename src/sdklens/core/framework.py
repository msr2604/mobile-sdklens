"""The interface for cross-platform framework analyzers (React Native, Flutter), and the
read-only file access they use.

A React Native or Flutter app is still an Android or iOS app on the outside: the platform
extractors find the native SDKs its plugins bundle. A framework analyzer adds what only the
framework's own files show: the framework and its version, and the npm or pub packages the app
was built with. It reads those files through `AppFiles`, which each platform module provides
(zip entries of an APK or App Bundle, files of an .ipa or .app), so an analyzer never knows or
imports the platform. The command line wires analyzers in, like extractors and reports.
"""

from __future__ import annotations

import re
import zipfile
import zlib
from collections.abc import Collection, Iterable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import IO, Protocol, runtime_checkable

from sdklens.core.app import AppSignals, InputKind
from sdklens.core.confidence import STRONG_KINDS
from sdklens.core.evidence import Signal
from sdklens.core.packages import NPM as NPM  # the ecosystems of framework packages
from sdklens.core.packages import PUB as PUB
from sdklens.core.packages import package_index
from sdklens.registry.schema import Registry


class PackageRole(StrEnum):
    """What a package is to the app. Only DEPENDENCY packages are third-party code."""

    DEPENDENCY = "dependency"
    FRAMEWORK = "framework"  # part of the framework itself (Flutter's own `flutter` package)
    APP = "app"  # the app's own code (the Dart package that holds main.dart)
    GENERATED = "generated"  # made by the build (Flutter's `flutter_gen` localizations)


# Errors reading an entry of a zip archive or a file.
FILE_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError)

# A zip entry that inflates more than this many times its stored size, once it is larger
# than RATIO_FLOOR, is not read: real code and assets compress 2-10x, zeros 1000x. This stops
# a small archive from making sdklens inflate gigabytes ("zip bomb").
MAX_RATIO = 200
RATIO_FLOOR = 1 << 20


def inflates_too_much(info: zipfile.ZipInfo) -> bool:
    """True for a zip entry whose compression ratio is too high to be real app content."""
    if info.file_size <= RATIO_FLOOR:
        return False
    return info.file_size > MAX_RATIO * max(info.compress_size, 1)


def ratio_note(name: str, info: zipfile.ZipInfo) -> str:
    ratio = info.file_size // max(info.compress_size, 1)
    return (
        f"{name}: inflates {ratio} times its stored size ({info.file_size >> 20} MiB); not read "
        "(real app files compress far less, so this looks like a zip bomb)"
    )


SCAN_CHUNK = 4 << 20  # bytes read at a time when scanning a file for strings
SCAN_OVERLAP = 1024  # kept from the previous chunk, so a string across two chunks is found
MAX_MATCH = 512  # patterns given to scan_file() must not match more than this many bytes


class AppFiles(Protocol):
    """Read-only access to the files of one app, by path inside the app.

    Android: paths inside the APK (`assets/index.android.bundle`, `lib/arm64-v8a/libapp.so`,
    `classes.dex`); an App Bundle's module files are given the same way. iOS: paths inside
    the .app (`main.jsbundle`, `Frameworks/App.framework/App`). `location` is how a path is
    shown in evidence (with the APK's name when several were given)."""

    @property
    def names(self) -> Collection[str]: ...

    def size(self, name: str) -> int: ...

    def read(self, name: str, limit: int) -> bytes | None:
        """The whole file, or None when it is larger than `limit` bytes."""
        ...

    def open(self, name: str) -> AbstractContextManager[IO[bytes]]:
        """A stream of the file, for files too large to read at once."""
        ...

    def location(self, name: str) -> str: ...


@runtime_checkable
class FileSource(Protocol):
    """A platform extractor that can also hand out its app's files to framework analyzers."""

    def open_files(
        self, paths: Sequence[Path], kind: InputKind
    ) -> AbstractContextManager[AppFiles]: ...


@dataclass(frozen=True, slots=True)
class FrameworkPackage:
    """A package of the framework's ecosystem (npm or pub) seen in the app, with the evidence.

    Evidence of kind NPM_PACKAGE or PUB_PACKAGE comes from a structured source that names the
    package exactly (a module path, a `package:` URI, a plugin list); evidence of kind STRING
    is a plain string match, which is weak."""

    ecosystem: str  # NPM or PUB
    name: str
    evidence: tuple[Signal, ...]
    version: str | None = None
    role: PackageRole = PackageRole.DEPENDENCY

    @property
    def strong(self) -> bool:
        return any(s.kind in STRONG_KINDS for s in self.evidence)


@dataclass(frozen=True, slots=True)
class FrameworkSignals:
    """What a framework analyzer saw: the framework, its version if visible, and packages."""

    id: str  # react_native, flutter
    name: str  # for people: "React Native"
    version: str | None = None
    version_source: str | None = None
    # Other facts, in order: ("bundle", "hermes"), ("hermes_bytecode_version", "96")...
    details: tuple[tuple[str, str], ...] = ()
    packages: tuple[FrameworkPackage, ...] = ()
    unreadable: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


class FrameworkAnalyzer(Protocol):
    """A framework module's entry point."""

    @property
    def name(self) -> str: ...

    def detect(self, app: AppSignals, files: AppFiles) -> bool:
        """True when the app is built with this framework. Cheap: looks at file names."""
        ...

    def analyze(self, app: AppSignals, files: AppFiles) -> FrameworkSignals:
        """Reads the framework's files. Problems go to `unreadable`; it does not raise for
        a damaged or unsupported file."""
        ...


@dataclass(frozen=True, slots=True)
class PackageLink:
    """A framework package and the registry SDK its name maps to (lockfile_names `npm:` or
    `pub:`), if any. `native` is true when that SDK was also found by the platform's own
    evidence (classes, frameworks, libraries): the plugin wraps a native SDK that is there."""

    package: FrameworkPackage
    sdk_id: str | None
    native: bool


@dataclass(frozen=True, slots=True)
class FrameworkResult:
    framework: FrameworkSignals
    links: tuple[PackageLink, ...]


def analyze_frameworks(
    app: AppSignals, files: AppFiles, analyzers: Iterable[FrameworkAnalyzer]
) -> tuple[FrameworkSignals, ...]:
    """Runs every analyzer whose framework the app uses. An analyzer that fails on a file it
    could not read is reported as unreadable, not as a crash of the whole scan."""
    found: list[FrameworkSignals] = []
    for analyzer in analyzers:
        try:
            if not analyzer.detect(app, files):
                continue
            found.append(analyzer.analyze(app, files))
        except (*FILE_ERRORS, ValueError, TypeError, AttributeError, IndexError, KeyError) as e:
            found.append(
                FrameworkSignals(
                    analyzer.name,
                    analyzer.name,
                    unreadable=(f"{analyzer.name} files: unreadable ({type(e).__name__}: {e})",),
                )
            )
    return tuple(found)


@dataclass(frozen=True, slots=True)
class ScanHits:
    """What `scan_file` found: each distinct match (its groups), and whether the cap was hit."""

    matches: tuple[tuple[bytes, ...], ...]
    scanned: int
    truncated: bool


def scan_file(files: AppFiles, name: str, pattern: re.Pattern[bytes], limit: int) -> ScanHits:
    """Every distinct match of `pattern` in the file, read in chunks so memory stays small.
    Reads at most `limit` bytes. `pattern` must not match more than MAX_MATCH bytes; a match
    that touches the end of a chunk is taken from the next chunk instead, so it is never cut."""
    seen: dict[tuple[bytes, ...], None] = {}
    scanned = 0
    tail = b""
    with files.open(name) as f:
        while scanned < limit:
            data = f.read(min(SCAN_CHUNK, limit - scanned))
            final = not data or scanned + len(data) >= limit
            scanned += len(data)
            buffer = tail + data
            for m in pattern.finditer(buffer):
                if m.end() < len(tail):
                    continue  # taken from the previous chunk
                if m.end() >= len(buffer) and not final:
                    continue  # may be cut; the next chunk has it whole
                seen.setdefault(m.groups() or (m.group(0),), None)
            if not data:
                break
            tail = buffer[-SCAN_OVERLAP:]
            if final:
                break
    truncated = scanned >= limit and files.size(name) > limit
    return ScanHits(tuple(seen), scanned, truncated)


def framework_evidence(
    frameworks: Sequence[FrameworkSignals], registry: Registry
) -> dict[str, list[Signal]]:
    """The evidence framework packages add to registry SDKs: sdk id -> signals."""
    index = package_index(registry)
    evidence: dict[str, list[Signal]] = {}
    for framework in frameworks:
        for package in framework.packages:
            sdk_id = index.owner(package.ecosystem, package.name)
            if sdk_id is not None and package.role is PackageRole.DEPENDENCY:
                evidence.setdefault(sdk_id, []).extend(package.evidence)
    return evidence


def framework_results(
    frameworks: Sequence[FrameworkSignals], registry: Registry, native_ids: Collection[str]
) -> tuple[FrameworkResult, ...]:
    """Each framework with its packages linked to registry SDKs. `native_ids` are the SDKs
    the platform's own evidence found."""
    index = package_index(registry)
    results = []
    for framework in frameworks:
        links = []
        for package in framework.packages:
            sdk_id = index.owner(package.ecosystem, package.name)
            if package.role is not PackageRole.DEPENDENCY:
                sdk_id = None
            links.append(PackageLink(package, sdk_id, sdk_id is not None and sdk_id in native_ids))
        results.append(FrameworkResult(framework, tuple(links)))
    return tuple(results)
