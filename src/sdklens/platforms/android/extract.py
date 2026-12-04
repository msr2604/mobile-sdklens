"""The Android extractor: reads an APK, a base APK with its splits, or an App Bundle, and
returns the signals the core matcher needs.

readytoship opens the app and interprets the manifest (identity, permissions, application
class, launcher activities, the rules for split APKs). This module adds what readytoship does
not read: DEX code, every manifest component, <meta-data>, <queries>, native library names,
library version files and Google Play SDK Index files.

Each zip entry is read on its own and dropped before the next, with a size cap, so memory
stays at about one DEX file at a time.
"""

from __future__ import annotations

import re
import zipfile
import zlib
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from readytoship.android.formats import axml, bundle
from readytoship.android.load import load as load_android
from readytoship.android.model import Manifest
from readytoship.core import LoadError

from sdklens.core import (
    AppIdentity,
    AppSignals,
    CodePackage,
    InputKind,
    MetaData,
    Permission,
    Signal,
    SignalKind,
    UnreadableInputError,
    UnsupportedInputError,
    inflates_too_much,
    ratio_note,
)
from sdklens.core.namespaces import is_platform, looks_obfuscated, root_of
from sdklens.platforms.android.dex import DexError, read_dex
from sdklens.platforms.android.files import ApkFiles, open_files
from sdklens.platforms.android.manifest import ManifestTree, read_tree

PLATFORM = "android"

MAX_DEX = 64 * 1024 * 1024  # real DEX files stay well under this (65,536 methods each)
MAX_DEX_FILES = 256
# Characters of all package names in the app, summed over its DEX files; each file is capped
# on its own (dex.MAX_PACKAGE_CHARS). Large real apps stay under a few MiB.
MAX_PACKAGE_CHARS = 16 << 20
MAX_MANIFEST = 16 * 1024 * 1024
MAX_VERSION_FILE = 4096  # version and .properties files are a few dozen bytes
MAX_VERSION_FILES = 4096

_DEX = re.compile(r"classes\d*\.dex")
_ZIP_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, OSError)

FLUTTER_NOTE = (
    "Flutter app (libflutter.so). Native SDKs that Flutter plugins bundle are found like any "
    "other; the Flutter section lists the Dart packages seen in libapp.so."
)
REACT_NATIVE_NOTE = (
    "React Native app (index.android.bundle). Native SDKs are found like any other; the React "
    "Native section lists the npm packages seen in the JavaScript bundle."
)


@dataclass
class _Package:
    classes: int = 0
    locations: set[str] = field(default_factory=set)


@dataclass
class _Scan:
    """What the archives held, summed across all files given."""

    trees: list[tuple[str, ManifestTree]] = field(default_factory=list)  # (file name, tree)
    packages: dict[str, _Package] = field(default_factory=dict)
    signals: list[Signal] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    dex_files: int = 0
    package_chars: int = 0  # of the names in `packages`
    version_files: int = 0
    native_libs: dict[str, list[str]] = field(default_factory=dict)  # name -> paths
    flutter: bool = False
    react_native: bool = False


class AndroidExtractor:
    """Implements sdklens.core.Extractor for Android apps."""

    name = "android"
    kinds = frozenset({InputKind.APK, InputKind.APK_SET, InputKind.AAB})

    def extract(self, paths: Sequence[Path], kind: InputKind) -> AppSignals:
        if not paths:
            raise UnsupportedInputError("no file given")
        is_bundle = kind is InputKind.AAB
        scan = _Scan()
        for path in paths:
            prefix = f"{path.name}!" if len(paths) > 1 else ""
            _scan_archive(path, is_bundle, prefix, scan)
        return _signals(paths, kind, scan)

    @contextmanager
    def open_files(self, paths: Sequence[Path], kind: InputKind) -> Iterator[ApkFiles]:
        """The app's files for framework analyzers (sdklens.core.FileSource)."""
        with open_files(paths, kind) as files:
            yield files


# --- reading the archives ------------------------------------------------------------------


