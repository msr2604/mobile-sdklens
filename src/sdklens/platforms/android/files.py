"""The files of an Android app for framework analyzers (core.AppFiles): zip entries of an APK,
of a base APK and its splits, or of an App Bundle's modules, read without extracting to disk.

Paths are as inside an APK: `assets/index.android.bundle`, `lib/arm64-v8a/libapp.so`,
`classes.dex`. In an App Bundle, `<module>/assets/x`, `<module>/lib/...` and
`<module>/dex/classes.dex` become `assets/x`, `lib/...` and `classes.dex`, and
`<module>/root/x` becomes `x`; the base module wins when two modules have the same path. With
several APKs, the first file given that has a path wins, and `location` names that file.
"""

from __future__ import annotations

import zipfile
from collections.abc import Collection, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import IO

from sdklens.core import InputKind, UnreadableInputError, inflates_too_much

_MODULE_FOLDERS = ("assets/", "lib/")


def _bundle_path(name: str) -> tuple[str, str] | None:
    """(module, path as in an APK) for an App Bundle entry, or None for other entries."""
    module, sep, rest = name.partition("/")
    if not sep or not rest:
        return None
    if rest.startswith("root/"):
        return module, rest.removeprefix("root/")
    if rest.startswith("dex/"):
        return module, rest.removeprefix("dex/")
    if rest.startswith(_MODULE_FOLDERS):
        return module, rest
    return None


class ApkFiles:
    """Implements sdklens.core.AppFiles over one or more open zip archives."""

    def __init__(self, archives: Sequence[tuple[str, zipfile.ZipFile]], is_bundle: bool) -> None:
        self._entries: dict[str, tuple[zipfile.ZipFile, zipfile.ZipInfo, str]] = {}
        several = len(archives) > 1
        for file_name, zf in archives:
            # Encrypted entries and entries that inflate like a zip bomb are left out (the
            # extractor lists them as unreadable).
            infos = [
                i
                for i in zf.infolist()
                if not i.is_dir() and not i.flag_bits & 0x1 and not inflates_too_much(i)
            ]
            if is_bundle:
                # The base module first, so it wins over feature modules.
                infos.sort(key=lambda i: not i.filename.startswith("base/"))
            for info in infos:
                if is_bundle:
                    split = _bundle_path(info.filename)
                    if split is None:
                        continue
                    path = split[1]
                else:
                    path = info.filename
                where = f"{file_name}!{info.filename}" if several else info.filename
                self._entries.setdefault(path, (zf, info, where))

    @property
    def names(self) -> Collection[str]:
        return self._entries.keys()

    def size(self, name: str) -> int:
        return self._entries[name][1].file_size

    def read(self, name: str, limit: int) -> bytes | None:
        zf, info, _ = self._entries[name]
        if info.file_size > limit:
            return None
        with zf.open(info) as f:
            data = f.read(limit + 1)
        return None if len(data) > limit else data

    @contextmanager
    def open(self, name: str) -> Iterator[IO[bytes]]:
        zf, info, _ = self._entries[name]
        with zf.open(info) as f:
            yield f

    def location(self, name: str) -> str:
        return self._entries[name][2]


@contextmanager
def open_files(paths: Sequence[Path], kind: InputKind) -> Iterator[ApkFiles]:
    with ExitStack() as stack:
        archives = []
        for path in paths:
            try:
                zf = stack.enter_context(zipfile.ZipFile(path))
            except (zipfile.BadZipFile, OSError) as e:
                raise UnreadableInputError(f"cannot open {path.name}: {e}") from e
            archives.append((path.name, zf))
        yield ApkFiles(archives, kind is InputKind.AAB)
