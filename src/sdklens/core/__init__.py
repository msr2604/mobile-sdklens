"""The shared core: evidence model, confidence, the platform interface, the matcher and data
reach.

Platforms, frameworks, inputs and reports talk to each other only through this package.
"""

from sdklens.core.app import (
    REFERENCE,
    AppIdentity,
    AppSignals,
    CodePackage,
    Extractor,
    ExtractorTable,
    InputError,
    InputKind,
    MetaData,
    Permission,
    UnreadableInputError,
    UnsupportedInputError,
)
from sdklens.core.confidence import STRONG_KINDS, WEAK_KINDS, confidence_of, make_finding
from sdklens.core.data_reach import DataReach, data_reach
from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind
from sdklens.core.matcher import (
    LIMITS,
    AgeSignalCheck,
    PackageRoot,
    ScanResult,
    SdkFinding,
    SettingResult,
    SettingStatus,
    match,
)

__all__ = [
    "LIMITS",
    "REFERENCE",
    "STRONG_KINDS",
    "WEAK_KINDS",
    "AgeSignalCheck",
    "AppIdentity",
    "AppSignals",
    "CodePackage",
    "Confidence",
    "DataReach",
    "Extractor",
    "ExtractorTable",
    "Finding",
    "InputError",
    "InputKind",
    "MetaData",
    "PackageRoot",
    "Permission",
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
]
