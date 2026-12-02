"""What a platform module hands to the core: the app's identity and the signals seen in it.

This is the one interface between `platforms/*` (and later `frameworks/*`) and the core. A
platform module implements `Extractor`; the command line registers it in an `ExtractorTable`
for the input kinds it reads; `inputs.binary` picks the extractor for a given file. The core
never imports a platform module.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from sdklens.core.evidence import Signal


class InputKind(StrEnum):
    """The kind of finished app given to `sdklens scan`."""

    APK = "apk"  # one Android APK
    APK_SET = "apk_set"  # a base APK and its split APKs (several files, or a folder of them)
    AAB = "aab"  # an Android App Bundle
    IPA = "ipa"  # an iOS app archive (phase 2)
    IOS_APP = "ios_app"  # an iOS .app folder (phase 2)
    SOURCE = "source"  # a project's source folder: dependency files only, nothing built


class InputError(Exception):
    """Base class for problems with the input. The message is shown to the user."""


class UnsupportedInputError(InputError):
    """The input is of a kind sdklens does not read (yet), or the paths given do not fit."""


class UnreadableInputError(InputError):
    """The input is of a known kind but cannot be read: corrupt, truncated or too large."""


@dataclass(frozen=True, slots=True)
class AppIdentity:
    # "android" or "ios"; "unknown" (core.result.PLATFORM_UNKNOWN) only for a source-only
    # scan whose dependency files are for neither in particular (a JS or Dart project)
    platform: str
    app_id: str | None  # package name or bundle identifier; None for a Gradle report alone
    version_name: str | None
    version_code: str | None
    input_kind: InputKind
    files: tuple[str, ...]  # file names only, never full paths
    # Only part of the app was given (for example a split APK without its base), so most
    # signals could not be read.
    partial: bool = False


@dataclass(frozen=True, slots=True)
class CodePackage:
    """A Java/Kotlin package that defines classes in the app's code."""

    name: str  # dotted, for example com.example.ads.internal
    classes: int  # how many classes it defines
    locations: tuple[str, ...]  # the code files it was seen in (classes.dex, classes2.dex)


@dataclass(frozen=True, slots=True)
class Permission:
    name: str
    max_sdk: int | None  # requested only up to this API level, when set
    location: str


@dataclass(frozen=True, slots=True)
class MetaData:
    """A manifest <meta-data> entry: where SDKs read their settings."""

    name: str
    value: str | None  # None when the entry has no value; REFERENCE when set from a resource
    location: str  # for example "AndroidManifest.xml <application>"


# MetaData.value when the value comes from a resource (@string/x) that is not resolved.
REFERENCE = "(resource reference)"


@dataclass(frozen=True, slots=True)
class ObjcClass:
    """An Objective-C class (or category or protocol) name seen in an iOS binary: defined in
    its class-name section, or referenced through an imported `_OBJC_CLASS_$_` symbol."""

    name: str
    location: str  # the binary, relative to the .app
    imported: bool = False


@dataclass(frozen=True, slots=True)
class CollectedDataType:
    """One NSPrivacyCollectedDataTypes entry of a privacy manifest."""

    type: str  # NSPrivacyCollectedDataType..., as written
    linked: bool | None  # linked to the user's identity; None when not stated
    tracking: bool | None  # used for tracking; None when not stated
    purposes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AccessedApi:
    """One NSPrivacyAccessedAPITypes entry: a required-reason API category and its reasons."""

    type: str
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PrivacyManifest:
    """A PrivacyInfo.xcprivacy file and the bundle it belongs to.

    `bundle_name` is the name the matcher compares with the registry: a framework's name
    without .framework, or a resource bundle's file name (FirebaseCore_Privacy.bundle).
    `own` is true for the app's own bundles (the app, its extensions, frameworks under the
    app's bundle id)."""

    location: str
    bundle: str  # the bundle's path in the app; "" for the app itself
    bundle_name: str
    own: bool
    tracking: bool | None = None
    tracking_domains: tuple[str, ...] = ()
    collected: tuple[CollectedDataType, ...] = ()
    accessed_apis: tuple[AccessedApi, ...] = ()
    error: str | None = None  # why the file could not be read; the fields are then empty


@dataclass(frozen=True, slots=True)
class AppSignals:
    """Everything a platform module saw in one app, before any registry matching.

    `signals` holds the evidence the matcher compares with the registry (components,
    <meta-data> names, native libraries, version files, queries; on iOS framework and resource
    bundles, linked libraries, Swift modules, privacy manifests and entitlements).
    `permissions` holds Android permissions, or on iOS the Info.plist usage-description keys
    (NSCameraUsageDescription...). `meta_data` holds <meta-data> entries, or on iOS the
    Info.plist's top-level values, where SDKs also read their settings. Code packages and
    Objective-C class names are kept apart because there are thousands of them; the matcher
    turns matching ones into evidence.
    """

    identity: AppIdentity
    signals: tuple[Signal, ...] = ()
    packages: tuple[CodePackage, ...] = ()
    permissions: tuple[Permission, ...] = ()
    meta_data: tuple[MetaData, ...] = ()
    # Package roots that are the app's own code (from its package name, application class and
    # launcher activities), so they are never reported as third-party.
    own_namespaces: tuple[str, ...] = ()
    # iOS: Objective-C class names and privacy manifests (empty for Android).
    objc_classes: tuple[ObjcClass, ...] = ()
    privacy_manifests: tuple[PrivacyManifest, ...] = ()
    # Parts of the app that could not be read, each with the reason, in plain words.
    unreadable: tuple[str, ...] = ()
    # Other things worth knowing about how the scan went (obfuscated code, frameworks seen).
    notes: tuple[str, ...] = ()
    stats: tuple[tuple[str, int], ...] = ()  # counts such as ("dex_files", 2)


class Extractor(Protocol):
    """A platform module's entry point: reads an app and returns what it saw."""

    @property
    def name(self) -> str: ...

    @property
    def kinds(self) -> frozenset[InputKind]: ...

    def extract(self, paths: Sequence[Path], kind: InputKind) -> AppSignals:
        """Reads the app. Raises UnreadableInputError when it cannot be read at all."""
        ...


class ExtractorTable:
    """Which extractor reads which input kind. Filled by the command line."""

    def __init__(self, extractors: Iterable[Extractor] = ()) -> None:
        self._by_kind: dict[InputKind, Extractor] = {}
        for extractor in extractors:
            self.register(extractor)

    def register(self, extractor: Extractor) -> None:
        for kind in extractor.kinds:
            if kind in self._by_kind:
                raise ValueError(f"two extractors for {kind}: {self._by_kind[kind].name}")
            self._by_kind[kind] = extractor

    def for_kind(self, kind: InputKind) -> Extractor:
        try:
            return self._by_kind[kind]
        except KeyError:
            raise UnsupportedInputError(f"sdklens cannot read {kind.value} input yet") from None

    @property
    def kinds(self) -> frozenset[InputKind]:
        return frozenset(self._by_kind)
