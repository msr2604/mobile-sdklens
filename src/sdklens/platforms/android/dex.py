"""A small, guarded reader for Android DEX files: which Java/Kotlin packages the code defines.

It reads only the header, the type list (class descriptors such as `Lcom/example/Foo;`), the
strings those types name, and the class definitions (to tell classes the app defines from
classes it only uses). Method bodies are never read.

Every offset comes from the file itself, so every offset is bounds-checked and every count is
capped; anything wrong raises DexError, never another exception.
Format reference: https://source.android.com/docs/core/runtime/dex-format
"""

from __future__ import annotations

import functools
import struct
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

MAGIC = b"dex\n"
# 035 to 039 are the classic layout; 040 and 041 keep the same header fields. 041 adds a
# container: several DEX files back to back in one file, each with its own header.
VERSIONS = frozenset({b"035", b"036", b"037", b"038", b"039", b"040", b"041"})
CONTAINER_VERSION = b"041"
HEADER_SIZE = 0x70
HEADER_SIZE_V41 = 0x78
ENDIAN_CONSTANT = 0x12345678

MAX_TYPES = 1 << 16  # type indexes are 16-bit in DEX instructions
MAX_DESCRIPTOR = 4096  # bytes; real descriptors are well under 300
MAX_CONTAINER_ENTRIES = 256
# Characters of all distinct package names in one file. Type names may share bytes (one long
# string can be read as a thousand different names), so the names can add up to far more than
# the file holds. A real DEX stays well under 1 MiB: tens of thousands of types share a few
# thousand short package names.
MAX_PACKAGE_CHARS = 4 << 20

_ID_ITEM = 4
_CLASS_DEF = 32


class DexError(ValueError):
    """The bytes are not a DEX file this reader understands (bad magic, version, offsets...)."""


_MALFORMED = (struct.error, IndexError, ValueError, OverflowError, UnicodeError, TypeError)


