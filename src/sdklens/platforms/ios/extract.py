"""The iOS extractor: reads an .ipa or a .app folder and returns the signals the core matcher
needs.

readytoship opens the app: the app's Info.plist, every code bundle (the app, frameworks,
extensions, nested apps) with its binaries' imported symbols, privacy manifests, and the
resource bundles. This module adds what readytoship does not read:

- each framework's own Info.plist (name, bundle id, version);
- Mach-O load commands (macho.py): linked libraries, encryption info, build version, and the
  entitlements in the code signature;
- Objective-C class names from the class-name section, and Swift module names from the
  mangled Swift class names there;
- configuration clues in the app's own Info.plist: its top-level keys, URL schemes
  (CFBundleURLTypes), LSApplicationQueriesSchemes and SKAdNetworkItems; and the tracking
  domains in privacy manifests. They say what the app is set up for, not what code it holds
  (sdklens.core.confidence, CONFIG_KINDS).

App Store downloads are encrypted (FairPlay). sdklens never decrypts: for an encrypted binary
it skips the class-name section (ciphertext) and says so, and still reads what encryption
leaves readable: the bundle layout, Info.plists, privacy manifests, resource bundle names, load
commands, the symbol table and the code signature.
"""

from __future__ import annotations

import dataclasses
import plistlib
import re
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from sdklens.core import (
    AccessedApi,
    AppIdentity,
    AppSignals,
    CollectedDataType,
    InputKind,
    MetaData,
    ObjcClass,
    Permission,
    PrivacyManifest,
    Signal,
    SignalKind,
    UnreadableInputError,
    UnsupportedInputError,
    inflates_too_much,
    ratio_note,
)
from sdklens.platforms._rts import (
    CodeBundle,
    IosApp,
    LoadError,
    freeze,
    is_array,
    load_ios,
    load_ipa_without,
)
from sdklens.platforms._rts import PrivacyManifest as RtsManifest
from sdklens.platforms.ios.files import ZIP_ERRORS, AppFiles, open_app
from sdklens.platforms.ios.macho import (
    MAX_CLASS_NAMES,
    MachO,
    MachOError,
    class_names,
    entitlements_blob,
    read_macho,
)

PLATFORM = "ios"

MAX_PLIST = 1 << 20  # a framework's Info.plist is a few KiB
MAX_CLASS_NAMES_TOTAL = 1_000_000  # Objective-C names kept from the whole app
MAX_VALUE = 200  # longest Info.plist or entitlement value kept as evidence detail
MAX_CLUES = 1000  # Info.plist clues of each kind kept (real apps list a few hundred at most)

# Per binary; what an App Store build means for the whole scan is said once, at the top of the
# report (sdklens.reports.common.wording.store_build_text).
ENCRYPTED = (
    "{path}: encrypted by the App Store; its Objective-C class names and Swift modules were not "
    "read (its load commands and imported symbols were)."
)
NO_CLASS_NAMES = (
    "{path}: defines classes, but has no readable class-name section "
    "(__TEXT,__objc_classname); Objective-C class names and Swift modules in this binary "
    "were not seen, so SDKs linked into it can be missing."
)
CLASS_NAME_LIMIT = (
    "{path}: more than {limit:,} class names; the rest were not read, so SDKs seen only "
    "there can be missing."
)
TOTAL_CLASS_NAME_LIMIT = (
    f"The app has more than {MAX_CLASS_NAMES_TOTAL:,} Objective-C class names; the rest were "
    "not kept, so SDKs seen only there can be missing."
)
STATIC_NOTE = (
    "SDKs linked statically into an app binary have no bundle of their own. sdklens finds "
    "them by Objective-C class prefixes, Swift module names and resource bundle names, which "
    "is less certain than a framework bundle with its Info.plist; an SDK with none of these "
    "can be missed."
)
FLUTTER_NOTE = (
    "Flutter app (Flutter.framework). Native SDKs that Flutter plugins bundle are found like "
    "any other; the Flutter section lists the Dart packages seen in App.framework."
)
REACT_NATIVE_NOTE = (
    "React Native app (main.jsbundle). Native SDKs are found like any other; the React Native "
    "section lists the npm packages seen in the JavaScript bundle."
)

