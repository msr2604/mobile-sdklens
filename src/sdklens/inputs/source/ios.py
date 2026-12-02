"""iOS: CocoaPods `Podfile.lock`, Swift Package Manager `Package.resolved` (versions 1, 2 and 3)
and Carthage `Cartfile.resolved`."""

from __future__ import annotations

import json
import re
from typing import Any

from sdklens.core.source import Dependency, Ecosystem, Scope
from sdklens.inputs.source.yamlish import loads

_POD = re.compile(r"^(?P<name>[^\s(]+)(?:\s+\((?P<version>[^)]*)\))?")


def _pod_name(entry: str) -> tuple[str, str | None] | None:
    match = _POD.match(entry.strip().strip('"'))
    if match is None:
        return None
    version = match["version"]
    if version and not re.match(r"^[\d]", version):
        version = None  # a requirement or a source (`from ...`), not a version
    return match["name"], version


def _line(lines: list[str], text: str) -> int:
    for number, line in enumerate(lines, 1):
        if text in line:
            return number
    return 0


def parse_podfile_lock(text: str, path: str) -> list[Dependency]:
    """PODS (every pod and its version, subspecs included), DEPENDENCIES (what the Podfile asks
    for: direct) and SPEC REPOS. Raises ValueError on an unreadable file."""
    data = loads(text)
    if not isinstance(data, dict) or "PODS" not in data:
        raise ValueError("no PODS section")
    direct: set[str] = set()
    for entry in data.get("DEPENDENCIES") or []:
        parsed = _pod_name(entry if isinstance(entry, str) else "")
        if parsed:
            direct.add(parsed[0].split("/", 1)[0])
    lines = text.splitlines()
    out: list[Dependency] = []
    seen: set[str] = set()
    for entry in data.get("PODS") or []:
        label = next(iter(entry)) if isinstance(entry, dict) and entry else entry
        if not isinstance(label, str):
            continue
        parsed = _pod_name(label)
        if parsed is None:
            continue
        name, version = parsed
        if name in seen:
            continue
        seen.add(name)
        root = name.split("/", 1)[0]
        out.append(
            Dependency(
                Ecosystem.POD,
                name,
                version,
                f"{path}:{_line(lines, f'- {name} (') or _line(lines, name)}",
                "Podfile.lock",
                Scope.RUNTIME if root in direct else Scope.TRANSITIVE,
                locked=True,
                direct=root in direct,
                platform="ios",
            )
        )
    return out


def _identity(location: str) -> str:
    """The Swift package identity: the last path part of its URL, without .git, lower case."""
    return location.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").lower()


def parse_package_resolved(text: str, path: str) -> list[Dependency]:
    """Version 1 (`object.pins[].package/repositoryURL`) and versions 2 and 3
    (`pins[].identity/location`). Raises ValueError on an unreadable file."""
    data: Any = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    version = data.get("version")
    if version == 1:
        pins = (data.get("object") or {}).get("pins") or []
    elif version in (2, 3):
        pins = data.get("pins") or []
    else:
        raise ValueError(f"unknown Package.resolved version {version!r}")
    lines = text.splitlines()
    out = []
    for pin in pins:
        if not isinstance(pin, dict):
            continue
        location = str(pin.get("location") or pin.get("repositoryURL") or "")
        identity = str(pin.get("identity") or "") or _identity(location)
        if not identity:
            continue
        state = pin.get("state") or {}
        pinned = state.get("version") if isinstance(state, dict) else None
        out.append(
            Dependency(
                Ecosystem.SPM,
                identity.lower(),
                str(pinned) if pinned else None,
                f"{path}:{_line(lines, location) if location else 0}",
                "Package.resolved",
                Scope.TRANSITIVE,
                locked=True,
                platform="ios",
            )
        )
    return out


_CARTHAGE = re.compile(r'^(github|git|binary)\s+"([^"]+)"\s+"([^"]+)"')


def parse_cartfile_resolved(text: str, path: str) -> list[Dependency]:
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        match = _CARTHAGE.match(line.strip())
        if match is None:
            continue
        kind, source, version = match.groups()
        name = source if kind == "github" else source.rstrip("/").rsplit("/", 1)[-1]
        name = name.removesuffix(".git").removesuffix(".json")
        out.append(
            Dependency(
                Ecosystem.CARTHAGE,
                name,
                version.removeprefix("v") if re.match(r"v\d", version) else version,
                f"{path}:{number}",
                "Cartfile.resolved",
                Scope.TRANSITIVE,
                locked=True,
                platform="ios",
            )
        )
    return out
