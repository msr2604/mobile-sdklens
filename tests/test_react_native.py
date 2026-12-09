from __future__ import annotations

import io
import struct

import pytest

from framework_helpers import MemoryFiles, hermes
from sdklens.core import AppIdentity, AppSignals, CodePackage, InputKind, SignalKind
from sdklens.frameworks.react_native import ReactNativeAnalyzer
from sdklens.frameworks.react_native.hermes import (
    MAX_DECODED,
    SUPPORTED_VERSIONS,
    HermesError,
    UnsupportedHermesVersion,
    is_hermes,
    read_strings,
)
from sdklens.frameworks.react_native.names import Names

BUNDLE = "assets/index.android.bundle"


def _app(packages: tuple[str, ...] = ()) -> AppSignals:
    identity = AppIdentity("android", "com.example.app", None, None, InputKind.APK, ("a.apk",))
    return AppSignals(
        identity, packages=tuple(CodePackage(p, 1, ("classes.dex",)) for p in packages)
    )


# --- Hermes reader ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", [62, 96, 97, 98, 99, 100])
def test_hermes_string_table(version: int) -> None:
    long = "x" * 300  # through the overflow table
    strings = ["$$typeof", "Animated", "café", "☃ snow", long, ""]
    data = hermes(strings, version=version)
    assert is_hermes(data)
    table = read_strings(io.BytesIO(data), len(data))
    assert table.version == version
    assert table.strings == tuple(strings)


def test_hermes_unsupported_version_fails_closed() -> None:
    data = hermes(["a"], version=101)
    assert 101 not in SUPPORTED_VERSIONS
    with pytest.raises(UnsupportedHermesVersion, match="unsupported Hermes bytecode version 101"):
        read_strings(io.BytesIO(data), len(data))


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"not hermes at all" * 10, "not a Hermes"),
        (hermes(["abc"], file_length=10_000), "gives a length of 10000"),
        (hermes(["abc"])[:100], "not a Hermes"),
    ],
)
def test_hermes_damaged(data: bytes, message: str) -> None:
    with pytest.raises(HermesError, match=message):
        read_strings(io.BytesIO(data), len(data))


def test_hermes_string_past_storage() -> None:
    data = bytearray(hermes(["abcdef"], functions=0, string_kinds=0, identifiers=0))
    # The one small entry: length 6 at offset 0; make it claim offset 100.
    entry = 0 | (100 << 1) | (6 << 24)
    data[128:132] = entry.to_bytes(4, "little")
    with pytest.raises(HermesError, match="past the string storage"):
        read_strings(io.BytesIO(bytes(data)), len(data))


def _shared_storage(entries: int, storage: int) -> bytes:
    """A Hermes file whose every small entry points at one overflow entry that spans the
    whole storage: `entries` strings of `storage` bytes each from one copy of the bytes."""
    body = struct.pack("<I", 255 << 24) * entries + struct.pack("<II", 0, storage)
    body += b"A" * storage + b"\0" * (-storage % 4)
    header = struct.pack("<QI", 0x1F1903C103BC1FC6, 96) + b"\x11" * 20
    header += struct.pack("<8I", 128 + len(body), 0, 0, 0, 0, entries, 1, storage)
    return header + b"\0" * (128 - len(header)) + body


def test_hermes_strings_that_share_storage_are_capped() -> None:
    # 1,000 entries x 1 KiB from a 5 KB file: 1 MiB of strings. The cap stops the reader
    # before it copies more than `max_decoded` bytes, whatever the entry count.
    data = _shared_storage(1000, 1024)
    assert len(data) < 6000
    with pytest.raises(HermesError, match="add up to more than"):
        read_strings(io.BytesIO(data), len(data), max_decoded=64 * 1024)
    # The same file is fine when the strings fit the cap.
    table = read_strings(io.BytesIO(data), len(data), max_decoded=1000 * 1024)
    assert len(table.strings) == 1000
    assert len(table.strings[0]) == 1024


def test_hermes_bomb_is_unreadable_not_read() -> None:
    # 280 KB in, 70 MiB of strings out without the cap (the default cap is 64 MiB).
    data = _shared_storage(70_000, 1024 + 28)
    assert MAX_DECODED < 70_000 * (1024 + 28)
    result = ReactNativeAnalyzer().analyze(_app(), MemoryFiles({BUNDLE: data}))
    assert result.packages == ()
    assert len(result.unreadable) == 1
    assert (
        "Hermes string table unreadable (the strings add up to more than 64 MiB"
        in (result.unreadable[0])
    )


