"""Works out what kind of finished app the user gave, and hands it to the right extractor.

The extractors themselves are registered by the command line in a core ExtractorTable, so this
module never imports a platform module.
"""

from __future__ import annotations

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
    try:
        with path.open("rb") as f:
            return f.read(2) == _ZIP_MAGIC
    except OSError as e:
        raise UnreadableInputError(f"cannot read {path.name}: {e.strerror or e}") from e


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
        if folder.suffix.lower() == ".app" or (folder / "Info.plist").is_file():
            return InputKind.IOS_APP, (folder,)
        apks = tuple(sorted(p for p in folder.iterdir() if p.suffix.lower() == ".apk"))
        if not apks:
            raise UnsupportedInputError(f"{folder}: no .apk files in this folder")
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


def scan(paths: Sequence[Path], extractors: ExtractorTable) -> AppSignals:
    """Detects the input kind and runs the extractor registered for it."""
    kind, files = detect(paths)
    return extractors.for_kind(kind).extract(files, kind)


def scan_app(
    paths: Sequence[Path], extractors: ExtractorTable, analyzers: Iterable[FrameworkAnalyzer]
) -> tuple[AppSignals, tuple[FrameworkSignals, ...]]:
    """Like `scan`, then runs the framework analyzers over the app's files, when the extractor
    can hand them out (sdklens.core.FileSource)."""
    kind, files = detect(paths)
    extractor = extractors.for_kind(kind)
    app = extractor.extract(files, kind)
    if not isinstance(extractor, FileSource):
        return app, ()
    with extractor.open_files(files, kind) as app_files:
        return app, analyze_frameworks(app, app_files, analyzers)
