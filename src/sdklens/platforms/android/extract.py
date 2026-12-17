"""The Android extractor: reads an APK, a base APK with its splits, or an App Bundle, and
returns the signals the core matcher needs.

readytoship opens the app and interprets the manifest (identity, permissions, application
class, launcher activities, the rules for split APKs). This module adds what readytoship does
not read: DEX code, every manifest component, <meta-data>, <queries>, native library names,
library version files and Google Play SDK Index files.

A scan reads the file as it is; it cannot see code an app downloads, unpacks or decrypts when
it runs. So the extractor also looks for cheap signs of that (DEX files and archives outside
the standard places, files of known app packers, required split APKs that were not given, a
cap that was hit) and says so in `unreadable` or `notes`, so that an empty result is not read
as proof. It does not try to defeat hiding.

Each zip entry is read on its own and dropped before the next, with a size cap, so memory
stays at about one DEX file at a time.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from sdklens.core import (
    FILE_ERRORS,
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
    is_platform,
    looks_obfuscated,
    ratio_note,
    root_of,
)
from sdklens.platforms._rts import LoadError, Manifest, axml, bundle, load_android
from sdklens.platforms.android.dex import MAGIC as DEX_MAGIC
from sdklens.platforms.android.dex import DexError, read_dex
from sdklens.platforms.android.files import ApkFiles, open_files
from sdklens.platforms.android.manifest import (
    SPLITS_REQUIRED_KEY,
    ManifestTree,
    read_tree,
    shadowed_attributes,
    string_pool_problem,
)

PLATFORM = "android"

MAX_DEX = 64 * 1024 * 1024  # real DEX files stay well under this (65,536 methods each)
MAX_DEX_FILES = 256
# Characters of all package names in the app, summed over its DEX files; each file is capped
# on its own (dex.MAX_PACKAGE_CHARS). Large real apps stay under a few MiB.
MAX_PACKAGE_CHARS = 16 << 20
MAX_MANIFEST = 16 * 1024 * 1024
MAX_VERSION_FILE = 4096  # version and .properties files are a few dozen bytes
MAX_VERSION_FILES = 4096

MAX_NAMED = 5  # file names spelled out in one note; the rest are counted

# The DEX files Android loads by itself: classes.dex, then classes2.dex, classes3.dex, ...
# (ART's DexFileLoader; there is no classes1.dex and no leading zero).
_DEX = re.compile(r"classes(?:[2-9]|[1-9]\d+)?\.dex")
# Archives that Android's class loaders can load code from at run time.
_NESTED_ARCHIVES = (".jar", ".apk")
_ELF_MAGIC = b"\x7fELF"
_ARCHIVE_MAGIC = (b"PK\x03\x04", b"7z\xbc\xaf\x27\x1c")  # zip (so .jar and .apk too), 7z

# A packed app's manifest still declares the real app's components, but the code that was read
# holds only the packer's loader. In 100 real apps read on 2026-12-15, the three packed ones
# missed every declared class, and the next highest app missed 37%.
PACKED_SHARE = 0.9
PACKED_MIN_COMPONENTS = 5  # fewer declared classes than this say too little

# File names that app packers (protectors) put in an APK, with the name APKiD gives the
# packer. A packed app ships its real code encrypted and unpacks it when it starts. Source:
# the APKiD project's packer rules (github.com/rednaga/APKiD, apkid/rules/apk/packers.yara),
# read 2026-12-03; only names that a rule matches on their own are used here. The list is
# short on purpose: it is a hint that code is hidden, not a packer detector.
PACKER_FILES = {
    "libjiagu.so": "Jiagu",
    "libjiagu_art.so": "Jiagu",
    "libsecexe.so": "Bangcle",
    "libsecmain.so": "Bangcle",
    "libDexHelper.so": "SecNeo",
    "libDexHelper-x86.so": "SecNeo",
    "libbaiduprotect.so": "Baidu",
    "libmobisec.so": "Alibaba",
    "libnqshield.so": "NQ Shield",
    "libAPKProtect.so": "APKProtect",
    "libchaosvmp.so": "Naga",
}
_ZIP_ERRORS = FILE_ERRORS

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
    dex_attempts: int = 0  # every DEX entry tried, read or not: caps the work per app
    dex_not_read: int = 0  # DEX entries skipped (a cap, or damaged): the packed check is off
    package_chars: int = 0  # of the names in `packages`
    version_files: int = 0
    version_files_skipped: int = 0  # past MAX_VERSION_FILES
    stray_dex: list[str] = field(default_factory=list)  # DEX files Android does not load itself
    nested_archives: list[str] = field(default_factory=list)  # .jar and .apk files, not read
    packers: dict[str, str] = field(default_factory=dict)  # packer name -> its file
    shadowed: list[str] = field(default_factory=list)  # notes on attributes given twice
    native_libs: dict[str, list[str]] = field(default_factory=dict)  # name -> paths
    not_libraries: list[str] = field(default_factory=list)  # .so files that are not ELF
    wanted: frozenset[str] = frozenset()  # the classes the manifests declare as components
    found: set[str] = field(default_factory=set)  # those of them that the DEX code defines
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
        # Manifests first, in every file: they name the component classes to look for in the code
        # (a base APK declares the components of its feature splits too).
        for manifests in (True, False):
            for path in paths:
                prefix = f"{path.name}!" if len(paths) > 1 else ""
                _scan_archive(path, is_bundle, prefix, scan, manifests)
            scan.wanted = frozenset(name for _, t in scan.trees for name in _classes(t))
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


def _classes(tree: ManifestTree) -> Iterator[str]:
    """The classes a manifest declares. An <activity-alias> is a second name for an activity,
    not a class."""
    return (name for tag, name in tree.components if tag != "activity-alias")


def _is_manifest(inner: str, is_bundle: bool) -> bool:
    return inner == ("@manifest/AndroidManifest.xml" if is_bundle else "AndroidManifest.xml")


def _scan_archive(path: Path, is_bundle: bool, prefix: str, scan: _Scan, manifests: bool) -> None:
    """Reads the file's manifests, or everything else."""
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
            if _is_manifest(inner, is_bundle) is not manifests:
                continue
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
    packer = PACKER_FILES.get(inner.rpartition("/")[2])
    if packer is not None:
        scan.packers.setdefault(packer, where)
    if is_bundle:
        if module_path is None:  # a Java resource under <module>/root/
            if not _code_elsewhere(zf, info, inner, where, scan):
                _java_resource(zf, info, inner, where, scan)
            return
        top, _, rest = module_path.partition("/")
        if module_path == "manifest/AndroidManifest.xml":
            _manifest(zf, info, where, bundle.read_xml, scan, file_name)
        elif top == "dex" and _DEX.fullmatch(rest):
            _dex(zf, info, where, scan)
        elif _code_elsewhere(zf, info, module_path, where, scan):
            pass
        elif top == "lib":
            _native_lib(zf, info, info.filename.split("/", 1)[1], where, scan)
        elif module_path == "assets/index.android.bundle":
            scan.react_native = True
        return
    if inner == "AndroidManifest.xml":
        _manifest(zf, info, where, axml.parse, scan, file_name)
    elif _DEX.fullmatch(inner):
        _dex(zf, info, where, scan)
    elif _code_elsewhere(zf, info, inner, where, scan):
        pass
    elif inner.startswith("lib/"):
        _native_lib(zf, info, inner, where, scan)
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
    problem = string_pool_problem(data) if parse is axml.parse else None
    if problem:
        raise UnreadableInputError(f"{where}: unreadable manifest ({problem})")
    try:
        root = parse(data)
    except (axml.AxmlError, bundle.ProtoError) as e:
        raise UnreadableInputError(f"{where}: unreadable manifest ({e})") from e
    scan.trees.append((file_name, read_tree(root, where)))
    twice = shadowed_attributes(data) if parse is axml.parse else []
    if twice:
        scan.shadowed.append(
            f"{where}: some elements have an attribute twice, with and without the android: "
            f"prefix ({', '.join(twice[:MAX_NAMED])}). Android reads only the android: one; this "
            "scan may have read the other, so names, permissions and settings taken from this "
            "manifest can be wrong."
        )