_USAGE_KEY = re.compile(r"NS\w+UsageDescription")
_OBJC_CLASS_SYMBOL = "_OBJC_CLASS_$_"
# Swift classes and protocols in the ObjC runtime: _TtC<len><module><len><class>,
# _TtCC... for nested classes, _TtP<len><module>...; "_TtCs" is the standard library.
_SWIFT_NAME = re.compile(r"_Tt[CPG]{1,4}(\d{1,3})")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass
class _Scan:
    signals: list[Signal] = field(default_factory=list)
    objc: dict[tuple[str, str, bool], None] = field(default_factory=dict)
    manifests: list[PrivacyManifest] = field(default_factory=list)
    own: set[str] = field(default_factory=set)
    unreadable: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    binaries: int = 0
    encrypted: int = 0
    frameworks: int = 0
    linked: set[str] = field(default_factory=set)
    class_names_dropped: bool = False  # more than MAX_CLASS_NAMES_TOTAL were seen


class IosExtractor:
    """Implements sdklens.core.Extractor for iOS apps."""

    name = "ios"
    kinds = frozenset({InputKind.IPA, InputKind.IOS_APP})

    def extract(self, paths: Sequence[Path], kind: InputKind) -> AppSignals:
        if len(paths) != 1:
            raise UnsupportedInputError("scan one iOS app at a time")
        skipped = check_size(paths[0])
        try:
            app = _load_without(paths[0], skipped) if skipped else load_ios(paths)
        except LoadError as e:
            raise UnreadableInputError(str(e)) from e
        try:
            with open_app(paths[0]) as files:
                signals = _extract(app, files, kind, paths[0])
        except (zipfile.BadZipFile, OSError) as e:
            raise UnreadableInputError(f"cannot read {paths[0].name}: {e}") from e
        if not skipped:
            return signals
        notes = tuple(note for _, note in sorted(skipped.items()))
        return dataclasses.replace(signals, unreadable=notes + signals.unreadable)

    @contextmanager
    def open_files(self, paths: Sequence[Path], kind: InputKind) -> Iterator[AppFiles]:
        """The app's files for framework analyzers (sdklens.core.FileSource)."""
        if len(paths) != 1:
            raise UnsupportedInputError("scan one iOS app at a time")
        try:
            with open_app(paths[0]) as files:
                yield files
        except (zipfile.BadZipFile, OSError) as e:
            raise UnreadableInputError(f"cannot read {paths[0].name}: {e}") from e


# --- size checks before readytoship reads the app ------------------------------------------

# readytoship reads every Mach-O binary whole (to list its symbols), so memory follows the
# inflated size of the binaries. Before it runs, sdklens refuses an app whose binaries add up
# to more than this, or whose .ipa holds an entry that inflates suspiciously much.
MAX_BINARIES = 1 << 30  # 1 GiB of binary code in one app (large games ship a few hundred MiB)


def _maybe_binary(name: str) -> bool:
    """A file readytoship may read whole as code: no extension (executables), or a .dylib."""
    base = name.rsplit("/", 1)[-1]
    return "." not in base or base.endswith(".dylib")


def check_size(path: Path) -> dict[str, str]:
    """Checks, before anything is inflated, that reading the app takes no more memory than a
    real app needs. Returns the .ipa entries that inflate suspiciously much (name -> note):
    they are skipped, like such entries in an APK. Raises UnreadableInputError when the
    binaries left add up to more than MAX_BINARIES."""
    skipped: dict[str, str] = {}
    if path.is_dir():
        total = sum(
            p.stat().st_size
            for p in path.rglob("*")
            if _maybe_binary(p.name) and p.is_file() and not p.is_symlink()
        )
    else:
        try:
            with zipfile.ZipFile(path) as zf:
                infos = [i for i in zf.infolist() if not i.is_dir()]
        except (zipfile.BadZipFile, OSError) as e:
            raise UnreadableInputError(f"cannot open {path.name}: {e}") from e
        skipped = {i.filename: ratio_note(i.filename, i) for i in infos if inflates_too_much(i)}
        total = sum(
            i.file_size for i in infos if _maybe_binary(i.filename) and i.filename not in skipped
        )
    if total > MAX_BINARIES:
        raise UnreadableInputError(
            f"{path.name}: the app has {total >> 20} MiB of binaries, more than the "
            f"{MAX_BINARIES >> 20} MiB sdklens reads; not scanned"
        )
    return skipped