def _guarded[F: Callable[..., Any]](fn: F) -> F:
    """Turns whatever crafted bytes make the reader trip over into DexError."""

    @functools.wraps(fn)
    def inner(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except DexError:
            raise
        except _MALFORMED as e:
            raise DexError(f"malformed DEX ({type(e).__name__}: {e})") from e

    return inner  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class DexSummary:
    """What one DEX file (or one DEX container) defines and uses."""

    version: str  # "035" ... "041"
    strings: int
    types: int
    methods: int
    classes: int  # classes defined
    # dotted package name -> number of classes it defines ("" is the unnamed package)
    packages: dict[str, int]
    # packages whose classes the code uses but does not define (the platform, mostly)
    referenced_packages: frozenset[str]
    # of the class names asked for (`wanted`), those this code defines
    found: frozenset[str] = frozenset()


def _u32(data: bytes, at: int) -> int:
    value: int = struct.unpack_from("<I", data, at)[0]
    return value


def _section(data: bytes, start: int, base: int, count: int, item: int, what: str) -> int:
    """The absolute offset of a table of `count` items, after checking it fits in the data."""
    offset = _u32(data, start)
    if count == 0:
        return 0
    at = base + offset
    if offset == 0 or at + count * item > len(data):
        raise DexError(f"{what} table ({count} items at {offset}) runs past the end of the file")
    return at


def _uleb128_skip(data: bytes, at: int) -> int:
    """The offset after a ULEB128 value (at most 5 bytes)."""
    for i in range(5):
        if not data[at + i] & 0x80:
            return at + i + 1
    raise DexError(f"bad ULEB128 at {at}")


def _package(descriptor: bytes) -> str | None:
    """`Lcom/example/Foo;` -> `com.example`; `LFoo;` -> ``; arrays and primitives -> None."""
    if len(descriptor) < 3 or descriptor[:1] != b"L" or descriptor[-1:] != b";":
        return None
    slash = descriptor.rfind(b"/")
    if slash < 0:
        return ""
    # DEX strings are Modified UTF-8; real package names are ASCII, so plain UTF-8 decoding
    # (with replacement for anything odd) is enough here.
    return descriptor[1:slash].decode("utf-8", errors="replace").replace("/", ".")


@_guarded
def read_dex(data: bytes, wanted: frozenset[str] = frozenset()) -> DexSummary:
    """Reads a DEX file, or every DEX in a version 041 container, and sums them up. `wanted`
    are full class names (com.example.Foo) to look for among the defined classes; the names of
    all other classes are dropped, only their packages are kept."""
    if len(data) < HEADER_SIZE:
        raise DexError(f"too short for a DEX header ({len(data)} bytes)")
    total = _Totals({b"L" + n.replace(".", "/").encode() + b";": n for n in wanted})
    pos = 0
    for _ in range(MAX_CONTAINER_ENTRIES):
        size, version = _read_one(data, pos, total)
        total.version = total.version or version.decode()
        if version != CONTAINER_VERSION:
            break
        pos += size
        if pos + HEADER_SIZE > len(data):
            break
    else:
        raise DexError(f"more than {MAX_CONTAINER_ENTRIES} DEX files in one container")
    return DexSummary(
        version=total.version,
        strings=total.strings,
        types=total.types,
        methods=total.methods,
        classes=sum(total.defined.values()),
        packages=dict(total.defined),
        referenced_packages=frozenset(total.referenced - set(total.defined)),
        found=frozenset(total.found),
    )


class _Totals:
    def __init__(self, wanted: dict[bytes, str]) -> None:
        self.wanted = wanted  # type descriptor -> class name
        self.found: set[str] = set()
        self.version = ""
        self.strings = 0
        self.types = 0
        self.methods = 0
        self.defined: Counter[str] = Counter()
        self.referenced: set[str] = set()  # every package named, defined or only used
        self.package_chars = 0  # of the names in `referenced`


def _read_one(data: bytes, pos: int, total: _Totals) -> tuple[int, bytes]:
    """Reads the DEX whose header starts at `pos`; returns its size and version."""
    if data[pos : pos + 4] != MAGIC or data[pos + 7] != 0:
        raise DexError("not a DEX file (bad magic)")
    version = data[pos + 4 : pos + 7]
    if version not in VERSIONS:
        raise DexError(f"unsupported DEX version {version!r}")
    file_size = _u32(data, pos + 32)
    header_size = _u32(data, pos + 36)
    minimum = HEADER_SIZE_V41 if version == CONTAINER_VERSION else HEADER_SIZE
    if header_size < minimum or header_size > file_size:
        raise DexError(f"bad header size {header_size}")
    if pos + file_size > len(data):
        raise DexError(f"header says {file_size} bytes, but only {len(data) - pos} are there")
    if _u32(data, pos + 40) != ENDIAN_CONSTANT:
        raise DexError("unsupported byte order")

    strings = _u32(data, pos + 56)
    types = _u32(data, pos + 64)
    methods = _u32(data, pos + 88)
    class_defs = _u32(data, pos + 96)
    if types > MAX_TYPES:
        raise DexError(f"{types} types, more than the format allows")
    if class_defs > types:
        raise DexError(f"{class_defs} class definitions but only {types} types")
    string_ids = _section(data, pos + 60, pos, strings, _ID_ITEM, "string_ids")
    type_ids = _section(data, pos + 68, pos, types, _ID_ITEM, "type_ids")
    defs = _section(data, pos + 100, pos, class_defs, _CLASS_DEF, "class_defs")

    # The package of every class type (None for arrays and primitives). Many types share a
    # package, so each distinct package string is decoded once.
    seen: dict[bytes, str | None] = {}
    type_package: list[str | None] = []
    wanted_types: dict[int, str] = {}  # type index -> the wanted class it names
    for type_idx, descriptor_idx in enumerate(
        struct.unpack_from(f"<{types}I", data, type_ids) if types else ()
    ):
        if descriptor_idx >= strings:
            raise DexError(f"type names string {descriptor_idx}, but there are {strings}")
        start = pos + _u32(data, string_ids + descriptor_idx * _ID_ITEM)
        start = _uleb128_skip(data, start)
        end = data.find(b"\0", start, start + MAX_DESCRIPTOR)
        if end < 0:
            raise DexError(f"type name at {start} is unterminated or too long")
        raw = data[start:end]
        if raw[:1] != b"L":
            type_package.append(None)  # arrays and primitives have no package
            continue
        if raw in total.wanted:
            wanted_types[type_idx] = total.wanted[raw]
        slash = raw.rfind(b"/")
        key = raw[:slash] if slash > 0 else raw  # b"Lcom/example" for b"Lcom/example/Foo;"
        if key not in seen:
            name = seen[key] = _package(raw)
            if name is not None and name not in total.referenced:
                total.referenced.add(name)
                total.package_chars += len(name)
                if total.package_chars > MAX_PACKAGE_CHARS:
                    raise DexError(
                        f"package names add up to more than {MAX_PACKAGE_CHARS >> 20} MiB"
                    )
        type_package.append(seen[key])

    for i in range(class_defs):
        class_idx = _u32(data, defs + i * _CLASS_DEF)
        if class_idx >= types:
            raise DexError(f"class definition {i} names type {class_idx}, but there are {types}")
        package = type_package[class_idx]
        if package is None:
            raise DexError(f"class definition {i} is not a class type")
        total.defined[package] += 1
        if class_idx in wanted_types:
            total.found.add(wanted_types[class_idx])

    total.strings += strings
    total.types += types
    total.methods += methods
    return file_size, version
