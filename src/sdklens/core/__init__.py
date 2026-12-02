"""The shared core: evidence model and confidence. Later: matcher and data reach (phase 1).

Platforms, frameworks, inputs and reports talk to each other only through this package.
"""

from sdklens.core.confidence import STRONG_KINDS, WEAK_KINDS, confidence_of, make_finding
from sdklens.core.evidence import Confidence, Finding, Signal, SignalKind

__all__ = [
    "STRONG_KINDS",
    "WEAK_KINDS",
    "Confidence",
    "Finding",
    "Signal",
    "SignalKind",
    "confidence_of",
    "make_finding",
]