# --- names in text -----------------------------------------------------------------------------


def test_names_strong_from_module_paths_weak_from_messages() -> None:
    names = Names()
    names.add_all(
        [
            "node_modules/react-native-paper/src/assets",
            "/assets/node_modules/@react-navigation/elements/lib/commonjs/assets",
            "Please check the react-native-screens README for more details",
            "It can now be installed and imported from '@react-native-community/slider' "
            "instead of 'react-native'. See https://github.com/",
            "It can now be installed and imported from `react-native-old-thing` instead of "
            "`react-native`.",
            "Cannot find module 'react-native-reanimated'",
            'dependencies:{"@jest/create-cache-key-function":"^27","react-native-codegen":"^0.0.7"}',
            "@babel/helpers - typeof",
            "react-native-renderer",
            "Paper: react-native-paper is used",
        ]
    )
    assert set(names.paths) == {"react-native-paper", "@react-navigation/elements"}
    assert set(names.texts) == {"react-native-screens"}


# --- the analyzer --------------------------------------------------------------------------------


def test_hermes_bundle() -> None:
    bundle = hermes(
        [
            "node_modules/react-native-paper/src/assets",
            "Please check the react-native-screens README",
            "node_modules/@react-native/assets-registry/registry",
        ]
    )
    files = MemoryFiles({BUNDLE: bundle})
    analyzer = ReactNativeAnalyzer()
    assert analyzer.detect(_app(), files)
    result = analyzer.analyze(_app(), files)
    assert dict(result.details)["bundle_format"] == "hermes"
    assert dict(result.details)["hermes_bytecode_version"] == "96"
    by_name = {p.name: p for p in result.packages}
    assert by_name["react-native-paper"].strong
    assert by_name["react-native-paper"].evidence[0].kind is SignalKind.NPM_PACKAGE
    assert not by_name["react-native-screens"].strong
    assert by_name["react-native-screens"].evidence[0].kind is SignalKind.STRING
    assert by_name["@react-native/assets-registry"].role == "framework"
    assert not result.unreadable


def test_unsupported_hermes_is_unreadable_not_a_crash() -> None:
    files = MemoryFiles({"main.jsbundle": hermes(["node_modules/x/y"], version=101)})
    result = ReactNativeAnalyzer().analyze(_app(), files)
    assert result.packages == ()
    assert result.unreadable == (
        "main.jsbundle: unreadable: unsupported Hermes bytecode version 101; its strings were "
        "not read",
    )


def test_plain_bundle_with_version() -> None:
    js = (
        b"var __BUNDLE_START_TIME__=this.nativePerformanceNow?nativePerformanceNow():Date.now();"
        b"__d(function(g,r,i,a,m,e,d){e.version={major:0,minor:59,patch:9,prerelease:null}},96,[]);"
        b'__d(function(g,r,i,a,m,e,d){m.exports={httpServerLocation:"/assets/node_modules/'
        b'react-native-ratings/src/images"}},97,[]);'
        b'throw new Error("[react-native-gesture-handler] bad")'
    )
    result = ReactNativeAnalyzer().analyze(_app(), MemoryFiles({BUNDLE: js}))
    assert result.version == "0.59.9"
    assert result.version_source == BUNDLE
    assert {(p.name, p.strong) for p in result.packages} == {
        ("react-native-ratings", True),
        ("react-native-gesture-handler", False),
    }


def test_no_names_says_so() -> None:
    result = ReactNativeAnalyzer().analyze(_app(), MemoryFiles({BUNDLE: b"__d(function(){});"}))
    assert result.packages == ()
    assert "no npm package names visible" in result.notes[0]


def test_detect_from_native_code_without_bundle() -> None:
    files = MemoryFiles({})
    analyzer = ReactNativeAnalyzer()
    assert not analyzer.detect(_app(("com.example",)), files)
    app = _app(("com.facebook.react.bridge",))
    assert analyzer.detect(app, files)
    result = analyzer.analyze(app, files)
    assert dict(result.details) == {"bundle": "not found"}
    assert "downloaded at run time" in result.notes[0]
