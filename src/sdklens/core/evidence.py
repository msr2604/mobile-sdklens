"""The evidence model: what was seen in an app, and what sdklens concluded from it."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class SignalKind(StrEnum):
    """What kind of thing was seen."""

    CLASS_PREFIX = "class_prefix"  # a Java/Kotlin package or class name in DEX code
    MANIFEST_COMPONENT = "manifest_component"  # an activity, service, receiver or provider
    META_DATA = "meta_data"  # an Android manifest <meta-data> name
    NATIVE_LIB = "native_lib"  # a native library file (.so)
    VERSION_FILE = "version_file"  # a file that names a library and its version
    FRAMEWORK_BUNDLE = "framework_bundle"  # an iOS framework or resource bundle
    OBJC_CLASS = "objc_class"  # an Objective-C class name in a Mach-O binary
    PRIVACY_MANIFEST = "privacy_manifest"  # an SDK's PrivacyInfo.xcprivacy
    LOCKFILE = "lockfile"  # an entry in a dependency lock file
    MANIFEST_QUERY = "manifest_query"  # a package or intent the app asks to see (<queries>)
    STRING = "string"  # a plain string match anywhere


class Confidence(StrEnum):
    """How sure a finding is."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Signal:
    """One thing seen in an app: its kind, the value seen, and where it was found.

    `detail` carries extra facts about the value when there are any: the version a version
    file names, the value of a <meta-data> entry, or how many classes a package match covers.
    """

    kind: SignalKind
    value: str
    location: str
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    """One SDK found in an app, with the evidence behind it."""

    sdk_id: str
    version: str | None
    evidence: tuple[Signal, ...]
    confidence: Confidence
