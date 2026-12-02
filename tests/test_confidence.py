from __future__ import annotations

import dataclasses

import pytest

from sdklens.core import (
    STRONG_KINDS,
    WEAK_KINDS,
    Confidence,
    Finding,
    Signal,
    SignalKind,
    confidence_of,
    make_finding,
)

K = SignalKind


def sig(kind: SignalKind, value: str = "x", location: str = "here") -> Signal:
    return Signal(kind, value, location)


def test_every_kind_is_either_strong_or_weak() -> None:
    assert set(SignalKind) == STRONG_KINDS | WEAK_KINDS
    assert not STRONG_KINDS & WEAK_KINDS
    assert {K.STRING, K.MANIFEST_QUERY, K.ENTITLEMENT} == WEAK_KINDS


def test_no_evidence_is_unknown() -> None:
    assert confidence_of([]) is Confidence.UNKNOWN


def test_only_strings_is_low() -> None:
    assert confidence_of([sig(K.STRING), sig(K.STRING, "y")]) is Confidence.LOW


@pytest.mark.parametrize("kind", sorted(STRONG_KINDS))
def test_one_strong_kind_is_medium(kind: SignalKind) -> None:
    assert confidence_of([sig(kind)]) is Confidence.MEDIUM


def test_many_values_of_one_kind_are_still_medium() -> None:
    evidence = [sig(K.CLASS_PREFIX, f"com.example.ads.C{i}") for i in range(20)]
    assert confidence_of(evidence) is Confidence.MEDIUM


def test_a_string_does_not_raise_one_strong_kind() -> None:
    assert confidence_of([sig(K.CLASS_PREFIX), sig(K.STRING)]) is Confidence.MEDIUM


@pytest.mark.parametrize(
    "kinds",
    [
        (K.CLASS_PREFIX, K.MANIFEST_COMPONENT),
        (K.LOCKFILE, K.CLASS_PREFIX),
        (K.FRAMEWORK_BUNDLE, K.PRIVACY_MANIFEST),
        (K.CLASS_PREFIX, K.MANIFEST_COMPONENT, K.VERSION_FILE, K.STRING),
    ],
)
def test_two_strong_kinds_are_high(kinds: tuple[SignalKind, ...]) -> None:
    assert confidence_of([sig(k) for k in kinds]) is Confidence.HIGH


def test_make_finding_computes_confidence_and_keeps_evidence() -> None:
    evidence = [
        sig(K.CLASS_PREFIX, "com.appsflyer", "classes.dex"),
        sig(K.LOCKFILE, "maven:com.appsflyer:af-android-sdk", "gradle.lockfile"),
    ]
    finding = make_finding("appsflyer", None, iter(evidence))
    assert finding == Finding("appsflyer", None, tuple(evidence), Confidence.HIGH)
    assert finding.version is None


def test_records_are_frozen() -> None:
    signal = sig(K.STRING)
    with pytest.raises(dataclasses.FrozenInstanceError):
        signal.value = "changed"  # type: ignore[misc]
    finding = make_finding("x", "1.0", [signal])
    with pytest.raises(dataclasses.FrozenInstanceError):
        finding.confidence = Confidence.HIGH  # type: ignore[misc]
