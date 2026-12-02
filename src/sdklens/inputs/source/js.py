"""JavaScript (React Native, Capacitor, Cordova): `package.json`, `package-lock.json` (lock
file versions 1, 2 and 3), `yarn.lock` (classic v1 and berry), `pnpm-lock.yaml` (versions 5, 6
and 9, the parts sdklens needs), and Cordova `config.xml` / `plugin.xml`.

XML is read with patterns, not an XML parser, so entity tricks in a hostile file cannot blow up
memory."""

from __future__ import annotations

import bisect
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sdklens.core.source import Dependency, Ecosystem, Scope
from sdklens.core.text import json_loads
from sdklens.inputs.source.gradle import parse_coordinate
from sdklens.inputs.source.lines import LineIndex, quoted_lines, yaml_keys
from sdklens.inputs.source.yamlish import loads


@dataclass
class PackageJson:
    name: str | None = None
    version: str | None = None
    runtime: dict[str, str] = field(default_factory=dict)
    dev: dict[str, str] = field(default_factory=dict)
    cordova_plugins: list[str] = field(default_factory=list)


def _strings(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(k): str(v) for k, v in value.items()}


def _json(text: str) -> Any:
    """json.loads, with too-deep nesting as a ValueError."""
    try:
        return json_loads(text)
    except RecursionError:
        raise ValueError("nested too deeply") from None


def _mapping(value: Any, what: str) -> dict[Any, Any]:
    """`value` when it is a mapping; {} when it is missing; a ValueError for anything else."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"`{what}` is not a mapping")
    return value


def read_package_json(text: str) -> PackageJson:
    data = _json(text)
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
    lines = quoted_lines(text)
    out = []
    for deps, scope in ((info.runtime, Scope.RUNTIME), (info.dev, Scope.DEV)):
        for name, spec in deps.items():
            out.append(
                Dependency(
                    Ecosystem.NPM,
                    name,
                    spec or None,
                    f"{path}:{lines.get(name, 0)}",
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
                    f"{path}:{lines.get(name, 0)}",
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
    data = _json(text)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    lines = quoted_lines(text)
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
                    lines.get(key, 0),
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
                        lines.get(name, 0),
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
        lines: dict[str, int] = {}
        for (indent, key), number in yaml_keys(text)[0].items():
            if indent == 0:
                for part in key.split(","):
                    lines.setdefault(part.strip(), number)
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
                    lines.get(first.strip(), 0),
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
            for k, v in _mapping(project.get(section), section).items()
        },
        dev={
            k: _pnpm_version(v) or ""
            for k, v in _mapping(project.get("devDependencies"), "devDependencies").items()
        },
    )
    root = root or direct
    lines = yaml_keys(text)[1]
    out = []
    seen: set[tuple[str, str]] = set()
    for key, entry in _mapping(data.get("packages"), "packages").items():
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
                lines.get(str(key), 0),
                "pnpm-lock.yaml",
                {"true": True, "false": False}.get(str(dev)),
                root,
            )
        )
    return out


# --- Cordova -------------------------------------------------------------------------------

# Tags are read one at a time: `<name` and the attributes up to the next `<` or `>`. The
# attribute part cannot run past the next tag, so a file of unclosed tags stays linear.
_TAG = re.compile(r"<(plugin|platform|framework|pod)\b([^<>]*+)")
_CLOSE_PLATFORM = "</platform>"
_ATTR = re.compile(r"(?<![\w-])([\w-]++)\s*+=\s*+(?:\"([^\"<>]*+)\"|'([^'<>]*+)')")


def _attrs(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for found in _ATTR.finditer(text):
        value = found.group(2) if found.group(2) is not None else found.group(3)
        out.setdefault(found.group(1), value or "")
    return out


def _strip_xml_comments(text: str) -> str:
    """The text with each `<!-- ... -->` replaced by its line breaks (offsets of the rest
    change, line numbers do not). An unclosed comment runs to the end of the file. Linear:
    each comment is found with one `find`."""
    parts: list[str] = []
    i = 0
    while True:
        start = text.find("<!--", i)
        if start < 0:
            parts.append(text[i:])
            break
        parts.append(text[i:start])
        end = text.find("-->", start + 4)
        end = len(text) if end < 0 else end + 3
        parts.append("\n" * text.count("\n", start, end))
        i = end
    return "".join(parts)


def _tags(text: str, name: str) -> list[tuple[int, dict[str, str]]]:
    return [(m.start(), _attrs(m.group(2))) for m in _TAG.finditer(text) if m.group(1) == name]


def parse_config_xml(text: str, path: str) -> list[Dependency]:
    """Cordova `config.xml`: `<plugin name="cordova-plugin-x" spec="^1.0" />`, which are npm
    packages."""
    text = _strip_xml_comments(text)
    lines = LineIndex(text)
    out = []
    for start, attrs in _tags(text, "plugin"):
        name = attrs.get("name")
        if not name:
            continue
        out.append(
            Dependency(
                Ecosystem.NPM,
                name,
                attrs.get("spec") or None,
                f"{path}:{lines.line(start)}",
                "config.xml plugin",
                Scope.RUNTIME,
                configuration="plugin",
                direct=True,
            )
        )
    return out


def plugin_id(text: str) -> str | None:
    """The `id` of a plugin.xml's root `<plugin>` element."""
    for _, attrs in _tags(_strip_xml_comments(text), "plugin"):
        if attrs.get("id"):
            return attrs["id"]
    return None