def _load_without(path: Path, skipped: Mapping[str, str]) -> IosApp:
    """readytoship's reading of the .ipa at `path`, without the `skipped` entries. If
    readytoship's internals ever change, the app is refused as before."""
    app = load_ipa_without(path, skipped)
    if app is None:
        raise UnreadableInputError(f"{path.name}: {next(iter(skipped.values()))}")
    return app


# --- helpers ----------------------------------------------------------------------------------


def _plist(data: bytes) -> Mapping[str, Any]:
    """A property list's top-level dictionary, read-only (readytoship's freeze caps its size).
    Anything wrong is a ValueError."""
    try:
        value = plistlib.loads(data)
        if not isinstance(value, dict):
            raise ValueError("the top level is not a dictionary")
        frozen: Mapping[str, Any] = freeze(value)
        return frozen
    except ValueError:
        raise
    except RecursionError:
        raise ValueError("nested too deeply") from None
    except Exception as e:  # plistlib raises many types on malformed input
        raise ValueError(f"not a property list ({type(e).__name__})") from e


def _text(value: object) -> str:
    """A plist value as short text: true/false, numbers, strings, lists of those."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float | str):
        text = str(value)
    elif is_array(value):
        text = ", ".join(_text(v) for v in list(value)[:10])
    else:
        text = f"({type(value).__name__})"
    return text if len(text) <= MAX_VALUE else text[:MAX_VALUE] + "..."


def _string_items(mapping: Mapping[Any, Any]) -> list[tuple[str, Any]]:
    """The entries of a property-list dictionary with string keys, sorted by key. A binary
    plist can hold other keys (null, numbers); they name nothing sdklens reads, and sorting
    them with strings would fail."""
    return sorted((k, v) for k, v in mapping.items() if isinstance(k, str))


def _str(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _module_name(executable: str) -> str:
    """Xcode's default module name for a target: non-identifier characters become _."""
    name = re.sub(r"\W", "_", executable)
    return "_" + name if name[:1].isdigit() else name


def swift_module(class_name: str) -> str | None:
    """The module of a mangled Swift class or protocol name: _TtC7MyKit4View -> MyKit."""
    m = _SWIFT_NAME.match(class_name)
    if not m:
        return None
    size = int(m.group(1))
    name = class_name[m.end() : m.end() + size]
    rest = class_name[m.end() + size :]
    # The module is followed by the length and name of the class or protocol.
    after = re.match(r"(\d{1,3})", rest)
    if len(name) != size or not _IDENTIFIER.fullmatch(name) or not after:
        return None
    return name if len(rest) >= len(after.group(1)) + int(after.group(1)) else None


def _app_root(bundle_id: str) -> str | None:
    """com.example.app -> com.example: frameworks under it are the app maker's own."""
    parts = bundle_id.split(".")
    return ".".join(parts[:2]) if len(parts) >= 2 and all(parts[:2]) else None


# --- the parts of the app ----------------------------------------------------------------------


def _framework_info(files: AppFiles, prefix: str, scan: _Scan) -> Mapping[str, Any] | None:
    for name in (f"{prefix}/Info.plist", f"{prefix}/Resources/Info.plist"):
        if name not in files.names:
            continue
        data = files.read(name, MAX_PLIST)
        if data is None:
            scan.unreadable.append(f"{name}: larger than {MAX_PLIST >> 10} KiB; not read")
            return None
        try:
            return _plist(data)
        except ValueError as e:
            scan.unreadable.append(f"{name}: unreadable ({e})")
            return None
    return None


_PLACEHOLDER = re.compile(r"[01](?:\.0+)*|0+(?:\.0+)*")
_RELEASE = re.compile(r"\d+(?:\.\d+){1,3}")


