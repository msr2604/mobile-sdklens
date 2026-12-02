"""Capacitor and Cordova analyzers.

The files, as the Capacitor and Cordova command-line tools write them into the app:

- Capacitor: `capacitor.config.json`, the web app in `public/`, and on Android
  `capacitor.plugins.json`, a JSON list of `{"pkg": <npm name>, "classpath": <class>}`.
  Cordova plugins used through Capacitor are listed in `public/cordova_plugins.js`.
- Cordova: the web app in `www/` with `cordova.js` (whose PLATFORM_VERSION_BUILD_LABEL is the
  cordova-android or cordova-ios version) and `cordova_plugins.js`, which lists each plugin's
  modules with their `pluginId`, and ends with `module.exports.metadata`, the plugin ids and
  versions.

On Android these sit under `assets/`; on iOS at the top of the .app. A plugin list names the
packages exactly, so they are strong evidence (NPM_PACKAGE).
"""

from __future__ import annotations

import re

from sdklens.core import (
    AppFiles,
    AppSignals,
    FrameworkPackage,
    FrameworkSignals,
    Signal,
    SignalKind,
)
from sdklens.core.framework import NPM
from sdklens.core.text import json_loads

ROOTS = ("assets/", "")  # Android, iOS
MAX_FILE = 4 << 20  # plugin lists are a few KiB

_PLUGIN_ID = re.compile(r"\"pluginId\"\s*:\s*\"([^\"\\]{1,214})\"")
# The start of the metadata object; its end is found with one `find` (a pattern that scanned
# to the closing brace from every start was quadratic on a file of unclosed starts).
_METADATA = re.compile(r"module\.exports\.metadata\s*+=\s*+\{")
MAX_METADATA = 200_000  # characters of the metadata object read, at most
_PAIR = re.compile(r"\"([^\"\\]{1,214})\"\s*:\s*\"([^\"\\]{1,64})\"")
_CORDOVA_VERSION = re.compile(r"PLATFORM_VERSION_BUILD_LABEL\s*=\s*['\"]([\w.+-]{1,40})['\"]")


def _find(files: AppFiles, path: str) -> str | None:
    for root in ROOTS:
        if root + path in files.names:
            return root + path
    return None


def _text(files: AppFiles, name: str, unreadable: list[str]) -> str | None:
    data = files.read(name, MAX_FILE)
    if data is None:
        unreadable.append(f"{files.location(name)}: larger than {MAX_FILE >> 20} MiB; not read")
        return None
    return data.decode("utf-8", errors="replace")


def _cordova_plugins(
    files: AppFiles, name: str, unreadable: list[str]
) -> dict[str, tuple[str | None, Signal]]:
    """Plugin id -> (version, evidence) from a cordova_plugins.js."""
    text = _text(files, name, unreadable)
    if text is None:
        return {}
    where = files.location(name)
    versions: dict[str, str] = {}
    body = metadata(text)
    if body is not None:
        versions = dict(_PAIR.findall(body))
    ids = list(dict.fromkeys([*_PLUGIN_ID.findall(text), *versions]))
    return {
        plugin: (
            versions.get(plugin),
            Signal(
                SignalKind.NPM_PACKAGE,
                plugin,
                where,
                "Cordova plugin list"
                + (f", version {versions[plugin]}" if plugin in versions else ""),
                versions.get(plugin),
            ),
        )
        for plugin in ids
    }


def metadata(text: str) -> str | None:
    """The inside of the first `module.exports.metadata = {...}` object, when it closes within
    MAX_METADATA characters."""
    start = _METADATA.search(text)
    if start is None:
        return None
    end = text.find("}", start.end(), start.end() + MAX_METADATA + 1)
    return None if end < 0 else text[start.end() : end]


def _packages(found: dict[str, tuple[str | None, list[Signal]]]) -> tuple[FrameworkPackage, ...]:
    return tuple(
        FrameworkPackage(NPM, name, tuple(signals), version)
        for name, (version, signals) in sorted(found.items())
    )


