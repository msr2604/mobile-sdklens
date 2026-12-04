"""A small, guarded Mach-O reader for what readytoship does not read: load commands (linked
libraries, encryption info, build version, code signature) and the Objective-C class-name
section.

The reader never loads a whole binary. It asks a `ByteSource` for the few ranges it needs: the
headers and load commands of each slice, then one section or one signature blob, each with a
size cap. Every read is bounds-checked against the slice and the file. Anything malformed is a
`MachOError`, the only error this module raises.

Universal (fat) binaries are read slice by slice. 64-bit slices are the main target (every
App Store build since 2015 has an arm64 slice); 32-bit slices are read the same way.

It never decrypts anything: an encrypted slice is reported as encrypted, and the caller skips
the sections that would be ciphertext.
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from dataclasses import dataclass

MH_MAGIC = 0xFEEDFACE
MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE
FAT_MAGIC_64 = 0xCAFEBABF

CPU_ARM = 12
CPU_ARM64 = 0x0100000C
CPU_X86 = 7
CPU_X86_64 = 0x01000007
CPU_ARM64_32 = 0x0200000C
CPU_SUBTYPE_ARM64E = 2
_CPU_NAMES = {CPU_ARM: "armv7", CPU_ARM64: "arm64", CPU_X86: "i386", CPU_X86_64: "x86_64",
              CPU_ARM64_32: "arm64_32"}  # fmt: skip

LC_SEGMENT = 0x1
LC_SEGMENT_64 = 0x19
LC_LOAD_DYLIB = 0xC
LC_LOAD_WEAK_DYLIB = 0x80000018
LC_REEXPORT_DYLIB = 0x8000001F
LC_LAZY_LOAD_DYLIB = 0x20
LC_LOAD_UPWARD_DYLIB = 0x80000023
LC_CODE_SIGNATURE = 0x1D
LC_ENCRYPTION_INFO = 0x21
LC_ENCRYPTION_INFO_64 = 0x2C
LC_BUILD_VERSION = 0x32
_DYLIB_CMDS = {LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB, LC_REEXPORT_DYLIB, LC_LAZY_LOAD_DYLIB,
               LC_LOAD_UPWARD_DYLIB}  # fmt: skip

# LC_BUILD_VERSION platforms (mach-o/loader.h)
PLATFORMS = {1: "macos", 2: "ios", 3: "tvos", 4: "watchos", 5: "bridgeos", 6: "maccatalyst",
             7: "ios-simulator", 8: "tvos-simulator", 9: "watchos-simulator", 11: "visionos",
             12: "visionos-simulator"}  # fmt: skip

# Code signature blobs (big-endian; xnu cs_blobs.h)
CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0
CSMAGIC_EMBEDDED_ENTITLEMENTS = 0xFADE7171

MAX_SLICES = 16
MAX_COMMANDS = 10_000
MAX_COMMANDS_SIZE = 4 << 20  # load commands of real binaries are tens of KiB
MAX_SECTIONS = 10_000
MAX_NAME = 1024  # longest library path or class name kept
MAX_CLASSNAME_SECTION = 32 << 20  # largest __objc_classname section read
MAX_CLASS_NAMES = 500_000
MAX_SIGNATURE_BLOBS = 64
MAX_ENTITLEMENTS = 1 << 20


class MachOError(ValueError):
    """The bytes are not a Mach-O binary this reader understands, or not a whole one."""


# A function that returns `size` bytes at `offset` of the file, or fewer at its end.
ReadAt = Callable[[int, int], bytes]


@dataclass(frozen=True, slots=True)
class ByteSource:
    """Random access to one file: its size and a way to read a range of it."""

    size: int
    read_at: ReadAt

    def read(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0 or offset + size > self.size:
            raise MachOError(f"range {offset}+{size} is outside the file ({self.size} bytes)")
        data = self.read_at(offset, size)
        if len(data) != size:
            raise MachOError("file ended early")
        return data


@dataclass(frozen=True, slots=True)
class Dylib:
    """A library the binary links: LC_LOAD_DYLIB and its weak, lazy and re-export forms."""

    path: str  # install name, for example @rpath/FBSDKCoreKit.framework/FBSDKCoreKit
    weak: bool

    @property
    def name(self) -> str:
        """FBSDKCoreKit for .../FBSDKCoreKit.framework/FBSDKCoreKit, libz.1.dylib for
        /usr/lib/libz.1.dylib."""
        parts = [p for p in self.path.split("/") if p]
        for part in reversed(parts[:-1]):
            if part.endswith(".framework"):
                return part.removesuffix(".framework")
        return parts[-1] if parts else self.path

    @property
    def is_system(self) -> bool:
        return self.path.startswith(("/System/", "/usr/lib/"))


@dataclass(frozen=True, slots=True)
class Section:
    offset: int  # from the start of the slice
    size: int


@dataclass(frozen=True, slots=True)
class Slice:
    """One architecture of a binary, with what its load commands say."""

    offset: int  # where the slice starts in the file
    size: int
    cpu: str  # arm64, arm64e, x86_64, armv7, ... or cpu-<number>
    is_64: bool
    dylibs: tuple[Dylib, ...]
    cryptid: int | None  # None when the slice has no encryption info command
    platform: str | None  # from LC_BUILD_VERSION
    min_os: str | None
    classnames: Section | None  # __TEXT,__objc_classname
    signature: Section | None  # LC_CODE_SIGNATURE
    # Whether the slice has a class list (__objc_classlist): it defines Objective-C or Swift
    # classes, so their names should be in the class-name section.
    has_classes: bool = False

    @property
    def encrypted(self) -> bool:
        return self.cryptid not in (None, 0)


@dataclass(frozen=True, slots=True)
class MachO:
    slices: tuple[Slice, ...]

    @property
    def main(self) -> Slice:
        """The slice to read code from: 64-bit arm64 first, then any 64-bit, then the first."""
        for want in (lambda s: s.cpu in ("arm64", "arm64e"), lambda s: s.is_64):
            for s in self.slices:
                if want(s):
                    return s
        return self.slices[0]

    @property
    def has_arm64(self) -> bool:
        return any(s.cpu in ("arm64", "arm64e") for s in self.slices)

    @property
    def encrypted(self) -> bool:
        return any(s.encrypted for s in self.slices)

    @property
    def dylibs(self) -> tuple[Dylib, ...]:
        """Linked libraries of every slice, each once, in load order."""
        return tuple(dict.fromkeys(d for s in self.slices for d in s.dylibs))


def _guarded[T](fn: Callable[..., T]) -> Callable[..., T]:
    def inner(*args: object) -> T:
        try:
            return fn(*args)
        except MachOError:
            raise
        except (struct.error, IndexError, ValueError, OverflowError, UnicodeError) as e:
            raise MachOError(f"malformed binary ({type(e).__name__}: {e})") from e

    inner.__name__ = fn.__name__
    inner.__doc__ = fn.__doc__
    return inner


@_guarded
def read_macho(src: ByteSource) -> MachO:
    """The slices of a thin or fat binary, with their load commands."""
    head = src.read(0, min(src.size, 8))
    if len(head) < 8:
        raise MachOError("too short")
    magic_be = struct.unpack_from(">I", head)[0]
    if magic_be not in (FAT_MAGIC, FAT_MAGIC_64):
        return MachO((_slice(src, 0, src.size),))
    count = struct.unpack_from(">I", head, 4)[0]
    if not 1 <= count <= MAX_SLICES:
        raise MachOError(f"{count} slices in a fat binary")
    is_64 = magic_be == FAT_MAGIC_64
    entry, layout = (32, ">iiQQI") if is_64 else (20, ">iiIII")
    table = src.read(8, entry * count)
    slices: list[Slice] = []
    seen: set[int] = set()
    for i in range(count):
        _cpu, _sub, offset, size, _align = struct.unpack_from(layout, table, i * entry)
        if offset + size > src.size or offset < 8 + entry * count:
            raise MachOError("slice out of range")
        if offset in seen:  # a crafted header can point every slice at the same bytes
            continue
        seen.add(offset)
        slices.append(_slice(src, offset, size))
    return MachO(tuple(slices))


def _cpu_name(cpu: int, subtype: int) -> str:
    if cpu == CPU_ARM64 and (subtype & 0xFF) == CPU_SUBTYPE_ARM64E:
        return "arm64e"
    return _CPU_NAMES.get(cpu, f"cpu-{cpu & 0xFFFFFFFF:#x}")


def _version(packed: int) -> str:
    """xxxx.yy.zz nibbles -> "17.0" or "17.4.1"."""
    major, minor, patch = packed >> 16, (packed >> 8) & 0xFF, packed & 0xFF
    return f"{major}.{minor}" + (f".{patch}" if patch else "")


def _cstr(data: bytes, start: int, end: int) -> str:
    stop = data.find(b"\0", start, min(end, start + MAX_NAME))
    if stop < 0:
        stop = min(end, start + MAX_NAME)
    return data[start:stop].decode("utf-8", "replace")


def _slice(src: ByteSource, base: int, size: int) -> Slice:
    if size < 28:
        raise MachOError("too short")
    head = src.read(base, min(32, size))
    magic = struct.unpack_from("<I", head)[0]
    if magic == MH_MAGIC_64:
        is_64, header_size = True, 32
    elif magic == MH_MAGIC:
        is_64, header_size = False, 28
    else:
        raise MachOError("not a Mach-O file")
    cpu, subtype, _type, ncmds, sizeofcmds = struct.unpack_from("<iiIII", head, 4)
    if ncmds > MAX_COMMANDS or sizeofcmds > MAX_COMMANDS_SIZE:
        raise MachOError("too many load commands")
    if header_size + sizeofcmds > size:
        raise MachOError("load commands out of range")
    cmds = src.read(base + header_size, sizeofcmds)

    dylibs: list[Dylib] = []
    cryptid: int | None = None
    platform: str | None = None
    min_os: str | None = None
    classnames: Section | None = None
    signature: Section | None = None
    has_classes = False
    sections = 0
    at = 0
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", cmds, at)
        if cmdsize < 8 or at + cmdsize > len(cmds):
            raise MachOError("bad load command size")
        body = cmds[at : at + cmdsize]
        if cmd in _DYLIB_CMDS:
            (name_off,) = struct.unpack_from("<I", body, 8)
            if not 24 <= name_off < cmdsize:
                raise MachOError("bad library name offset")
            weak = cmd == LC_LOAD_WEAK_DYLIB
            dylibs.append(Dylib(_cstr(body, name_off, cmdsize), weak))
        elif cmd in (LC_ENCRYPTION_INFO, LC_ENCRYPTION_INFO_64):
            cryptoff, cryptsize, cid = struct.unpack_from("<III", body, 8)
            if cid and cryptoff + cryptsize > size:
                raise MachOError("encrypted range out of range")
            cryptid = cid if cryptid is None else max(cryptid, cid)
        elif cmd == LC_BUILD_VERSION:
            plat, minos, _sdk = struct.unpack_from("<III", body, 8)
            platform = PLATFORMS.get(plat, f"platform-{plat}")
            min_os = _version(minos)
        elif cmd == LC_CODE_SIGNATURE:
            dataoff, datasize = struct.unpack_from("<II", body, 8)
            if dataoff + datasize <= size:
                signature = Section(dataoff, datasize)
        elif cmd in (LC_SEGMENT, LC_SEGMENT_64):
            found, n, classlist = _classname_section(body, cmd == LC_SEGMENT_64, size)
            sections += n
            if sections > MAX_SECTIONS:
                raise MachOError("too many sections")
            classnames = classnames or found
            has_classes = has_classes or classlist
        at += cmdsize
    return Slice(
        offset=base,
        size=size,
        cpu=_cpu_name(cpu, subtype),
        is_64=is_64,
        dylibs=tuple(dylibs),
        cryptid=cryptid,
        platform=platform,
        min_os=min_os,
        classnames=classnames,
        signature=signature,
        has_classes=has_classes,
    )


def _classname_section(
    body: bytes, is_64: bool, slice_size: int
) -> tuple[Section | None, int, bool]:
    """(the __objc_classname section if this segment holds it, the segment's section count,
    whether the segment holds a class list that is not empty)."""
    if is_64:
        nsects = struct.unpack_from("<I", body, 64)[0]
        first, sect_size, layout = 72, 80, "<16s16sQQI"
    else:
        nsects = struct.unpack_from("<I", body, 48)[0]
        first, sect_size, layout = 56, 68, "<16s16sIII"
    if first + nsects * sect_size > len(body):
        raise MachOError("sections out of range")
    found = None
    classlist = False
    for i in range(nsects):
        sectname, segname, _addr, size, offset = struct.unpack_from(
            layout, body, first + i * sect_size
        )
        if sectname.rstrip(b"\0") == b"__objc_classlist" and size:
            classlist = True
        is_classnames = (sectname.rstrip(b"\0"), segname.rstrip(b"\0")) == (
            b"__objc_classname",
            b"__TEXT",
        )
        if is_classnames and offset and size and offset + size <= slice_size:
            found = Section(offset, size)
    return found, nsects, classlist


@_guarded
def class_names(src: ByteSource, sl: Slice) -> tuple[str, ...]:
    """The names in a slice's __objc_classname section: the Objective-C classes, categories
    and protocols the binary defines (Swift classes appear mangled, as _TtC...). Empty for an
    encrypted slice: that section is ciphertext."""
    section = sl.classnames
    if section is None or sl.encrypted:
        return ()
    if section.size > MAX_CLASSNAME_SECTION:
        raise MachOError(f"class-name section larger than {MAX_CLASSNAME_SECTION >> 20} MiB")
    data = src.read(sl.offset + section.offset, section.size)
    names: dict[str, None] = {}
    for raw in data.split(b"\0"):
        if not raw or len(raw) > MAX_NAME or not all(0x20 < b < 0x7F for b in raw):
            continue
        names[raw.decode("ascii")] = None
        if len(names) >= MAX_CLASS_NAMES:
            break
    return tuple(names)


@_guarded
def entitlements_blob(src: ByteSource, sl: Slice) -> bytes | None:
    """The entitlements property list (XML bytes) embedded in the slice's code signature, or
    None when the binary is unsigned or the signature has none. The signature sits in
    __LINKEDIT, which App Store encryption leaves readable."""
    sig = sl.signature
    if sig is None or sig.size < 12:
        return None
    start = sl.offset + sig.offset
    head = src.read(start, 12)
    magic, _length, count = struct.unpack(">III", head)
    if magic != CSMAGIC_EMBEDDED_SIGNATURE:
        return None
    if count > MAX_SIGNATURE_BLOBS or 12 + 8 * count > sig.size:
        raise MachOError("bad code signature index")
    index = src.read(start + 12, 8 * count)
    for i in range(count):
        _type, offset = struct.unpack_from(">II", index, 8 * i)
        if offset + 8 > sig.size:
            raise MachOError("code signature blob out of range")
        blob_magic, blob_len = struct.unpack(">II", src.read(start + offset, 8))
        if blob_magic != CSMAGIC_EMBEDDED_ENTITLEMENTS:
            continue
        if blob_len < 8 or offset + blob_len > sig.size:
            raise MachOError("entitlements blob out of range")
        if blob_len - 8 > MAX_ENTITLEMENTS:
            raise MachOError(f"entitlements larger than {MAX_ENTITLEMENTS >> 10} KiB")
        return src.read(start + offset + 8, blob_len - 8)
    return None