def _dex(zf: zipfile.ZipFile, info: zipfile.ZipInfo, where: str, scan: _Scan) -> None:
    scan.dex_attempts += 1
    if scan.dex_attempts > MAX_DEX_FILES:
        scan.dex_not_read += 1
        if scan.dex_attempts == MAX_DEX_FILES + 1:  # say it once, not once per entry
            scan.unreadable.append(
                f"{where}: more than {MAX_DEX_FILES} DEX files; the rest not read"
            )
        return
    data = _read(zf, info, MAX_DEX)
    if data is None:
        scan.dex_not_read += 1
        scan.unreadable.append(f"{where}: larger than {MAX_DEX >> 20} MiB; not read")
        return
    try:
        summary = read_dex(data, scan.wanted)
    except DexError as e:
        scan.dex_not_read += 1
        scan.unreadable.append(f"{where}: {e}")
        return
    finally:
        del data
    new = sum(len(name) for name in summary.packages if name not in scan.packages)
    if scan.package_chars + new > MAX_PACKAGE_CHARS:
        scan.dex_not_read += 1
        scan.unreadable.append(
            f"{where}: the app's package names add up to more than "
            f"{MAX_PACKAGE_CHARS >> 20} MiB; not read"
        )
        return
    scan.package_chars += new
    scan.dex_files += 1
    scan.found |= summary.found
    for name, count in summary.packages.items():
        package = scan.packages.setdefault(name, _Package())
        package.classes += count
        package.locations.add(where)


