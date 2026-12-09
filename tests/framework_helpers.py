"""Tiny synthetic framework files for tests: a Hermes bytecode file builder, a fake Dart
snapshot, and an in-memory AppFiles."""

from __future__ import annotations

import io
import struct
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from typing import IO

HERMES_MAGIC = 0x1F1903C103BC1FC6


def hermes(
    strings: list[str],
    version: int = 96,
    functions: int = 2,
    string_kinds: int = 1,
    identifiers: int = 3,
    file_length: int | None = None,
) -> bytes:
    """A Hermes bytecode file with the header and string table layout of BytecodeFileFormat.h
    (versions 59 to 100): a 128-byte header, function headers (16 bytes each up to version 96,
    12 from version 97), string kinds and
    identifier hashes (4 bytes each), the small string table, the overflow table, the storage.
    Strings with a non-Latin-1 character are stored as UTF-16; strings of 255 or more units go
    through the overflow table. A few code bytes follow, as in a real file."""
    storage = b""
    small: list[int] = []
    overflow: list[tuple[int, int]] = []
    for s in strings:
        utf16 = any(ord(c) > 0xFF for c in s)
        raw = s.encode("utf-16-le") if utf16 else s.encode("latin-1")
        length = len(s) if not utf16 else len(raw) // 2
        offset = len(storage)
        storage += raw
        if length >= 255 or offset >= 1 << 23:
            small.append(int(utf16) | (len(overflow) << 1) | (255 << 24))
            overflow.append((offset, length))
        else:
            small.append(int(utf16) | (offset << 1) | (length << 24))
    func_size = 12 if version >= 97 else 16
    body = b"\0" * (func_size * functions) + b"\0" * (4 * string_kinds) + b"\0" * (4 * identifiers)
    body += b"".join(struct.pack("<I", e) for e in small)
    body += b"".join(struct.pack("<II", o, n) for o, n in overflow)
    body += storage
    body += b"\0" * (-len(body) % 4) + b"\x5a" * 32  # padding, then "code"
    total = 128 + len(body)
    header = struct.pack("<QI", HERMES_MAGIC, version) + b"\x11" * 20
    header += struct.pack(
        "<8I",
        total if file_length is None else file_length,
        0,
        functions,
        string_kinds,
        identifiers,
        len(strings),
        len(overflow),
        len(storage),
    )
    header += b"\0" * (128 - len(header))
    return header + body


class MemoryFiles:
    """sdklens.core.AppFiles over a dict of path -> bytes."""

    def __init__(self, files: dict[str, bytes], prefix: str = "") -> None:
        self.files = files
        self.prefix = prefix

    @property
    def names(self) -> Collection[str]:
        return self.files.keys()

    def size(self, name: str) -> int:
        return len(self.files[name])

    def read(self, name: str, limit: int) -> bytes | None:
        data = self.files[name]
        return None if len(data) > limit else data

    @contextmanager
    def open(self, name: str) -> Iterator[IO[bytes]]:
        yield io.BytesIO(self.files[name])

    def location(self, name: str) -> str:
        return self.prefix + name


def snapshot(*uris: str, filler: int = 1000) -> bytes:
    """A fake Dart AOT snapshot (libapp.so or App): an ELF-like header, then the URIs among
    other bytes, as Dart one-byte strings sit in the read-only data."""
    out = b"\x7fELF" + b"\0" * 60
    for uri in uris:
        out += b"\x00\x13" + uri.encode("ascii") + b"\x00" + b"\xab" * filler
    return out
