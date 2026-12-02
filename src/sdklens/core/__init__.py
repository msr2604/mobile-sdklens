"""The shared core: evidence model, confidence, the platform interface, the matcher and data
reach.

Platforms, frameworks, inputs and reports talk to each other only through this package.
"""

from sdklens.core.app import (
    REFERENCE,
    AccessedApi,
    AppIdentity,
    AppSignals,
    CodePackage,
    CollectedDataType,
    Extractor,
    ExtractorTable,
    InputError,
    InputKind,
    MetaData,
    ObjcClass,
    Permission,
    PrivacyManifest,
    UnreadableInputError,
    UnsupportedInputError,
)
from sdklens.core.confidence import STRONG_KINDS, WEAK_KINDS, confidence_of, make_finding
from sdklens.core.data_reach import APP, BUNDLE_PREFIX, DataReach, data_reach
from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind
from sdklens.core.matcher import (
    LIMITS,
    PLATFORM_AGE_APIS,
    AgeSignalCheck,
    DeclaredPrivacy,
    PackageRoot,
    PlatformAgeApi,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
    match,
)
from sdklens.core.ownership import Fact, Ownership, ownership

__all__ = [
    "APP",
    "BUNDLE_PREFIX",
    "LIMITS",
    "PLATFORM_AGE_APIS",
    "REFERENCE",
    "STRONG_KINDS",
    "WEAK_KINDS",
    "AccessedApi",
    "AgeSignalCheck",
    "AppIdentity",
    "AppSignals",
    "CodePackage",
    "CollectedDataType",
    "Confidence",
    "DataReach",
    "DeclaredPrivacy",
    "Extractor",
    "ExtractorTable",
    "Fact",
    "Finding",
    "InputError",
    "InputKind",
    "MetaData",
    "ObjcClass",
    "Ownership",
    "PackageRoot",
    "Permission",
    "PlatformAgeApi",
    "PrivacyManifest",
    "ScanResult",
    "SdkFinding",
    "SettingResult",
    "SettingStatus",
    "Signal",
    "SignalKind",
    "UnreadableInputError",
    "UnsupportedInputError",
    "confidence_of",
    "data_reach",
    "make_finding",
    "match",
    "ownership",
]