def framework_version(info: Mapping[str, Any]) -> str | None:
    """The SDK version a framework's Info.plist states. Many vendor frameworks leave
    CFBundleShortVersionString at Xcode's default (`1.0`; AppsFlyerLib 7.0.4, FBSDKCoreKit
    19.0.1 and OneSignalCore 5.8.1 all do) and some put the release in CFBundleVersion. So a
    placeholder short version (1, 1.0, 0.0.0 and the like) gives way to a CFBundleVersion that
    looks like a dotted release; otherwise the version is unknown rather than `1.0`."""
    short = _str(info.get("CFBundleShortVersionString"))
    if short and not _PLACEHOLDER.fullmatch(short.strip()):
        return short
    build = (_str(info.get("CFBundleVersion")) or "").strip()
    if _RELEASE.fullmatch(build) and not _PLACEHOLDER.fullmatch(build):
        return build
    return None


def _framework(files: AppFiles, bundle: CodeBundle, app_root: str | None, scan: _Scan) -> None:
    scan.frameworks += 1
    stem = PurePosixPath(bundle.path).stem
    info = _framework_info(files, bundle.path, scan) or {}
    bundle_id = _str(info.get("CFBundleIdentifier"))
    version = framework_version(info)
    if app_root and bundle_id and bundle_id.startswith(app_root + "."):
        scan.own.add(stem)
    parts = []
    if bundle_id:
        parts.append(f"bundle id {bundle_id}")
    if version:
        parts.append(f"version {version}")
    if not info:
        parts.append("no readable Info.plist")
    if bundle.manifests:
        parts.append("with a privacy manifest")
    scan.signals.append(
        Signal(SignalKind.FRAMEWORK_BUNDLE, stem, bundle.path, ", ".join(parts), version)
    )


def _dylib_bundles(files: AppFiles, scan: _Scan) -> None:
    """Loose dynamic libraries in Frameworks/ (not the old Swift runtime, libswift*)."""
    for name in sorted(files.names):
        parts = name.split("/")
        if len(parts) == 2 and parts[0] == "Frameworks" and parts[1].endswith(".dylib"):
            if parts[1].startswith("libswift"):
                continue
            stem = parts[1].removesuffix(".dylib")
            scan.signals.append(Signal(SignalKind.FRAMEWORK_BUNDLE, stem, name, "dynamic library"))


def _resource_bundles(app: IosApp, scan: _Scan) -> None:
    for rb in app.resource_bundles:
        if rb.path == "Settings.bundle":  # the app's own Settings page, by Apple's convention
            continue
        detail = "resource bundle" + (" with a privacy manifest" if rb.has_manifest else "")
        scan.signals.append(Signal(SignalKind.FRAMEWORK_BUNDLE, rb.name, rb.path, detail))


def _binary(
    files: AppFiles,
    path: str,
    symbols: frozenset[str],
    error: str,
    main_executable: bool,
    scan: _Scan,
) -> None:
    scan.binaries += 1
    if error:
        scan.unreadable.append(f"{path}: imported symbols not read ({error})")
    for symbol in symbols:
        if symbol.startswith(_OBJC_CLASS_SYMBOL):
            name = symbol[len(_OBJC_CLASS_SYMBOL) :]
            if name:
                _keep_class(scan, (name, path, True))
    try:
        with files.source(path) as src:
            macho = read_macho(src)
            _load_commands(macho, path, scan)
            if macho.encrypted:
                scan.encrypted += 1
                scan.unreadable.append(ENCRYPTED.format(path=path))
            else:
                names = class_names(src, macho.main)
                if macho.main.has_classes and not names:
                    scan.unreadable.append(NO_CLASS_NAMES.format(path=path))
                if len(names) >= MAX_CLASS_NAMES:
                    scan.unreadable.append(
                        CLASS_NAME_LIMIT.format(path=path, limit=MAX_CLASS_NAMES)
                    )
                _classes(names, path, scan)
            if main_executable:
                _entitlements(entitlements_blob(src, macho.main), path, scan)
    except MachOError as e:
        scan.unreadable.append(f"{path}: load commands not read ({e})")
    except ZIP_ERRORS as e:
        scan.unreadable.append(f"{path}: unreadable ({e})")


