"""Flutter / Dart: `pubspec.lock` (every package, direct or transitive, with the version pub
chose) and `pubspec.yaml` (what the app asks for; used to name direct dependencies, and as the
fallback when there is no lock file)."""

from __future__ import annotations

import re
from typing import Any

from sdklens.core.source import Dependency, Ecosystem, Scope
from sdklens.inputs.source.yamlish import loads

_LOCK_SCOPES = {
    "direct main": Scope.RUNTIME,
    "direct overridden": Scope.RUNTIME,
    "transitive": Scope.TRANSITIVE,
    "direct dev": Scope.DEV,
}


def _line(lines: list[str], name: str) -> int:
    pattern = re.compile(rf"^\s{{2}}{re.escape(name)}:(?:\s|$)")
    for number, line in enumerate(lines, 1):
        if pattern.match(line):
            return number
    return 0


def parse_pubspec_lock(text: str, path: str) -> list[Dependency]:
    """Raises ValueError on an unreadable file. Packages from the Flutter SDK are skipped."""
    data = loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("packages"), dict):
        raise ValueError("no packages section")
    lines = text.splitlines()
    out = []
    for name, entry in data["packages"].items():
        if not isinstance(entry, dict) or entry.get("source") == "sdk":
            continue
        kind = str(entry.get("dependency") or "transitive")
        scope = _LOCK_SCOPES.get(kind, Scope.TRANSITIVE)
        version = entry.get("version")
        out.append(
            Dependency(
                Ecosystem.PUB,
                name,
                str(version) if version else None,
                f"{path}:{_line(lines, name)}",
                "pubspec.lock",
                scope,
                locked=True,
                configuration=kind,
                direct=kind.startswith("direct"),
            )
        )
    return out


def _requirement(value: Any) -> tuple[str | None, bool]:
    """(version, is_sdk) for a pubspec.yaml dependency value."""
    if isinstance(value, str):
        return value, False
    if isinstance(value, dict):
        if "sdk" in value:
            return None, True
        version = value.get("version")
        return (str(version) if version else None), False
    return None, False


def parse_pubspec_yaml(text: str, path: str) -> tuple[list[Dependency], str | None, str | None]:
    """(dependencies, package name, version name). Raises ValueError on an unreadable file."""
    data = loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a YAML mapping")
    lines = text.splitlines()
    out = []
    for section, scope in (("dependencies", Scope.RUNTIME), ("dev_dependencies", Scope.DEV)):
        entries = data.get(section)
        if not isinstance(entries, dict):
            continue
        for name, value in entries.items():
            version, is_sdk = _requirement(value)
            if is_sdk:
                continue
            out.append(
                Dependency(
                    Ecosystem.PUB,
                    name,
                    version,
                    f"{path}:{_line(lines, name)}",
                    "pubspec.yaml",
                    scope,
                    configuration=section,
                    direct=True,
                )
            )
    name = data.get("name")
    version = data.get("version")
    version_name = str(version).split("+", 1)[0] if isinstance(version, str) else None
    return out, (name if isinstance(name, str) else None), version_name