def _code_elsewhere(
    zf: zipfile.ZipFile, info: zipfile.ZipInfo, name: str, where: str, scan: _Scan
) -> bool:
    """Code in a place Android does not load by itself; True when `name` is such a file. A DEX
    file under another name or in another folder (assets/plugin.dex, classes02.dex) is read
    like the others, within the same caps, and remembered. A .jar or .apk is only remembered:
    it can hold DEX code, and it is not opened."""
    if name.endswith(".dex"):
        scan.stray_dex.append(where)
        _dex(zf, info, where, scan)
        return True
    if name.endswith(_NESTED_ARCHIVES):
        scan.nested_archives.append(where)
        return True
    return False


def _native_lib(
    zf: zipfile.ZipFile, info: zipfile.ZipInfo, inner: str, where: str, scan: _Scan
) -> None:
    """A native library, judged by its first bytes and not by its name alone: apps also hide
    DEX files and archives under names like libfoo.so."""
    parts = inner.split("/")
    if len(parts) == 3 and parts[2].endswith(".so"):
        with zf.open(info) as f:
            start = f.read(8)
        if start.startswith(DEX_MAGIC):
            scan.stray_dex.append(where)
            _dex(zf, info, where, scan)
            return
        if start.startswith(_ARCHIVE_MAGIC):
            scan.nested_archives.append(where)
            return
        if not start.startswith(_ELF_MAGIC):
            scan.not_libraries.append(where)
            return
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
        scan.version_files_skipped += 1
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


def _named(names: Sequence[str]) -> str:
    """`a, b` or, past MAX_NAMED names, `a, b, c, d, e and 7 more`."""
    shown = ", ".join(names[:MAX_NAMED])
    more = len(names) - MAX_NAMED
    return f"{shown} and {more} more" if more > 0 else shown


def _missing_splits(manifest: Manifest, trees: Sequence[ManifestTree]) -> list[str]:
    """Says when the base APK needs split APKs that were not given. A store splits an app
    into a base APK and split APKs (native libraries, screen densities, languages, feature
    modules); the base then says it cannot be installed alone (android:isSplitRequired, or
    bundletool's <meta-data>) and which kinds of split it needs (android:requiredSplitTypes,
    matched against each split's android:splitTypes, as Android's installer does)."""
    base = next((t for t in trees if t.split is None), None)
    splits = [t for t in trees if t.split is not None]
    marked = base is not None and any(
        m.name == SPLITS_REQUIRED_KEY and m.value == "true" for m in base.app_meta_data
    )
    required = set(manifest.required_split_types)
    if not splits:
        if not (manifest.is_split_required or marked or required):
            return []
        return [
            "The base APK says it needs its split APKs, and none were given. Code, native "
            "libraries and resources in the splits were not read. Pass the folder that holds "
            "every APK of the app."
        ]
    missing = sorted(required - {kind for tree in trees for kind in tree.split_types})
    if not missing:
        return []
    return [
        f"The base APK needs split APKs of these kinds, and none was given: {_named(missing)}. "
        "What they hold (native libraries, resources or code) was not read."
    ]


def _packed(scan: _Scan) -> str | None:
    """Says so when nearly every class the manifest declares is missing from the code. Not
    when the scan itself skipped a DEX file: the classes may be in the code it did not read."""
    if scan.dex_not_read:
        return None
    missing = len(scan.wanted - scan.found)
    if len(scan.wanted) < PACKED_MIN_COMPONENTS or missing < PACKED_SHARE * len(scan.wanted):
        return None
    classes = sum(p.classes for p in scan.packages.values())
    return (
        f"The app's real code was not seen: {missing} of the {len(scan.wanted)} classes its "
        f"manifest declares are in none of the code read ({_class_count(classes)}). This is what a "
        "packed app looks like: its code is encrypted and unpacked when it starts. SDKs in that "
        "code are not found."
    )