def _open(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except _ZIP_ERRORS as e:
        raise UnreadableInputError(f"cannot open {path.name}: {e}") from e


def _read(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes | None:
    """The entry's bytes, or None when it is larger than `limit`."""
    if info.file_size > limit:
        return None
    with zf.open(info) as f:
        data = f.read(limit + 1)
    return None if len(data) > limit else data


def _split_entry(name: str, is_bundle: bool) -> tuple[str, str] | None:
    """(module, path inside the module). An APK is one module, ""; in an App Bundle each module
    is a top-level folder and its Java resources sit under <module>/root/."""
    if not is_bundle:
        return "", name
    module, sep, rest = name.partition("/")
    if not sep or not rest:
        return None
    if rest.startswith("root/"):
        return module, rest.removeprefix("root/")
    return module, "@" + rest  # module-level entries: manifest/, dex/, lib/, assets/


def _scan_archive(path: Path, is_bundle: bool, prefix: str, scan: _Scan) -> None:
    with _open(path) as zf:
        try:
            infos = zf.infolist()
        except _ZIP_ERRORS as e:  # pragma: no cover - ZipFile() already read the directory
            raise UnreadableInputError(f"cannot read {path.name}: {e}") from e
        for info in infos:
            if info.is_dir():
                continue
            split = _split_entry(info.filename, is_bundle)
            if split is None:
                continue
            _, inner = split
            where = prefix + info.filename
            if info.flag_bits & 0x1:
                scan.unreadable.append(f"{where}: encrypted zip entry, not read")
                continue
            if inflates_too_much(info):
                scan.unreadable.append(ratio_note(where, info))
                continue
            try:
                _entry(zf, info, inner, is_bundle, where, scan, path.name)
            except _ZIP_ERRORS as e:
                scan.unreadable.append(f"{where}: unreadable ({e})")


def _entry(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    inner: str,
    is_bundle: bool,
    where: str,
    scan: _Scan,
    file_name: str,
) -> None:
    module_path = inner.removeprefix("@") if is_bundle and inner.startswith("@") else None
    if is_bundle:
        if module_path is None:  # a Java resource under <module>/root/
            _java_resource(zf, info, inner, where, scan)
            return
        top, _, rest = module_path.partition("/")
        if module_path == "manifest/AndroidManifest.xml":
            _manifest(zf, info, where, bundle.read_xml, scan, file_name)
        elif top == "dex" and _DEX.fullmatch(rest):
            _dex(zf, info, where, scan)
        elif top == "lib":
            _native_lib(info.filename.split("/", 1)[1], where, scan)
        elif module_path == "assets/index.android.bundle":
            scan.react_native = True
        return
    if inner == "AndroidManifest.xml":
        _manifest(zf, info, where, axml.parse, scan, file_name)
    elif _DEX.fullmatch(inner):
        _dex(zf, info, where, scan)
    elif inner.startswith("lib/"):
        _native_lib(inner, where, scan)
    elif inner == "assets/index.android.bundle":
        scan.react_native = True
    else:
        _java_resource(zf, info, inner, where, scan)


def _manifest(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    where: str,
    parse: Callable[[bytes], axml.Element],
    scan: _Scan,
    file_name: str,
) -> None:
    data = _read(zf, info, MAX_MANIFEST)
    if data is None:
        raise UnreadableInputError(f"{where} is larger than {MAX_MANIFEST >> 20} MiB")
    try:
        root = parse(data)
    except (axml.AxmlError, bundle.ProtoError) as e:
        raise UnreadableInputError(f"{where}: unreadable manifest ({e})") from e
    scan.trees.append((file_name, read_tree(root, where)))


def _dex(zf: zipfile.ZipFile, info: zipfile.ZipInfo, where: str, scan: _Scan) -> None:
    if scan.dex_files >= MAX_DEX_FILES:
        scan.unreadable.append(f"{where}: more than {MAX_DEX_FILES} DEX files; not read")
        return
    data = _read(zf, info, MAX_DEX)
    if data is None:
        scan.unreadable.append(f"{where}: larger than {MAX_DEX >> 20} MiB; not read")
        return
    try:
        summary = read_dex(data)
    except DexError as e:
        scan.unreadable.append(f"{where}: {e}")
        return
    finally:
        del data
    new = sum(len(name) for name in summary.packages if name not in scan.packages)
    if scan.package_chars + new > MAX_PACKAGE_CHARS:
        scan.unreadable.append(
            f"{where}: the app's package names add up to more than "
            f"{MAX_PACKAGE_CHARS >> 20} MiB; not read"
        )
        return
    scan.package_chars += new
    scan.dex_files += 1
    for name, count in summary.packages.items():
        package = scan.packages.setdefault(name, _Package())
        package.classes += count
        package.locations.add(where)


def _native_lib(inner: str, where: str, scan: _Scan) -> None:
    parts = inner.split("/")
    if len(parts) == 3 and parts[2].endswith(".so"):
        scan.native_libs.setdefault(parts[2], []).append(where)
        if parts[2] == "libflutter.so":
            scan.flutter = True


def _version_name(inner: str) -> str | None:
    """The name a version file is matched by: META-INF/<group>_<artifact>.version, or
    <artifact>.properties at the root of the Java resources."""
    if inner.startswith("META-INF/") and inner.endswith(".version") and inner.count("/") == 1:
        return inner
    if "/" not in inner and inner.endswith(".properties"):
        return inner
    return None


_SDK_INDEX_FILE = "verification.properties"


def sdk_index_artifact(inner: str) -> str | None:
    """`group:artifact` from a Google Play SDK Index file,
    META-INF/<group, dots as slashes>/<artifact>/verification.properties. SDKs registered in
    the SDK Index ship it as a Java resource (a token, no version), so it survives R8."""
    if not inner.startswith("META-INF/") or not inner.endswith("/" + _SDK_INDEX_FILE):
        return None
    parts = inner.split("/")[1:-1]
    if len(parts) < 2 or not all(parts):
        return None
    return ".".join(parts[:-1]) + ":" + parts[-1]


def _version_text(name: str, data: bytes) -> str | None:
    text = data.decode("utf-8", errors="replace")
    if name.endswith(".version"):
        value = text.strip()
        return value if value and "\n" not in value else None
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "version" and value.strip():
            return value.strip()
    return None


def _java_resource(
    zf: zipfile.ZipFile, info: zipfile.ZipInfo, inner: str, where: str, scan: _Scan
) -> None:
    artifact = sdk_index_artifact(inner)
    name = _version_name(inner)
    if name is None and artifact is None:
        return
    if scan.version_files >= MAX_VERSION_FILES:
        return
    scan.version_files += 1
    if artifact is not None:  # the file names the artifact, not its version: nothing to read
        detail = "Google Play SDK Index file"
        scan.signals.append(Signal(SignalKind.MAVEN_ARTIFACT, artifact, where, detail))
        return
    assert name is not None
    data = _read(zf, info, MAX_VERSION_FILE)
    version = _version_text(name, data) if data is not None else None
    scan.signals.append(Signal(SignalKind.VERSION_FILE, name, where, version))


# --- turning the scan into AppSignals -------------------------------------------------------


def _load_manifest(paths: Sequence[Path]) -> Manifest:
    try:
        return load_android(paths).manifest
    except LoadError as e:
        raise UnreadableInputError(str(e)) from e


def _own_namespaces(manifest: Manifest | None, package: str) -> tuple[str, ...]:
    """The roots of the app's own code: its package, application class and launcher
    activities. The code namespace can differ from the package name (org.mozilla.firefox
    ships org.mozilla.fenix classes), hence the classes. Platform classes (an app that uses
    android.app.Application as is) say nothing about the app's own code."""
    roots = set()
    if package.count(".") >= 1:
        roots.add(root_of(package))
    if manifest is not None:
        launchers = [a.name for a in manifest.activities if a.is_launcher]
        classes = [manifest.app_class or "", *launchers]
        for name in classes:
            owner = name.rpartition(".")[0]
            if owner.count(".") >= 1 and not is_platform(owner):
                roots.add(root_of(owner))
    return tuple(sorted(roots))


def _signals(paths: Sequence[Path], kind: InputKind, scan: _Scan) -> AppSignals:
    if not scan.trees:
        raise UnreadableInputError("no AndroidManifest.xml found; is this an Android app?")
    bases = [tree for _, tree in scan.trees if tree.split is None]
    if len(bases) > 1 and kind is not InputKind.AAB:
        # An argument problem, not an unreadable app: exit code 2, like other usage errors.
        raise UnsupportedInputError(
            "more than one base APK given; pass one base APK and its split APKs"
        )
    partial = not bases
    manifest = None if partial else _load_manifest(paths)
    main = bases[0] if bases else scan.trees[0][1]

    signals = list(scan.signals)
    meta_data: list[MetaData] = []
    for _, tree in scan.trees:
        location = tree.location
        for tag, name in tree.components:
            signals.append(Signal(SignalKind.MANIFEST_COMPONENT, name, location, f"<{tag}>"))
        meta_data += tree.meta_data
        for entry in tree.meta_data:
            signals.append(Signal(SignalKind.META_DATA, entry.name, entry.location, entry.value))
        for name in tree.query_packages:
            signals.append(Signal(SignalKind.MANIFEST_QUERY, name, location, "<queries> package"))
        for name in tree.query_providers:
            signals.append(Signal(SignalKind.MANIFEST_QUERY, name, location, "<queries> provider"))
    for lib, where in sorted(scan.native_libs.items()):
        abis = sorted({w.rsplit("/", 2)[-2] for w in where})
        signals.append(Signal(SignalKind.NATIVE_LIB, lib, where[0], "ABIs: " + ", ".join(abis)))
    signals = list(dict.fromkeys(signals))  # the same entry in a base and a split counts once

    permissions = (
        tuple(Permission(p.name, p.max_sdk, "AndroidManifest.xml") for p in manifest.permissions)
        if manifest is not None
        else ()
    )
    packages = tuple(
        CodePackage(name, p.classes, tuple(sorted(p.locations)))
        for name, p in sorted(scan.packages.items())
    )
    identity = AppIdentity(
        platform=PLATFORM,
        app_id=(manifest.package if manifest else main.package) or "?",
        version_name=(manifest.version_name if manifest else main.version_name) or None,
        version_code=main.version_code,
        input_kind=kind,
        files=tuple(p.name for p in paths),
        partial=partial,
    )
    unreadable = list(scan.unreadable)
    notes = list(scan.notes)
    if partial:
        splits = ", ".join(sorted({t.split or "?" for _, t in scan.trees}))
        unreadable.append(
            f"Only split APKs were given ({splits}); the base APK holds the code and the full "
            "manifest. Pass the base APK too for a complete scan."
        )
    elif scan.dex_files == 0 and not any("DEX" in u or ".dex" in u for u in unreadable):
        unreadable.append("No DEX code found, so no class names could be read.")
    classes = sum(p.classes for p in packages)
    renamed = sum(p.classes for p in packages if looks_obfuscated(p.name))
    if classes and renamed:
        notes.append(
            f"{renamed} of {classes} classes ({100 * renamed // classes}%) are in short or "
            "unnamed packages, which usually means a code shrinker (R8 or ProGuard) renamed "
            "them. SDKs inside renamed code cannot be named from package names."
        )
    if scan.flutter:
        notes.append(FLUTTER_NOTE)
    if scan.react_native:
        notes.append(REACT_NATIVE_NOTE)
    stats = (
        ("dex_files", scan.dex_files),
        ("classes", classes),
        ("packages", len(packages)),
        ("renamed_classes", renamed),
        ("manifest_components", sum(len(t.components) for _, t in scan.trees)),
        ("native_libraries", len(scan.native_libs)),
        ("version_files", scan.version_files),
    )
    return AppSignals(
        identity=identity,
        signals=tuple(signals),
        packages=packages,
        permissions=permissions,
        meta_data=tuple(dict.fromkeys(meta_data)),
        own_namespaces=_own_namespaces(manifest, identity.app_id or ""),
        unreadable=tuple(unreadable),
        notes=tuple(notes),
        stats=stats,
    )
