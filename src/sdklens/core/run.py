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
    """One scanned path. A folder (a split-APK set, a .app, a project's source) gets a tree
    hash (`folder_hash`) when it is small enough to hash."""

    name: str  # the file or folder name, never a full path
    kind: str  # "file" or "folder"
    size: int | None  # bytes: the file, or every file in the folder
    sha256: str | None  # the file's SHA-256, or the folder's tree hash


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
        size, digest = folder_hash(path)
        return InputFile(path.name, "folder", size, digest)
    if not stat.S_ISREG(info.st_mode):
        return InputFile(path.name, "other", None, None)
    try:
        digest = sha256_file(path)
    except OSError:
        digest = None
    return InputFile(path.name, "file", info.st_size, digest)


# A folder is hashed only up to these, so a large source tree does not slow every scan.
MAX_HASHED_FILES = 20_000
MAX_HASHED_BYTES = 1 << 30


def folder_hash(root: Path) -> tuple[int | None, str | None]:
    """The total size and a SHA-256 over every regular file under `root`: each file's path
    relative to `root` and its own SHA-256, in sorted path order, so the same files give the
    same hash on every machine. Symbolic links are not followed. (None, None) when the folder
    holds more than MAX_HASHED_FILES files or MAX_HASHED_BYTES bytes, or cannot be read."""
    files: list[tuple[str, Path]] = []
    total = 0
    try:
        for folder, dirs, names in os.walk(root, onerror=_raise):
            dirs.sort()
            for name in names:
                path = Path(folder) / name
                info = os.lstat(path)
                if not stat.S_ISREG(info.st_mode):
                    continue
                total += info.st_size
                files.append((path.relative_to(root).as_posix(), path))
                if len(files) > MAX_HASHED_FILES or total > MAX_HASHED_BYTES:
                    return None, None
        digest = hashlib.sha256()
        for rel, path in sorted(files):
            raw = rel.encode("utf-8", "surrogateescape")
            digest.update(len(raw).to_bytes(4, "big") + raw)
            digest.update(bytes.fromhex(sha256_file(path)))
    except OSError:
        return None, None
    return total, digest.hexdigest()


def _raise(error: OSError) -> None:
    raise error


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
