"""JavaScript (React Native, Capacitor, Cordova): `package.json`, `package-lock.json` (lock
file versions 1, 2 and 3), `yarn.lock` (classic v1 and berry), `pnpm-lock.yaml` (versions 5, 6
and 9, the parts sdklens needs), and Cordova `config.xml` / `plugin.xml`.

XML is read with patterns, not an XML parser, so entity tricks in a hostile file cannot blow up
memory."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sdklens.core.source import Dependency, Ecosystem, Scope
from sdklens.inputs.source.gradle import parse_coordinate
from sdklens.inputs.source.yamlish import loads


@dataclass
class PackageJson:
    name: str | None = None
    version: str | None = None
    runtime: dict[str, str] = field(default_factory=dict)
    dev: dict[str, str] = field(default_factory=dict)
    cordova_plugins: list[str] = field(default_factory=list)


def _line(lines: list[str], needle: str) -> int:
    for number, line in enumerate(lines, 1):
        if needle in line:
            return number
    return 0


def quoted(name: str) -> str:
    return '"' + name + '"'


def _strings(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(k): str(v) for k, v in value.items()}


def read_package_json(text: str) -> PackageJson:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    info = PackageJson()
    info.name = data.get("name") if isinstance(data.get("name"), str) else None
    info.version = data.get("version") if isinstance(data.get("version"), str) else None
    for key in ("dependencies", "optionalDependencies"):
        info.runtime.update(_strings(data.get(key)))
    info.dev.update(_strings(data.get("devDependencies")))
    cordova = data.get("cordova")
    if isinstance(cordova, dict) and isinstance(cordova.get("plugins"), dict):
        info.cordova_plugins = [str(p) for p in cordova["plugins"]]
    return info


def package_json_dependencies(info: PackageJson, text: str, path: str) -> list[Dependency]:
    lines = text.splitlines()
    out = []
    for deps, scope in ((info.runtime, Scope.RUNTIME), (info.dev, Scope.DEV)):
        for name, spec in deps.items():
            out.append(
                Dependency(
                    Ecosystem.NPM,
                    name,
                    spec or None,
                    f"{path}:{_line(lines, quoted(name))}",
                    "package.json",
                    scope,
                    configuration="devDependencies" if scope is Scope.DEV else "dependencies",
                    direct=True,
                )
            )
    for name in info.cordova_plugins:
        if name not in info.runtime and name not in info.dev:
            out.append(
                Dependency(
                    Ecosystem.NPM,
                    name,
                    None,
                    f"{path}:{_line(lines, quoted(name))}",
                    "package.json cordova plugins",
                    Scope.RUNTIME,
                    configuration="cordova.plugins",
                    direct=True,
                )
            )
    return out


def _lock_dep(
    name: str,
    version: str | None,
    path: str,
    line: int,
    how: str,
    dev: bool | None,
    root: PackageJson | None,
) -> Dependency:
    direct = root is not None and (name in root.runtime or name in root.dev)
    if dev is None and root is not None and name in root.dev and name not in root.runtime:
        dev = True
    if dev:
        scope = Scope.DEV
    elif direct:
        scope = Scope.RUNTIME
    else:
        scope = Scope.TRANSITIVE
    return Dependency(
        Ecosystem.NPM,
        name,
        version,
        f"{path}:{line}" if line else path,
        how,
        scope,
        locked=True,
        direct=direct if root is not None else None,
    )


def parse_package_lock(text: str, path: str, root: PackageJson | None) -> list[Dependency]:
    """npm `package-lock.json` / `npm-shrinkwrap.json`. Raises ValueError when unreadable."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    lines = text.splitlines()
    out: list[Dependency] = []
    seen: set[tuple[str, str | None]] = set()
    packages = data.get("packages")
    if isinstance(packages, dict):  # lock file versions 2 and 3
        top = packages.get("")
        if root is None and isinstance(top, dict):
            root = PackageJson(
                runtime=_strings(top.get("dependencies")),
                dev=_strings(top.get("devDependencies")),
            )
        for key, entry in packages.items():
            if not key or "node_modules/" not in key or not isinstance(entry, dict):
                continue
            if entry.get("link"):
                continue
            name = str(entry.get("name") or key.rsplit("node_modules/", 1)[-1])
            version = entry.get("version")
            version = str(version) if version else None
            if (name, version) in seen:
                continue
            seen.add((name, version))
            out.append(
                _lock_dep(
                    name,
                    version,
                    path,
                    _line(lines, f'"{key}"'),
                    "package-lock.json",
                    bool(entry.get("dev")),
                    root,
                )
            )
        return out
    deps = data.get("dependencies")
    if not isinstance(deps, dict):
        raise ValueError("no packages or dependencies section")

    def visit(tree: dict[str, Any]) -> None:  # lock file version 1: nested dependencies
        for name, entry in tree.items():
            if not isinstance(entry, dict):
                continue
            version = str(entry["version"]) if entry.get("version") else None
            if (name, version) not in seen:
                seen.add((name, version))
                out.append(
                    _lock_dep(
                        name,
                        version,
                        path,
                        _line(lines, f'"{name}"'),
                        "package-lock.json",
                        bool(entry.get("dev")),
                        root,
                    )
                )
            if isinstance(entry.get("dependencies"), dict):
                visit(entry["dependencies"])

    visit(deps)
    return out


