"""A guarded reader for the string table of a Hermes bytecode file (a React Native bundle
compiled by Hermes). Nothing is decompiled: only the strings are read.

The layout is from Hermes' include/hermes/BCGen/HBC/BytecodeFileFormat.h, checked at the
releases and commits that set each bytecode version below (v0.1.0 to v0.13.0, and the
history of BytecodeVersion.h on the main branch):

- The file header is 128 bytes in every one of those versions: magic (u64, little-endian
  0x1F1903C103BC1FC6), version (u32), a 20-byte SHA-1, then u32 fields that start with
  fileLength, globalCodeIndex, functionCount, stringKindCount, identifierCount, stringCount,
  overflowStringCount and stringStorageSize (always at offsets 32 to 60). Later fields and the
  padding differ between versions; this reader does not need them.
- After the header, in order, each aligned to 4 bytes: function headers (`SmallFuncHeader`:
  16 bytes up to version 96; 12 bytes, three 32-bit words, from version 97), string kinds (4 bytes
  each), identifier hashes or translations (4 bytes each), the small string table (4 bytes
  each: isUTF16 in bit 0, offset in bits 1-23, length in bits 24-31), the overflow string
  table (8 bytes each: offset, length; used when a small entry's length is 255), then the
  string storage.
- A UTF-16 string's length counts 16-bit units; other strings are one byte per character.
- Table entries may share storage: Hermes packs a string inside a longer one. So the strings
  can add up to more bytes than the storage holds, and a crafted file can point every entry
  at the whole storage. The reader therefore also caps the bytes of all strings together.

Versions 97 to 100 were checked against the commits that set them (16b5ada827, c00cc57595,
42235b8d91 and defe64b07e on facebook/hermes): the function header is 12 bytes, version 99
added a header field after stringStorageSize and took 4 bytes of padding, so the header is
still 128 bytes with the same fields at offsets 32 to 60, and the sections keep their order.
Any version not listed here is refused as unsupported rather than read with a guessed layout.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import IO

MAGIC = 0x1F1903C103BC1FC6
HEADER_SIZE = 128
SUPPORTED_VERSIONS = frozenset(
    {59, 62, 71, 74, 76, 83, 84, 85, 86, 87, 88, 89, 90, 96, 97, 98, 99, 100}
)
SMALL_FUNCTION_HEADER_FROM = 97  # function headers are 12 bytes from this version, 16 before
MAX_STRING_TABLE = 64 << 20  # bytes from the start of the file to the end of string storage
MAX_STRINGS = 4_000_000
MAX_DECODED = 64 << 20  # bytes of all strings together; no real bundle comes near this

_COUNTS = struct.Struct("<8I")  # fileLength ... stringStorageSize, at offset 32
_OVERFLOW_LENGTH = 255


class HermesError(ValueError):
    """The file is not a Hermes bytecode file sdklens can read; the message says why."""


class UnsupportedHermesVersion(HermesError):
    def __init__(self, version: int) -> None:
        super().__init__(f"unsupported Hermes bytecode version {version}")
        self.version = version


def is_hermes(head: bytes) -> bool:
    return len(head) >= 8 and int.from_bytes(head[:8], "little") == MAGIC


@dataclass(frozen=True, slots=True)
class HermesStrings:
    version: int
    strings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Layout:
    string_count: int
    small: int  # offset of the small string table
    overflow: int
    overflow_count: int
    storage: int
    storage_size: int

    @property
    def end(self) -> int:
        return self.storage + self.storage_size


def _align(offset: int) -> int:
    return (offset + 3) & ~3


def _layout(header: bytes, file_size: int) -> _Layout:
    if len(header) < HEADER_SIZE or not is_hermes(header):
        raise HermesError("not a Hermes bytecode file")
    version = int.from_bytes(header[8:12], "little")
    if version not in SUPPORTED_VERSIONS:
        raise UnsupportedHermesVersion(version)
    (
        file_length,
        _global_code,
        functions,
        string_kinds,
        identifiers,
        strings,
        overflow_strings,
        storage_size,
    ) = _COUNTS.unpack_from(header, 32)
    if file_length != file_size:
        raise HermesError(
            f"the header gives a length of {file_length} bytes, the file has {file_size}"
        )
    if strings > MAX_STRINGS:
        raise HermesError(f"more than {MAX_STRINGS} strings")
    func_size = 12 if version >= SMALL_FUNCTION_HEADER_FROM else 16
    offset = _align(HEADER_SIZE + functions * func_size)
    offset = _align(offset + string_kinds * 4)
    small = _align(offset + identifiers * 4)
    overflow = _align(small + strings * 4)
    storage = _align(overflow + overflow_strings * 8)
    layout = _Layout(strings, small, overflow, overflow_strings, storage, storage_size)
    if layout.end > file_size:
        raise HermesError("the string table runs past the end of the file")
    return layout


def read_strings(f: IO[bytes], file_size: int, max_decoded: int = MAX_DECODED) -> HermesStrings:
    """The string table of the Hermes file `f` (positioned at its start). Reads only up to the
    end of string storage, which comes before the code. Raises HermesError, also when the
    strings together are longer than `max_decoded` bytes."""
    header = f.read(HEADER_SIZE)
    layout = _layout(header, file_size)
    if layout.end > MAX_STRING_TABLE:
        raise HermesError(f"the string table ends past {MAX_STRING_TABLE >> 20} MiB; not read")
    data = header + f.read(layout.end - HEADER_SIZE)
    if len(data) < layout.end:
        raise HermesError("the file is shorter than its string table")
    strings = _strings(data, layout, max_decoded)
    return HermesStrings(int.from_bytes(header[8:12], "little"), strings)


def _strings(data: bytes, layout: _Layout, max_decoded: int) -> tuple[str, ...]:
    storage = memoryview(data)[layout.storage : layout.end]
    out: list[str] = []
    decoded = 0  # bytes of the strings so far; checked before each string is copied
    for (entry,) in struct.iter_unpack("<I", data[layout.small : layout.overflow]):
        utf16 = entry & 1
        offset = (entry >> 1) & 0x7FFFFF
        length = entry >> 24
        if length == _OVERFLOW_LENGTH:
            if offset >= layout.overflow_count:
                raise HermesError("a string points past the overflow table")
            offset, length = struct.unpack_from("<II", data, layout.overflow + 8 * offset)
        size = length * 2 if utf16 else length
        if offset + size > layout.storage_size:
            raise HermesError("a string runs past the string storage")
        decoded += size
        if decoded > max_decoded:
            raise HermesError(
                f"the strings add up to more than {max_decoded >> 20} MiB, more than the "
                "string table can hold; not read"
            )
        raw = bytes(storage[offset : offset + size])
        out.append(raw.decode("utf-16-le", errors="replace") if utf16 else raw.decode("latin-1"))
    return tuple(out)