def _load_commands(macho: MachO, path: str, scan: _Scan) -> None:
    main = macho.main
    if not macho.has_arm64:
        cpus = ", ".join(s.cpu for s in macho.slices)
        scan.notes.append(f"{path}: no 64-bit arm64 slice ({cpus}); the {main.cpu} slice was read.")
    if main.platform and main.platform.endswith("-simulator"):
        scan.notes.append(f"{path}: built for the {main.platform}, not for devices.")
    for dylib in macho.dylibs:
        scan.linked.add(dylib.path)
        detail = dylib.path + (" (weak)" if dylib.weak else "")
        scan.signals.append(Signal(SignalKind.LINKED_LIBRARY, dylib.name, path, detail))


def _keep_class(scan: _Scan, key: tuple[str, str, bool]) -> None:
    """Keeps an Objective-C class name, up to MAX_CLASS_NAMES_TOTAL; past it, says so."""
    if len(scan.objc) < MAX_CLASS_NAMES_TOTAL:
        scan.objc[key] = None
    elif key not in scan.objc:
        scan.class_names_dropped = True


def _classes(names: Sequence[str], path: str, scan: _Scan) -> None:
    modules: dict[str, int] = {}
    for name in names:
        if name.startswith("_Tt"):
            module = swift_module(name)
            if module and module != "__C":
                modules[module] = modules.get(module, 0) + 1
        else:
            _keep_class(scan, (name, path, False))
    for module, count in sorted(modules.items()):
        scan.signals.append(
            Signal(SignalKind.SWIFT_MODULE, module, path, f"{count} Swift classes or protocols")
        )


def _entitlements(blob: bytes | None, path: str, scan: _Scan) -> None:
    if blob is None:
        return
    try:
        entitlements = _plist(blob)
    except ValueError as e:
        scan.unreadable.append(f"{path}: entitlements in the code signature not read ({e})")
        return
    for key, value in _string_items(entitlements):
        location = f"{path} (code signature)"
        scan.signals.append(Signal(SignalKind.ENTITLEMENT, str(key), location, _text(value)))


