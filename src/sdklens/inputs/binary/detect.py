"""Works out what kind of finished app the user gave, and hands it to the right extractor.

The extractors themselves are registered by the command line in a core ExtractorTable, so this
module never imports a platform module.
"""

from __future__ import annotations

import os
import stat
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from sdklens.core import (
    AppSignals,
    ExtractorTable,
    FileSource,
    FrameworkAnalyzer,
    FrameworkSignals,
    InputKind,
    UnreadableInputError,
    UnsupportedInputError,
    analyze_frameworks,
)

SUFFIXES = {
    ".apk": InputKind.APK,
    ".aab": InputKind.AAB,
    ".ipa": InputKind.IPA,
}
NOT_YET = {
    ".apks": "an .apks set (unzip it and pass the APKs inside)",
    ".xapk": "an .xapk file (unzip it and pass the APKs inside)",
}
_ZIP_MAGIC = b"PK"


def _is_zip(path: Path) -> bool:
    """True when the file starts like a zip archive. Only a regular file is opened (a named
    pipe or a device given as an app would block forever), and without blocking."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise UnsupportedInputError(f"{path.name}: not a regular file")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise UnsupportedInputError(f"{path.name}: not a regular file")
            return f.read(2) == _ZIP_MAGIC
    except OSError as e:
        raise UnreadableInputError(f"cannot read {path.name}: {e.strerror or e}") from e


def _split_apks(folder: Path) -> tuple[Path, ...]:
    """The .apk files of a folder of split APKs: regular files only, and no symbolic links
    (a link could point outside the folder, at a file the user did not mean to scan)."""
    found = []
    for path in folder.iterdir():
        if path.suffix.lower() != ".apk":
            continue
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            continue
        if stat.S_ISREG(mode):
            found.append(path)
    return tuple(sorted(found))


def _is_split_name(apk: Path, stems: set[str]) -> bool:
    """A split APK by its name: `split_*.apk`, `config.*.apk`, or `<base>.<more>.apk` where
    `<base>.apk` is in the same folder (the names app stores and download tools use)."""
    stem = apk.stem
    if stem.startswith(("split_", "config.")):
        return True
    return any(stem.startswith(other + ".") for other in stems if other != stem)


def group_apks(apks: Sequence[Path]) -> list[tuple[Path, ...]]:
    """The apps in a set of APKs from one folder: each base APK with its splits.

    One base (or none that can be told apart): one app. Several bases (a folder of different
    apps, such as a `games/` folder): one app per base, each with the splits whose names
    start with its name; a split that matches no base goes with the only base, else alone."""
    apks = sorted(apks)
    stems = {a.stem for a in apks}
    bases = [a for a in apks if not _is_split_name(a, stems)]
    if len(bases) <= 1:
        return [tuple(apks)] if apks else []
    groups: dict[Path, list[Path]] = {b: [b] for b in bases}
    for apk in apks:
        if apk in groups:
            continue
        owner = next((b for b in bases if apk.stem.startswith(b.stem + ".")), None)
        if owner is not None:
            groups[owner].append(apk)
        # `split_*`/`config.*` with several bases cannot be placed: left out, not guessed.
    return [tuple(g) for g in groups.values()]


def _nested_app_folder(folder: Path) -> Path | None:
    """The one subfolder that holds APKs, for a download laid out as `<id>/<id>/*.apk`."""
    try:
        subs = [d for d in folder.iterdir() if d.is_dir() and not d.is_symlink()]
    except OSError:
        return None
    with_apks = [d for d in subs if _split_apks(d)]
    return with_apks[0] if len(with_apks) == 1 and len(subs) == 1 else None


def _sniff(path: Path) -> InputKind | None:
    """The kind of a zip file whose name does not say, from the entries it holds."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return None
    if "AndroidManifest.xml" in names:
        return InputKind.APK
    if "base/manifest/AndroidManifest.xml" in names:
        return InputKind.AAB
    if any(n.startswith("Payload/") and ".app/" in n for n in names):
        return InputKind.IPA
    return None


def _file_kind(path: Path) -> InputKind:
    suffix = path.suffix.lower()
    if suffix in NOT_YET:
        raise UnsupportedInputError(f"{path.name}: sdklens cannot read {NOT_YET[suffix]} yet")
    kind = SUFFIXES.get(suffix)
    if not _is_zip(path):
        raise UnreadableInputError(f"{path.name}: not a zip archive, so not an app sdklens reads")
    if kind is None:
        sniffed = _sniff(path)
        if sniffed is None:
            raise UnsupportedInputError(f"{path.name}: not an app sdklens knows (.apk, .aab, .ipa)")
        if sniffed is not InputKind.APK:
            raise UnsupportedInputError(
                f"{path.name}: looks like {sniffed.value}; rename it to end in .{sniffed.value}"
            )
        kind = sniffed
    return kind


def detect(paths: Sequence[Path]) -> tuple[InputKind, tuple[Path, ...]]:
    """The input kind, and the files to read (a folder of split APKs becomes its APKs)."""
    if not paths:
        raise UnsupportedInputError("no app given")
    for path in paths:
        if not path.exists():
            raise UnsupportedInputError(f"{path}: no such file or folder")
    if len(paths) == 1 and paths[0].is_dir():
        folder = paths[0]
        try:
            if (folder / "Info.plist").is_file():
                return InputKind.IOS_APP, (folder,)
            apks = _split_apks(folder)
        except OSError as e:
            raise UnreadableInputError(f"cannot read {folder.name}: {e.strerror or e}") from e
        if not apks:
            # Android package names can end in .app too (com.example.app), and some download
            # tools put the APKs one folder deeper (<id>/<id>/*.apk).
            nested = _nested_app_folder(folder)
            if nested is not None:
                return detect((nested,))
        if not apks and folder.suffix.lower() == ".app":
            return InputKind.IOS_APP, (folder,)
        if not apks:
            raise UnsupportedInputError(
                f"{folder}: no .apk files in this folder (symbolic links are not followed)"
            )
        groups = group_apks(apks)
        if len(groups) > 1:
            raise UnsupportedInputError(
                f"{folder}: this folder holds {len(groups)} different apps; scan them one by "
                "one, or use `sdklens batch`"
            )
        paths = apks
    if any(p.is_dir() for p in paths):
        raise UnsupportedInputError("pass one folder on its own, or files only")
    kinds = [_file_kind(p) for p in paths]
    if len(paths) == 1:
        return kinds[0], tuple(paths)
    if all(k is InputKind.APK for k in kinds):
        return InputKind.APK_SET, tuple(paths)
    raise UnsupportedInputError(
        "several files can only be a base APK and its split APKs; pass other apps one at a time"
    )


def scan_app(
    paths: Sequence[Path],
    extractors: ExtractorTable,
    analyzers: Iterable[FrameworkAnalyzer] = (),
) -> tuple[AppSignals, tuple[FrameworkSignals, ...]]:
    """Detects the input kind, runs the extractor registered for it, then the framework
    analyzers over the app's files when the extractor can hand them out
    (sdklens.core.FileSource)."""
    kind, files = detect(paths)
    extractor = extractors.for_kind(kind)
    app = extractor.extract(files, kind)
    if not isinstance(extractor, FileSource):
        return app, ()
    with extractor.open_files(files, kind) as app_files:
        return app, analyze_frameworks(app, app_files, analyzers)
