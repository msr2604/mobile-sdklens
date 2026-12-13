"""The React Native analyzer: finds the JavaScript bundle, tells plain JavaScript from Hermes
bytecode, and lists the npm packages its text names (see names.py for how, and how sure)."""

from __future__ import annotations

import re

from sdklens.core import (
    NPM,
    AppFiles,
    AppSignals,
    FrameworkPackage,
    FrameworkSignals,
    PackageRole,
    Signal,
    SignalKind,
)
from sdklens.frameworks.react_native.hermes import (
    HermesError,
    UnsupportedHermesVersion,
    is_hermes,
    read_strings,
)
from sdklens.frameworks.react_native.names import Names, is_framework

ID = "react_native"
NAME = "React Native"
BUNDLES = ("assets/index.android.bundle", "main.jsbundle")
NATIVE_PREFIX = "com.facebook.react"  # React Native's Android code
IOS_CLASSES = ("RCTBridge", "RCTRootView")
MAX_PLAIN_BUNDLE = 64 << 20  # plain JavaScript read at once, at most

# ReactNativeVersion.js, as Metro writes it in plain bundles of older React Native versions.
_RN_VERSION = re.compile(
    r"version=\{major:(\d+),minor:(\d+),patch:(\d+)(?:,prerelease:(?:null|\"([\w.-]{1,40})\"))?\}"
)

WEAK_NOTE = (
    "React Native: npm package names found only inside other strings of the bundle (error "
    "messages, mostly) are weak evidence; check them before relying on them. Release bundles "
    "drop most module paths, so packages can also be missed."
)
NONE_NOTE = (
    "React Native: no npm package names visible in {bundle}. Release bundles drop module paths, "
    "so this does not mean the app has no npm packages."
)


class ReactNativeAnalyzer:
    """Implements sdklens.core.FrameworkAnalyzer for React Native."""

    name = ID

    def detect(self, app: AppSignals, files: AppFiles) -> bool:
        if any(b in files.names for b in BUNDLES):
            return True
        native = any(
            p.name == NATIVE_PREFIX or p.name.startswith(NATIVE_PREFIX + ".") for p in app.packages
        )
        return native or any(c.name in IOS_CLASSES for c in app.objc_classes)

    def analyze(self, app: AppSignals, files: AppFiles) -> FrameworkSignals:
        bundle = next((b for b in BUNDLES if b in files.names), None)
        if bundle is None:
            return FrameworkSignals(
                ID,
                NAME,
                details=(("bundle", "not found"),),
                notes=(
                    "React Native code found, but no JavaScript bundle at the usual path "
                    f"({' or '.join(BUNDLES)}); it may be downloaded at run time.",
                ),
            )
        return _analyze_bundle(files, bundle)


def _analyze_bundle(files: AppFiles, bundle: str) -> FrameworkSignals:
    where = files.location(bundle)
    size = files.size(bundle)
    details: list[tuple[str, str]] = [("bundle", where)]
    names = Names()
    version: str | None = None
    unreadable: list[str] = []
    with files.open(bundle) as f:
        head = f.read(16)
    if is_hermes(head):
        details.append(("bundle_format", "hermes"))
        details.append(("hermes_bytecode_version", str(int.from_bytes(head[8:12], "little"))))
        try:
            with files.open(bundle) as f:
                table = read_strings(f, size)
        except UnsupportedHermesVersion as e:
            unreadable.append(f"{where}: unreadable: {e}; its strings were not read")
        except HermesError as e:
            unreadable.append(f"{where}: Hermes string table unreadable ({e})")
        else:
            details.append(("strings", str(len(table.strings))))
            names.add_all(table.strings)
    else:
        details.append(("bundle_format", "plain_js"))
        data = files.read(bundle, MAX_PLAIN_BUNDLE)
        if data is None:
            unreadable.append(
                f"{where}: larger than {MAX_PLAIN_BUNDLE >> 20} MiB; not read for package names"
            )
        else:
            text = data.decode("latin-1")
            del data
            m = _RN_VERSION.search(text)
            if m:
                version = ".".join(m.group(i) for i in (1, 2, 3))
                version += f"-{m.group(4)}" if m.group(4) else ""
            names.add_all([text])
    packages = _packages(names, where)
    notes = []
    if not packages and not unreadable:
        notes.append(NONE_NOTE.format(bundle=where))
    elif names.texts:
        notes.append(WEAK_NOTE)
    return FrameworkSignals(
        ID,
        NAME,
        version=version,
        version_source=where if version else None,
        details=tuple(details),
        packages=packages,
        unreadable=tuple(unreadable),
        notes=tuple(notes),
    )


def _packages(names: Names, where: str) -> tuple[FrameworkPackage, ...]:
    out = []
    for name, excerpt in sorted(names.paths.items()):
        signal = Signal(SignalKind.NPM_PACKAGE, name, where, f"module path: {excerpt}")
        role = PackageRole.FRAMEWORK if is_framework(name) else PackageRole.DEPENDENCY
        out.append(FrameworkPackage(NPM, name, (signal,), role=role))
    for name, excerpt in sorted(names.texts.items()):
        signal = Signal(SignalKind.STRING, name, where, f"named in a string: {excerpt}")
        role = PackageRole.FRAMEWORK if is_framework(name) else PackageRole.DEPENDENCY
        out.append(FrameworkPackage(NPM, name, (signal,), role=role))
    return tuple(out)