def _spec_name(spec: str) -> str:
    """`@scope/pkg@^1.0.0` -> `@scope/pkg`; `pkg@npm:^1` -> `pkg`."""
    spec = spec.strip().strip('"')
    at = spec.find("@", 1)
    return spec if at < 0 else spec[:at]


def parse_yarn_lock(text: str, path: str, root: PackageJson | None) -> list[Dependency]:
    """Classic (v1) and berry (v2+, YAML) yarn.lock. Raises ValueError when unreadable."""
    out: list[Dependency] = []
    if "__metadata:" in text:
        data = loads(text)
        if not isinstance(data, dict):
            raise ValueError("not a YAML mapping")
        lines = text.splitlines()
        for key, entry in data.items():
            if key == "__metadata" or not isinstance(entry, dict):
                continue
            first = key.split(",")[0]
            if "@workspace:" in first or "@link:" in first:
                continue
            name = _spec_name(first)
            version = entry.get("version")
            out.append(
                _lock_dep(
                    name,
                    str(version) if version else None,
                    path,
                    _line(lines, first),
                    "yarn.lock",
                    None,
                    root,
                )
            )
        return out
    current: tuple[str, int] | None = None
    seen: set[tuple[str, str]] = set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        if not line[0].isspace() and line.rstrip().endswith(":"):
            current = (_spec_name(line.rstrip()[:-1].split(",")[0]), number)
            continue
        stripped = line.strip()
        if current and line.startswith("  ") and not line.startswith("    "):
            match = re.match(r'^version:?\s+"?([^"\s]+)"?', stripped)
            if match:
                name, at = current
                if (name, match.group(1)) not in seen:
                    seen.add((name, match.group(1)))
                    out.append(_lock_dep(name, match.group(1), path, at, "yarn.lock", None, root))
                current = None
    return out


_PNPM_KEY = re.compile(r"^/?(?P<name>@?[^@/(]+(?:/[^@/(]+)?)[@/](?P<version>[^(/]+)")