def _bool(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _strings(value: object) -> tuple[str, ...]:
    return tuple(v for v in value if isinstance(v, str)) if is_array(value) else ()


def _manifest_owner(bundle: CodeBundle, path: str, own_bundle: bool) -> tuple[str, str, bool]:
    """(bundle path, bundle name, own) for a manifest of `bundle`. A manifest in a resource
    bundle at the top of the app or an extension belongs to that resource bundle (how static
    SDKs ship theirs); one anywhere inside a framework belongs to the framework."""
    rest = path[len(bundle.path) + 1 :] if bundle.path else path
    if bundle.kind == "framework":
        return bundle.path, PurePosixPath(bundle.path).stem, own_bundle
    if "/" in rest:
        folder = rest.split("/")[0]
        full = f"{bundle.path}/{folder}" if bundle.path else folder
        return full, folder, False
    return bundle.path, PurePosixPath(bundle.path).name if bundle.path else "", True


def _manifest(m: RtsManifest, bundle: CodeBundle, own_bundle: bool) -> PrivacyManifest:
    where, name, own = _manifest_owner(bundle, m.path, own_bundle)
    if m.content is None:
        return PrivacyManifest(m.path, where, name, own, error=m.error or "unreadable")
    c = m.content
    collected = []
    raw_collected = c.get("NSPrivacyCollectedDataTypes")
    for item in raw_collected if is_array(raw_collected) else ():
        if not isinstance(item, Mapping):
            continue
        kind = _str(item.get("NSPrivacyCollectedDataType"))
        if kind is None:
            continue
        collected.append(
            CollectedDataType(
                kind,
                _bool(item.get("NSPrivacyCollectedDataTypeLinked")),
                _bool(item.get("NSPrivacyCollectedDataTypeTracking")),
                _strings(item.get("NSPrivacyCollectedDataTypePurposes")),
            )
        )
    apis = []
    raw_apis = c.get("NSPrivacyAccessedAPITypes")
    for item in raw_apis if is_array(raw_apis) else ():
        if isinstance(item, Mapping) and (api := _str(item.get("NSPrivacyAccessedAPIType"))):
            apis.append(AccessedApi(api, _strings(item.get("NSPrivacyAccessedAPITypeReasons"))))
    return PrivacyManifest(
        location=m.path,
        bundle=where,
        bundle_name=name,
        own=own,
        tracking=_bool(c.get("NSPrivacyTracking")),
        tracking_domains=_strings(c.get("NSPrivacyTrackingDomains")),
        collected=tuple(collected),
        accessed_apis=tuple(apis),
    )


def _usage_descriptions(app: IosApp) -> tuple[Permission, ...]:
    """Usage-description keys with a text value, from the app's and its extensions'
    Info.plists ("NSCameraUsageDescription~ipad" counts as NSCameraUsageDescription)."""
    found: dict[tuple[str, str], None] = {}
    sources: list[tuple[str, Mapping[str, Any]]] = [("Info.plist", app.info)]
    sources += [(f"{b.path}/Info.plist", b.info) for b in app.bundles if b.info is not None]
    for location, info in sources:
        for key, value in info.items():
            base = str(key).split("~", 1)[0]
            if _USAGE_KEY.fullmatch(base) and isinstance(value, str) and value.strip():
                found[(base, location)] = None
    return tuple(Permission(name, None, location) for name, location in sorted(found))


def _settings(info: Mapping[str, Any]) -> tuple[MetaData, ...]:
    """The Info.plist's top-level plain values, where SDKs read settings from."""
    return tuple(
        MetaData(key, _text(value), "Info.plist")
        for key, value in _string_items(info)
        if isinstance(value, bool | int | float | str)
    )


_DOMAIN = re.compile(r"^([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z0-9-]{2,63}$")


def tracking_domains(values: Sequence[str]) -> list[str]:
    """The domain names in a privacy manifest's NSPrivacyTrackingDomains, lower case, without a
    scheme, path, port or trailing dot (manifests in the wild hold `https://consent.vendor.com`
    and several names in one string), at most MAX_CLUES, each once."""
    out: list[str] = []
    for value in values:
        for token in value.split():
            host = token.casefold().partition("://")[2] or token.casefold()
            host = host.split("/", 1)[0].split(":", 1)[0].rstrip(".")
            if len(host) <= 253 and _DOMAIN.match(host):
                out.append(host)
    return list(dict.fromkeys(out))[:MAX_CLUES]


def _clue_strings(value: object) -> list[str]:
    """Short, non-empty strings of a property-list array, at most MAX_CLUES."""
    items = [v.strip() for v in value if isinstance(v, str)] if is_array(value) else []
    return [v for v in items if v and len(v) <= MAX_VALUE][:MAX_CLUES]


def _dicts(value: object) -> list[Mapping[str, Any]]:
    return [v for v in value if isinstance(v, Mapping)] if is_array(value) else []


def plist_clues(info: Mapping[str, Any]) -> tuple[list[Signal], list[tuple[str, int]]]:
    """Configuration clues in the app's Info.plist, and how many of each kind. Values are
    not kept for setup keys (an app id or client token is the app maker's, not evidence)."""
    where = "Info.plist"
    keys = [k for k, _ in _string_items(info) if k and len(k) <= MAX_VALUE][:MAX_CLUES]
    signals = [Signal(SignalKind.PLIST_KEY, k, where) for k in keys]
    schemes: list[str] = []
    for url_type in _dicts(info.get("CFBundleURLTypes")):
        schemes += _clue_strings(url_type.get("CFBundleURLSchemes"))
    schemes = list(dict.fromkeys(schemes))[:MAX_CLUES]
    signals += [Signal(SignalKind.URL_SCHEME, v, f"{where} CFBundleURLTypes") for v in schemes]
    queries = list(dict.fromkeys(_clue_strings(info.get("LSApplicationQueriesSchemes"))))
    signals += [
        Signal(SignalKind.QUERY_SCHEME, v, f"{where} LSApplicationQueriesSchemes") for v in queries
    ]
    ids: list[str] = []
    for item in _dicts(info.get("SKAdNetworkItems"))[:MAX_CLUES]:
        value = item.get("SKAdNetworkIdentifier")
        if isinstance(value, str) and value.strip() and len(value) <= MAX_VALUE:
            ids.append(value.strip())
    ids = list(dict.fromkeys(ids))
    signals += [Signal(SignalKind.SKADNETWORK_ID, v, f"{where} SKAdNetworkItems") for v in ids]
    counts = [
        ("info_plist_keys", len(keys)),
        ("url_schemes", len(schemes)),
        ("query_schemes", len(queries)),
        ("skadnetwork_ids", len(ids)),
    ]
    return signals, counts


# --- putting it together ------------------------------------------------------------------------


def _extract(app: IosApp, files: AppFiles, kind: InputKind, path: Path) -> AppSignals:
    info = app.info
    bundle_id = _str(info.get("CFBundleIdentifier")) or "?"
    executable = _str(info.get("CFBundleExecutable"))
    app_root = _app_root(bundle_id)
    scan = _Scan()
    scan.own.add(bundle_id)
    if executable:
        scan.own.add(_module_name(executable))

    for bundle in app.bundles:
        own_bundle = bundle.kind != "framework"
        if bundle.kind == "framework":
            _framework(files, bundle, app_root, scan)
            own_bundle = PurePosixPath(bundle.path).stem in scan.own
        elif bundle.kind != "app":
            exe = _str((bundle.info or {}).get("CFBundleExecutable"))
            scan.own.add(_module_name(exe or PurePosixPath(bundle.path).stem))
        for binary in bundle.binaries:
            is_main = bundle.kind == "app" and binary.path == executable
            _binary(files, binary.path, binary.symbols, binary.error, is_main, scan)
        for m in bundle.manifests:
            manifest = _manifest(m, bundle, own_bundle)
            scan.manifests.append(manifest)
            if manifest.error:
                scan.unreadable.append(f"{m.path}: unreadable privacy manifest ({manifest.error})")
            # No separate PRIVACY_MANIFEST signal: the manifest is part of the bundle already
            # counted as a FRAMEWORK_BUNDLE, not independent evidence for the confidence level.
            # Its tracking domains are clues (CONFIG_KINDS): they name a vendor even when the
            # manifest is the app's own or sits in a bundle the registry does not know.
            scan.signals += [
                Signal(SignalKind.TRACKING_DOMAIN, d, m.path)
                for d in tracking_domains(manifest.tracking_domains)
            ]
    _dylib_bundles(files, scan)
    _resource_bundles(app, scan)
    clues, clue_counts = plist_clues(info)
    scan.signals += clues

    if executable and executable not in files.names:
        scan.unreadable.append(f"{executable}: the main executable named in Info.plist is missing")
    if scan.binaries == 0:
        scan.unreadable.append("No Mach-O binary found, so no code-level signals could be read.")
    if scan.class_names_dropped:
        scan.unreadable.append(TOTAL_CLASS_NAME_LIMIT)
    scan.notes.append(STATIC_NOTE)
    if any(b.path == "Frameworks/Flutter.framework" for b in app.bundles):
        scan.notes.append(FLUTTER_NOTE)
    if "main.jsbundle" in files.names:
        scan.notes.append(REACT_NATIVE_NOTE)

    objc = tuple(ObjcClass(n, loc, imported) for n, loc, imported in scan.objc)
    signals = tuple(dict.fromkeys(scan.signals))
    permissions = _usage_descriptions(app)
    identity = AppIdentity(
        platform=PLATFORM,
        app_id=bundle_id,
        version_name=_str(info.get("CFBundleShortVersionString")),
        version_code=_str(info.get("CFBundleVersion")),
        input_kind=kind,
        files=(path.name,),
    )
    stats = (
        ("binaries", scan.binaries),
        ("encrypted_binaries", scan.encrypted),
        ("frameworks", scan.frameworks),
        ("resource_bundles", len(app.resource_bundles)),
        ("privacy_manifests", len(scan.manifests)),
        ("objc_classes", sum(1 for c in objc if not c.imported)),
        ("objc_classes_imported", sum(1 for c in objc if c.imported)),
        ("linked_libraries", len(scan.linked)),
        ("usage_descriptions", len(permissions)),
        *clue_counts,
    )
    return AppSignals(
        identity=identity,
        signals=signals,
        permissions=permissions,
        meta_data=_settings(info),
        objc_classes=objc,
        privacy_manifests=tuple(scan.manifests),
        own_namespaces=tuple(sorted(scan.own)),
        unreadable=tuple(dict.fromkeys(scan.unreadable)),
        notes=tuple(dict.fromkeys(scan.notes)),
        stats=stats,
    )
