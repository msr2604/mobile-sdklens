from __future__ import annotations

import contextlib
import struct

import pytest

from helpers import dex
from sdklens.platforms.android.dex import MAX_TYPES, DexError, read_dex


def test_reads_defined_and_referenced_packages() -> None:
    summary = read_dex(
        dex(
            ["com.example.ads.Banner", "com.example.ads.Loader", "com.example.ads.net.Http", "Top"],
            referenced=["android.app.Activity", "java.lang.Object"],
            extra_types=["[I", "I", "[Lcom/other/Thing;"],
        )
    )
    assert summary.version == "035"
    assert summary.classes == 4
    assert summary.packages == {"com.example.ads": 2, "com.example.ads.net": 1, "": 1}
    assert summary.referenced_packages == {"android.app", "java.lang"}
    assert summary.types == 9
    assert summary.methods == 3


@pytest.mark.parametrize("version", [b"035", b"037", b"038", b"039", b"040", b"041"])
def test_accepts_known_versions(version: bytes) -> None:
    assert read_dex(dex(["a.b.C"], version=version)).packages == {"a.b": 1}


def test_container_with_two_dex_files() -> None:
    first, second = dex(["com.one.A"], version=b"041"), dex(["com.two.B"], version=b"041")
    summary = read_dex(first + second)
    assert summary.packages == {"com.one": 1, "com.two": 1}


def test_empty_dex_has_no_packages() -> None:
    summary = read_dex(dex([]))
    assert summary.classes == 0 and summary.packages == {}


def _patched(data: bytes, offset: int, value: int) -> bytes:
    out = bytearray(data)
    struct.pack_into("<I", out, offset, value)
    return bytes(out)


GOOD = dex(["com.example.Foo", "com.example.Bar"], referenced=["java.lang.Object"])


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "too short"),
        (GOOD[:50], "too short"),
        (b"PK\x03\x04" + GOOD[4:], "bad magic"),
        (GOOD[:4] + b"099" + GOOD[7:], "unsupported DEX version"),
        (_patched(GOOD, 40, 0x78563412), "byte order"),
        (_patched(GOOD, 32, len(GOOD) + 1), "only"),
        (_patched(GOOD, 36, 0x10), "header size"),
        (_patched(GOOD, 64, MAX_TYPES + 1), "more than the format allows"),
        (_patched(GOOD, 96, 50), "class definitions but only"),
        (_patched(GOOD, 60, len(GOOD)), "string_ids"),
        (_patched(GOOD, 68, 0), "type_ids"),
        (_patched(GOOD, 100, len(GOOD) - 8), "class_defs"),
        (_patched(GOOD, 0x70 + 4 * 3, 99), "type names string"),  # first type -> string 99
        (_patched(GOOD, 0x70, len(GOOD) + 100), "malformed DEX"),  # string data past the end
        (_patched(GOOD, 0x70 + 4 * 3 + 4 * 3, 7), "names type 7"),  # first class_def
    ],
)
def test_malformed_input_raises_dex_error(data: bytes, message: str) -> None:
    with pytest.raises(DexError, match=message):
        read_dex(data)


def test_unterminated_descriptor() -> None:
    data = bytearray(dex(["com.example.Foo"]))
    data[-1:] = b"x"  # the last string loses its terminator
    with pytest.raises(DexError, match="unterminated"):
        read_dex(bytes(data))


def test_class_def_on_a_non_class_type() -> None:
    data = dex(["com.example.Foo"], extra_types=["[I"])
    # point the one class definition at the array type (index 1)
    defs = struct.unpack_from("<I", data, 100)[0]
    with pytest.raises(DexError, match="not a class type"):
        read_dex(_patched(data, defs, 1))


def test_every_truncation_fails_cleanly() -> None:
    """Any prefix of a valid file is either rejected with DexError or read; nothing else."""
    for end in range(0, len(GOOD), 7):
        with contextlib.suppress(DexError):
            read_dex(GOOD[:end])