def _pnpm_version(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("version")
    if not isinstance(value, str):
        return None
    return value.split("(", 1)[0] or None


def parse_pnpm_lock(text: str, path: str, root: PackageJson | None) -> list[Dependency]:
    """pnpm-lock.yaml: direct dependencies (`importers` in v6+/v9, or top-level `dependencies`
    and `devDependencies` in v5) and every package under `packages`. Raises ValueError when
    unreadable."""
    data = loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a YAML mapping")
    importers = data.get("importers")
    project = importers.get(".") if isinstance(importers, dict) else data
    project = project if isinstance(project, dict) else {}
    direct = PackageJson(
        runtime={
            k: _pnpm_version(v) or ""
            for section in ("dependencies", "optionalDependencies")
            for k, v in (project.get(section) or {}).items()
        },
        dev={k: _pnpm_version(v) or "" for k, v in (project.get("devDependencies") or {}).items()},
    )
    root = root or direct
    lines = text.splitlines()
    out = []
    seen: set[tuple[str, str]] = set()
    for key, entry in (data.get("packages") or {}).items():
        match = _PNPM_KEY.match(str(key).strip("'\""))
        if match is None:
            continue
        name, version = match["name"], match["version"]
        if (name, version) in seen:
            continue
        seen.add((name, version))
        dev = entry.get("dev") if isinstance(entry, dict) else None
        out.append(
            _lock_dep(
                name,
                version,
                path,
                _line(lines, str(key)),
                "pnpm-lock.yaml",
                {"true": True, "false": False}.get(str(dev)),
                root,
            )
        )
    return out


# --- Cordova -------------------------------------------------------------------------------

_PLUGIN = re.compile(
    r"<plugin\b[^>]*?\bname\s*=\s*\"([^\"]+)\"(?:[^>]*?\bspec\s*=\s*\"([^\"]*)\")?"
)
_PLATFORM = re.compile(r"<platform\b[^>]*\bname\s*=\s*\"(\w+)\"[^>]*>(.*?)</platform>", re.S)
_FRAMEWORK = re.compile(r"<framework\b([^>]*)/?>")
_POD = re.compile(r"<pod\b[^>]*\bname\s*=\s*\"([^\"]+)\"(?:[^>]*\bspec\s*=\s*\"([^\"]*)\")?")
_ATTR = re.compile(r"(\w+)\s*=\s*\"([^\"]*)\"")


def _strip_xml_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


def parse_config_xml(text: str, path: str) -> list[Dependency]:
    """Cordova `config.xml`: `<plugin name="cordova-plugin-x" spec="^1.0" />`, which are npm
    packages."""
    text = _strip_xml_comments(text)
    out = []
    for match in _PLUGIN.finditer(text):
        out.append(
            Dependency(
                Ecosystem.NPM,
                match.group(1),
                match.group(2) or None,
                f"{path}:{text.count(chr(10), 0, match.start()) + 1}",
                "config.xml plugin",
                Scope.RUNTIME,
                configuration="plugin",
                direct=True,
            )
        )
    return out


def plugin_id(text: str) -> str | None:
    """The `id` of a plugin.xml's root `<plugin>` element."""
    match = re.search(r"<plugin\b[^>]*?\bid\s*=\s*[\"']([^\"']+)[\"']", _strip_xml_comments(text))
    return match.group(1) if match else None


def parse_plugin_xml(text: str, path: str) -> list[Dependency]:
    """A Cordova plugin's `plugin.xml`: Android `<framework src="g:a:v" />` entries (Maven) and
    iOS `<pod name="X" spec="1.0" />` entries. Whether the plugin is installed is decided by the
    caller (from package.json and config.xml)."""
    text = _strip_xml_comments(text)
    out = []
    for platform in _PLATFORM.finditer(text):
        name, body = platform.group(1), platform.group(2)
        offset = platform.start(2)
        for framework in _FRAMEWORK.finditer(body):
            attrs = dict(_ATTR.findall(framework.group(1)))
            parsed = parse_coordinate(attrs.get("src", ""))
            if name != "android" or parsed is None or attrs.get("custom") == "true":
                continue
            line = text.count("\n", 0, offset + framework.start()) + 1
            out.append(
                Dependency(
                    Ecosystem.MAVEN,
                    parsed[0],
                    parsed[1],
                    f"{path}:{line}",
                    "plugin.xml framework",
                    Scope.RUNTIME,
                    configuration="framework",
                    direct=True,
                    platform="android",
                )
            )
        for pod in _POD.finditer(body):
            line = text.count("\n", 0, offset + pod.start()) + 1
            out.append(
                Dependency(
                    Ecosystem.POD,
                    pod.group(1),
                    pod.group(2) or None,
                    f"{path}:{line}",
                    "plugin.xml pod",
                    Scope.RUNTIME,
                    configuration="pod",
                    direct=True,
                    platform="ios",
                )
            )
    return out


def names(deps: Iterable[Dependency]) -> set[str]:
    return {d.name for d in deps}
