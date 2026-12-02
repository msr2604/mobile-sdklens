"""The files of one .app, from a folder or from inside an .ipa, for the reads readytoship does
not make: a framework's own Info.plist, and ranges of a Mach-O binary.

Nothing is extracted to disk. Small files are read whole, with a size cap; binaries are read
range by range through a seekable stream, so memory stays small however large the binary is.
"""

from __future__ import annotations

import zipfile
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from sdklens.core import inflates_too_much
from sdklens.platforms.ios.macho import ByteSource, MachOError

ZIP_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError)


def _byte_source(f: IO[bytes], size: int) -> ByteSource:
    def read_at(offset: int, n: int) -> bytes:
        try:
            f.seek(offset)
            return f.read(n)
        except ZIP_ERRORS as e:
            raise MachOError(f"cannot read the file ({type(e).__name__}: {e})") from e

    return ByteSource(size, read_at)


class FolderFiles:
    def __init__(self, root: Path) -> None:
        self.root = root
        resolved = root.resolve()
        names = set()
        for p in root.rglob("*"):
            # A symbolic link is followed only when its target is inside the .app too.
            if p.is_file() and p.resolve().is_relative_to(resolved):
                names.add(p.relative_to(root).as_posix())
        self.names = frozenset(names)

    def _path(self, name: str) -> Path:
        if name not in self.names:
            raise FileNotFoundError(name)
        return self.root / name

    def size(self, name: str) -> int:
        return self._path(name).stat().st_size

    def read(self, name: str, limit: int) -> bytes | None:
        with self._path(name).open("rb") as f:
            data = f.read(limit + 1)
        return None if len(data) > limit else data

    @contextmanager
    def source(self, name: str) -> Iterator[ByteSource]:
        path = self._path(name)
        with path.open("rb") as f:
            yield _byte_source(f, path.stat().st_size)

    @contextmanager
    def open(self, name: str) -> Iterator[IO[bytes]]:
        with self._path(name).open("rb") as f:
            yield f

    def location(self, name: str) -> str:
        return name


class ZipFiles:
    def __init__(self, zf: zipfile.ZipFile) -> None:
        self.zf = zf
        listing = [i for i in zf.infolist() if not i.is_dir() and not inflates_too_much(i)]
        roots = {
            "/".join(i.filename.split("/")[:2]) + "/"
            for i in listing
            if i.filename.startswith("Payload/") and i.filename.split("/")[1].endswith(".app")
        }
        if not roots:  # some build scripts zip the .app without the Payload folder
            roots = {
                i.filename.split("/")[0] + "/"
                for i in listing
                if i.filename.split("/")[0].endswith(".app")
            }
        self.root = sorted(roots)[0] if len(roots) == 1 else ""
        self.infos = {
            i.filename[len(self.root) :]: i
            for i in listing
            if self.root and i.filename.startswith(self.root)
        }
        self.names = frozenset(self.infos)

    def size(self, name: str) -> int:
        return self.infos[name].file_size

    def read(self, name: str, limit: int) -> bytes | None:
        info = self.infos[name]
        if info.file_size > limit:
            return None
        with self.zf.open(info) as f:
            data = f.read(limit + 1)
        return None if len(data) > limit else data

    @contextmanager
    def source(self, name: str) -> Iterator[ByteSource]:
        info = self.infos[name]
        with self.zf.open(info) as f:
            yield _byte_source(f, info.file_size)

    @contextmanager
    def open(self, name: str) -> Iterator[IO[bytes]]:
        with self.zf.open(self.infos[name]) as f:
            yield f

    def location(self, name: str) -> str:
        return name


AppFiles = FolderFiles | ZipFiles


@contextmanager
def open_app(path: Path) -> Iterator[AppFiles]:
    """The files of the .app at `path` (a .app folder or an .ipa). readytoship has already
    checked that the input holds exactly one app."""
    if path.is_dir():
        yield FolderFiles(path)
        return
    with zipfile.ZipFile(path) as zf:
        yield ZipFiles(zf)