def _platform_sections(text: str) -> list[tuple[str, int, int]]:
    """(platform name, start, end) of each `<platform name="x">` section. A section ends at
    its `</platform>` or at the next `<platform`, whichever comes first, so sections never
    overlap and each byte is read once."""
    opens = [
        (m.end(), _attrs(m.group(2)).get("name", ""))
        for m in _TAG.finditer(text)
        if m.group(1) == "platform"
    ]
    closes: list[int] = []
    i = text.find(_CLOSE_PLATFORM)
    while i >= 0:
        closes.append(i)
        i = text.find(_CLOSE_PLATFORM, i + len(_CLOSE_PLATFORM))
    sections = []
    for k, (start, name) in enumerate(opens):
        end = len(text)
        if k + 1 < len(opens):
            end = opens[k + 1][0]
        nxt = bisect.bisect_left(closes, start)
        if nxt < len(closes):
            end = min(end, closes[nxt])
        sections.append((name, start, end))
    return sections


def parse_plugin_xml(text: str, path: str) -> list[Dependency]:
    """A Cordova plugin's `plugin.xml`: Android `<framework src="g:a:v" />` entries (Maven) and
    iOS `<pod name="X" spec="1.0" />` entries. Whether the plugin is installed is decided by the
    caller (from package.json and config.xml)."""
    text = _strip_xml_comments(text)
    lines = LineIndex(text)
    out = []
    for name, start, end in _platform_sections(text):
        for found in _TAG.finditer(text, start, end):
            tag, attrs = found.group(1), _attrs(found.group(2))
            if tag == "framework":
                parsed = parse_coordinate(attrs.get("src", ""))
                if name != "android" or parsed is None or attrs.get("custom") == "true":
                    continue
                out.append(
                    Dependency(
                        Ecosystem.MAVEN,
                        parsed[0],
                        parsed[1],
                        f"{path}:{lines.line(found.start())}",
                        "plugin.xml framework",
                        Scope.RUNTIME,
                        configuration="framework",
                        direct=True,
                        platform="android",
                    )
                )
            elif tag == "pod" and attrs.get("name"):
                out.append(
                    Dependency(
                        Ecosystem.POD,
                        attrs["name"],
                        attrs.get("spec") or None,
                        f"{path}:{lines.line(found.start())}",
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