def _class_count(count: int) -> str:
    return f"{count} class" if count == 1 else f"{count} classes"


def _hidden_code(scan: _Scan) -> list[str]:
    """Parts the scan could not read that may hold code: packed apps, archives inside the
    app, and whatever lies past a cap."""
    out = []
    packed = _packed(scan)
    if packed:
        out.append(packed)
    for packer, where in sorted(scan.packers.items()):
        out.append(
            f'{where}: a file name that APKiD\'s packer rules list for "{packer}". A packed '
            "app keeps its real code encrypted and unpacks it when it starts, so that code was "
            "not read and SDKs in it are not found."
        )
    if scan.nested_archives:
        out.append(
            f"{_named(scan.nested_archives)}: archives inside the app (.jar, .apk, or an archive "
            "named .so) can hold code that the app loads at run time. They were not read."
        )
    if scan.version_files_skipped:
        out.append(
            f"More than {MAX_VERSION_FILES} library version files; the other "
            f"{scan.version_files_skipped} were not read, so SDKs named only there are missed."
        )
    return out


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
    # Settings are read from <application>-level <meta-data> only: Android gives SDKs those
    # (ApplicationInfo.metaData), not the entries inside a component. Android reads the base
    # APK first, then the split APKs ordered by split name, each in document order, into one
    # Bundle; so the list is in that order, and the last entry of a key is the one that counts.
    meta_data: list[MetaData] = []
    for _, tree in sorted(scan.trees, key=lambda item: item[1].split or ""):
        meta_data += tree.app_meta_data
    for _, tree in scan.trees:
        location = tree.location
        for tag, name in tree.components:
            component = (
                SignalKind.MANIFEST_COMPONENT
                if name in scan.found
                else SignalKind.DECLARED_COMPONENT
            )
            signals.append(Signal(component, name, location, f"<{tag}>"))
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
    unreadable = list(scan.unreadable) + scan.shadowed
    notes = list(scan.notes)
    if partial:
        splits = ", ".join(sorted({t.split or "?" for _, t in scan.trees}))
        unreadable.append(
            f"Only split APKs were given ({splits}); the base APK holds the code and the full "
            "manifest. Pass the base APK too for a complete scan."
        )
    elif scan.dex_files == 0 and not any("DEX" in u or ".dex" in u for u in unreadable):
        unreadable.append("No DEX code found, so no class names could be read.")
    if manifest is not None and kind is not InputKind.AAB:
        unreadable += _missing_splits(manifest, [t for _, t in scan.trees])
    unreadable += _hidden_code(scan)
    if scan.stray_dex:
        notes.append(
            f"DEX code outside the files Android loads by itself (classes.dex, classes2.dex, "
            f"...): {_named(scan.stray_dex)}. It was read like the rest, but it runs only if "
            "the app loads it at run time. An app that loads code this way can also download "
            "or unpack more code, which a scan of the file cannot see."
        )
    classes = sum(p.classes for p in packages)
    renamed = sum(p.classes for p in packages if looks_obfuscated(p.name))
    if classes and renamed and not _packed(scan):  # a packer's loader is renamed too
        notes.append(
            f"{renamed} of {classes} classes ({100 * renamed // classes}%) are in short or "
            "unnamed packages, which usually means a code shrinker (R8 or ProGuard) renamed "
            "them. SDKs inside renamed code cannot be named from package names."
        )
    if scan.not_libraries:
        notes.append(
            f"Named like a native library, but not one: {_named(scan.not_libraries)}. Such a file "
            "is not read (it can be data, or encrypted code), and its name is not evidence."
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
        ("components_without_code", len(scan.wanted - scan.found)),
        ("looks_packed", int(_packed(scan) is not None)),
        ("native_libraries", len(scan.native_libs)),
        ("version_files", scan.version_files),
    )
    return AppSignals(
        identity=identity,
        signals=tuple(signals),
        packages=packages,
        permissions=permissions,
        meta_data=tuple(meta_data),
        own_namespaces=_own_namespaces(manifest, identity.app_id or ""),
        unreadable=tuple(unreadable),
        notes=tuple(notes),
        stats=stats,
    )
