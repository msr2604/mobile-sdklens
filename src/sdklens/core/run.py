"""The run manifest: what produced a scan result, so a report can be traced back to its tool,
data and inputs, and re-run.

Every ScanResult carries a `RunInfo` (JSON `run`): the sdklens, Python and readytoship
versions; the registry used (path, version and content hash); the config file used, if any,
with its hash; each input file with its size and SHA-256; when the scan started, how long it
took and its peak memory; and whether the scan read everything (`status`), so "no SDK found"
can be told apart from "parts of the app could not be read".
"""

from __future__ import annotations

import hashlib
import os
import platform
import stat
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

HASH_CHUNK = 1 << 20

# RunInfo.status
COMPLETE = "complete"  # every part of the input was read
INCOMPLETE = "incomplete"  # some parts could not be read (see `unreadable`)


@dataclass(frozen=True, slots=True)
class InputFile:
    """One scanned path. Folders (a .app, a project's source) have no hash of their own."""

    name: str  # the file or folder name, never a full path
    kind: str  # "file" or "folder"
    size: int | None  # bytes, for a file
    sha256: str | None  # for a file


@dataclass(frozen=True, slots=True)
class RunInfo:
    sdklens_version: str
    python_version: str
    platform: str  # operating system and machine
    readytoship_version: str | None
    registry_path: str | None  # as given, or the default registry's folder name
    registry_version: str | None  # the registry's release, when it states one
    registry_content_hash: str | None  # SHA-256 over the registry's files
    registry_sdks: int
    config_path: str | None  # the config file used, if any
    config_sha256: str | None
    inputs: tuple[InputFile, ...]
    started_at: str  # UTC, ISO 8601
    duration_seconds: float
    peak_rss_bytes: int | None  # the process's peak resident memory, where the OS says
    status: str  # COMPLETE or INCOMPLETE
    findings: int  # SDKs found (before --min-confidence)
    unreadable: int  # parts that could not be read


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    """The SHA-256 of a regular file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def input_file(path: Path) -> InputFile:
    """A scanned path, hashed when it is a regular file."""
    try:
        info = os.stat(path)
    except OSError:
        return InputFile(path.name, "missing", None, None)
    if stat.S_ISDIR(info.st_mode):
        return InputFile(path.name, "folder", None, None)
    if not stat.S_ISREG(info.st_mode):
        return InputFile(path.name, "other", None, None)
    try:
        digest = sha256_file(path)
    except OSError:
        digest = None
    return InputFile(path.name, "file", info.st_size, digest)


def tree_hash(root: Path, pattern: str = "**/*.toml") -> str | None:
    """A SHA-256 over the files under `root` that match `pattern`, by path and content, in
    sorted order: the same files give the same hash on every machine."""
    try:
        files = sorted(p for p in root.glob(pattern) if p.is_file() and not p.is_symlink())
    except OSError:
        return None
    digest = hashlib.sha256()
    for path in files:
        rel = path.relative_to(root).as_posix().encode()
        digest.update(len(rel).to_bytes(4, "big") + rel)
        try:
            digest.update(bytes.fromhex(sha256_file(path)))
        except OSError:
            return None
    return digest.hexdigest()


def package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def peak_rss() -> int | None:
    """Peak resident memory of this process in bytes (None where the OS does not say)."""
    try:
        import resource
    except ImportError:  # Windows
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else peak * 1024)  # Linux reports KiB


def host() -> str:
    return f"{platform.system()} {platform.machine()}".strip()


def python_version() -> str:
    return platform.python_version()