class CapacitorAnalyzer:
    """Implements sdklens.core.FrameworkAnalyzer for Capacitor."""

    name = "capacitor"

    def detect(self, app: AppSignals, files: AppFiles) -> bool:
        return _find(files, "capacitor.config.json") is not None or (
            _find(files, "capacitor.plugins.json") is not None
        )

    def analyze(self, app: AppSignals, files: AppFiles) -> FrameworkSignals:
        unreadable: list[str] = []
        found: dict[str, tuple[str | None, list[Signal]]] = {}
        details: list[tuple[str, str]] = []
        config = _find(files, "capacitor.config.json")
        if config:
            details.append(("config", files.location(config)))
        plugins = _find(files, "capacitor.plugins.json")
        if plugins:
            for pkg, classpath in _capacitor_plugins(files, plugins, unreadable):
                detail = "Capacitor plugin list" + (f", class {classpath}" if classpath else "")
                signal = Signal(SignalKind.NPM_PACKAGE, pkg, files.location(plugins), detail)
                found.setdefault(pkg, (None, []))[1].append(signal)
        cordova = _find(files, "public/cordova_plugins.js")
        if cordova:
            for plugin, (version, signal) in _cordova_plugins(files, cordova, unreadable).items():
                entry = found.setdefault(plugin, (version, []))
                entry[1].append(signal)
        notes = []
        if plugins is None:
            notes.append(
                "Capacitor: no capacitor.plugins.json (iOS apps do not have one), so Capacitor "
                "plugins are not listed; Cordova plugins are, when the app uses any."
            )
        return FrameworkSignals(
            "capacitor",
            "Capacitor",
            details=tuple(details),
            packages=_packages(found),
            unreadable=tuple(unreadable),
            notes=tuple(notes),
        )


def _capacitor_plugins(
    files: AppFiles, name: str, unreadable: list[str]
) -> list[tuple[str, str | None]]:
    text = _text(files, name, unreadable)
    if text is None:
        return []
    try:
        value = json_loads(text)
    except ValueError as e:
        unreadable.append(f"{files.location(name)}: not valid JSON ({e})")
        return []
    out = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict):
            continue
        pkg, classpath = item.get("pkg"), item.get("classpath")
        if isinstance(pkg, str) and 0 < len(pkg) <= 214:
            out.append((pkg, classpath if isinstance(classpath, str) else None))
    return out


class CordovaAnalyzer:
    """Implements sdklens.core.FrameworkAnalyzer for Cordova (not Capacitor, which ships a
    cordova.js of its own for Cordova plugins)."""

    name = "cordova"

    def detect(self, app: AppSignals, files: AppFiles) -> bool:
        return _find(files, "www/cordova.js") is not None and (
            _find(files, "capacitor.config.json") is None
        )

    def analyze(self, app: AppSignals, files: AppFiles) -> FrameworkSignals:
        unreadable: list[str] = []
        version = None
        source = None
        cordova_js = _find(files, "www/cordova.js")
        if cordova_js:
            text = _text(files, cordova_js, unreadable)
            m = _CORDOVA_VERSION.search(text or "")
            if m:
                version, source = m.group(1), files.location(cordova_js)
        found: dict[str, tuple[str | None, list[Signal]]] = {}
        plugins = _find(files, "www/cordova_plugins.js")
        if plugins:
            for plugin, (plugin_version, signal) in _cordova_plugins(
                files, plugins, unreadable
            ).items():
                found[plugin] = (plugin_version, [signal])
        details = (("platform_version_from", "cordova.js PLATFORM_VERSION_BUILD_LABEL"),)
        return FrameworkSignals(
            "cordova",
            "Cordova",
            version=version,
            version_source=source,
            details=details if version else (),
            packages=_packages(found),
            unreadable=tuple(unreadable),
        )
