from __future__ import annotations

import struct

import pytest

from ios_helpers import (
    CPU_ARM,
    CPU_ARM64,
    CPU_X86_64,
    PLATFORM_IOS_SIMULATOR,
    fat,
    macho,
)
from sdklens.platforms.ios import macho as m
from sdklens.platforms.ios.macho import ByteSource, Dylib, MachOError, read_macho


def src(data: bytes) -> ByteSource:
    return ByteSource(len(data), lambda offset, size: data[offset : offset + size])


SAMPLE = macho(
    classnames=["GADBannerView", "_TtC5MyKit4View"],
    dylibs=["@rpath/FBSDKCoreKit.framework/FBSDKCoreKit", "/usr/lib/libz.1.dylib"],
    weak=["/System/Library/Frameworks/DeclaredAgeRange.framework/DeclaredAgeRange"],
    imports=["_objc_msgSend"],
    entitlements={"com.apple.developer.declared-age-range": True},
)


def test_thin_arm64_load_commands() -> None:
    binary = read_macho(src(SAMPLE))
    (sl,) = binary.slices
    assert (sl.cpu, sl.is_64, sl.platform, sl.min_os, sl.cryptid) == ("arm64", True, "ios",
                                                                      "17.0", 0)  # fmt: skip
    assert not binary.encrypted and binary.has_arm64
    assert [(d.name, d.weak, d.is_system) for d in binary.dylibs] == [
        ("FBSDKCoreKit", False, False),
        ("libz.1.dylib", False, True),
        ("DeclaredAgeRange", True, True),
    ]
    assert m.class_names(src(SAMPLE), sl) == ("GADBannerView", "_TtC5MyKit4View")


def test_entitlements_from_code_signature() -> None:
    blob = m.entitlements_blob(src(SAMPLE), read_macho(src(SAMPLE)).main)
    assert blob is not None and b"com.apple.developer.declared-age-range" in blob
    unsigned = macho(signed=False)
    assert m.entitlements_blob(src(unsigned), read_macho(src(unsigned)).main) is None
    no_ents = macho(entitlements=None)
    assert m.entitlements_blob(src(no_ents), read_macho(src(no_ents)).main) is None


def test_encrypted_slice_skips_class_names() -> None:
    data = macho(classnames=["GADBannerView"], encrypted=True, dylibs=["@rpath/X.framework/X"])
    binary = read_macho(src(data))
    assert binary.encrypted and binary.main.cryptid == 1
    assert m.class_names(src(data), binary.main) == ()
    assert [d.name for d in binary.dylibs] == ["X"]  # load commands stay readable


def test_fat_binary_prefers_arm64_and_reads_32_bit() -> None:
    thin32 = macho(classnames=["OldClass"], cpu=CPU_ARM, bits=32, dylibs=["/usr/lib/libc.dylib"])
    thin64 = macho(classnames=["NewClass"], dylibs=["/usr/lib/libobjc.A.dylib"])
    data = fat((CPU_ARM, thin32), (CPU_ARM64, thin64))
    binary = read_macho(src(data))
    assert [(s.cpu, s.is_64) for s in binary.slices] == [("armv7", False), ("arm64", True)]
    assert binary.main.cpu == "arm64"
    assert m.class_names(src(data), binary.main) == ("NewClass",)
    assert m.class_names(src(data), binary.slices[0]) == ("OldClass",)
    assert [d.name for d in binary.dylibs] == ["libc.dylib", "libobjc.A.dylib"]


def test_fat_without_arm64() -> None:
    sim = macho(cpu=CPU_X86_64, platform=PLATFORM_IOS_SIMULATOR)
    binary = read_macho(src(fat((CPU_X86_64, sim))))
    assert not binary.has_arm64
    assert binary.main.cpu == "x86_64" and binary.main.platform == "ios-simulator"


def test_dylib_names() -> None:
    assert Dylib("@rpath/A.framework/Versions/A/A", False).name == "A"
    assert Dylib("@rpath/libFoo.dylib", True).name == "libFoo.dylib"
    assert Dylib("/System/Library/Frameworks/UIKit.framework/UIKit", False).is_system


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "too short"),
        (b"\0" * 64, "not a Mach-O"),
        (struct.pack(">II", 0xCAFEBABE, 40) + b"\0" * 64, "slices"),
        (struct.pack(">II", 0xCAFEBABE, 1) + struct.pack(">iiIII", 12, 0, 9999, 10, 0), "range"),
        (struct.pack("<IiiIIII", 0xFEEDFACF, 12, 0, 2, 1, 1 << 30, 0) + b"\0" * 4, "too many"),
        (struct.pack("<IiiIIIII", 0xFEEDFACF, 12, 0, 2, 1, 64, 0, 0) + b"\0" * 64, "size"),
    ],
)
def test_malformed_binaries_raise_macho_error(data: bytes, message: str) -> None:
    with pytest.raises(MachOError, match=message):
        read_macho(src(data))


def test_every_truncation_fails_cleanly() -> None:
    """Cutting a valid binary anywhere gives MachOError or a smaller valid read, nothing else."""
    for size in range(0, len(SAMPLE), 7):
        cut = SAMPLE[:size]
        try:
            binary = read_macho(src(cut))
            m.class_names(src(cut), binary.main)
            m.entitlements_blob(src(cut), binary.main)
        except MachOError:
            pass


def test_byte_flips_fail_cleanly() -> None:
    for i in range(0, 400, 3):
        flipped = bytearray(SAMPLE)
        flipped[i] ^= 0xFF
        data = bytes(flipped)
        try:
            binary = read_macho(src(data))
            m.class_names(src(data), binary.main)
            m.entitlements_blob(src(data), binary.main)
        except MachOError:
            pass


def test_short_reads_are_errors() -> None:
    lying = ByteSource(len(SAMPLE) + 100, lambda o, s: SAMPLE[o : o + s])
    binary = read_macho(lying)
    assert binary.slices
    with pytest.raises(MachOError, match="outside the file"):
        lying.read(len(SAMPLE) + 50, 100)
    with pytest.raises(MachOError, match="ended early"):
        lying.read(len(SAMPLE) - 10, 50)


def test_class_name_section_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(m, "MAX_CLASSNAME_SECTION", 4)
    with pytest.raises(MachOError, match="larger than"):
        m.class_names(src(SAMPLE), read_macho(src(SAMPLE)).main)


def test_class_names_skip_junk() -> None:
    data = macho(classnames=["Good", "bad name", "\x01ctl", "Also_Good"])
    assert m.class_names(src(data), read_macho(src(data)).main) == ("Good", "Also_Good")
