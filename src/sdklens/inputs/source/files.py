"""Finding a project's dependency files and source files, with size caps. Nothing is run."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

# Folders never read: installed packages, build output, caches, version control.
SKIP_DIRS = frozenset(
    {
        "node_modules",
        "build",
        "Pods",
        ".gradle",
        ".git",
        ".hg",
        ".svn",
        ".dart_tool",
        ".pub-cache",
        ".idea",
        ".vscode",
        "DerivedData",
        ".build",
        "Carthage",
        ".cxx",
        ".expo",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        "dist",
    }
)

DEPENDENCY_FILES = frozenset(
    {
        "gradle.lockfile",
        "buildscript-gradle.lockfile",
        "settings-gradle.lockfile",
        "build.gradle",
        "build.gradle.kts",
        "gradle.properties",
        "Podfile.lock",
        "Package.resolved",
        "Cartfile.resolved",
        "pubspec.lock",
        "pubspec.yaml",
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "package.json",
        "config.xml",
        "plugin.xml",
    }
)
CODE_SUFFIXES = frozenset(
    {".kt", ".java", ".swift", ".m", ".mm", ".dart", ".js", ".jsx", ".ts", ".tsx"}
)
VENDORED_SUFFIXES = frozenset({".aar", ".jar", ".xcframework", ".framework"})

MAX_DEPTH = 12  # folder levels below the project folder
MAX_ENTRIES = 200_000  # files and folders looked at in all
MAX_CODE_FILES = 20_000
MAX_DEPENDENCY_FILE = 64 * 1024 * 1024  # lock files can be large (package-lock.json)
MAX_BUILD_FILE = 4 * 1024 * 1024  # build files, manifests, catalogs
MAX_CODE_FILE = 1024 * 1024

LOCK_NAMES = frozenset(
    {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "Podfile.lock"}
)


class FileTooLarge(Exception):
    pass


@dataclass
class ProjectFiles:
    """What a walk of the project folder found. Paths are relative to the project folder."""

    root: Path
    dependency: list[Path] = field(default_factory=list)
    catalogs: list[Path] = field(default_factory=list)  # gradle/*.versions.toml
    legacy_locks: list[Path] = field(default_factory=list)  # gradle/dependency-locks/*.lockfile
    code: list[Path] = field(default_factory=list)
    vendored: list[str] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)  # why the walk stopped early, if it did


def walk(root: Path, want_code: bool = True) -> ProjectFiles:
    found = ProjectFiles(root)
    seen = 0
    code_capped = False
    for current, dirs, files in os.walk(root, followlinks=False):
        here = Path(current)
        rel_dir = here.relative_to(root)
        depth = len(rel_dir.parts)
        kept = []
        for name in sorted(dirs):
            if name in SKIP_DIRS:
                continue
            suffix = Path(name).suffix
            if suffix in VENDORED_SUFFIXES:
                found.vendored.append((rel_dir / name).as_posix())
                continue
            if depth + 1 <= MAX_DEPTH and not (here / name).is_symlink():
                kept.append(name)
        dirs[:] = kept
        seen += len(files) + len(dirs)
        if seen > MAX_ENTRIES:
            found.truncated.append(
                f"the project has more than {MAX_ENTRIES} files; the rest were not read"
            )
            break
        for name in sorted(files):
            rel = rel_dir / name
            path = here / name
            if not is_regular(path):
                continue  # symbolic links, named pipes, devices and sockets are never read
            suffix = path.suffix
            if name in DEPENDENCY_FILES:
                found.dependency.append(rel)
            elif name.endswith(".versions.toml") and rel_dir.name == "gradle":
                found.catalogs.append(rel)
            elif suffix == ".lockfile" and rel_dir.name == "dependency-locks":
                found.legacy_locks.append(rel)
            elif suffix in VENDORED_SUFFIXES and name != "gradle-wrapper.jar":
                found.vendored.append(rel.as_posix())
            elif want_code and suffix in CODE_SUFFIXES:
                if len(found.code) < MAX_CODE_FILES:
                    found.code.append(rel)
                elif not code_capped:
                    code_capped = True
                    found.truncated.append(
                        f"more than {MAX_CODE_FILES} source files; the rest were not searched "
                        "for settings"
                    )
    return found


def is_regular(path: Path) -> bool:
    """True for a regular file that is not a symbolic link. Never opens the file."""
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


class NotRegularFile(OSError):
    """A named pipe, device or socket where a file was expected: never opened, since reading
    one can block forever."""

    def __init__(self, path: Path) -> None:
        super().__init__(0, "not a regular file", str(path))


def read_bytes(path: Path, limit: int) -> bytes:
    """The file's bytes. Only a regular file is read (a symbolic link to one is followed),
    and it is opened without blocking, so a named pipe swapped in after the check cannot hang
    the scan. Raises FileTooLarge, NotRegularFile or OSError."""
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise NotRegularFile(path)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise NotRegularFile(path)
        if info.st_size > limit:
            raise FileTooLarge(f"{info.st_size} bytes, over the {limit} byte limit")
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise FileTooLarge(f"over the {limit} byte limit")
    return data


def read_text(path: Path, limit: int) -> str:
    """The file as text (UTF-8, bad bytes replaced). Raises FileTooLarge or OSError."""
    return read_bytes(path, limit).decode("utf-8", errors="replace")


def limit_for(name: str) -> int:
    return (
        MAX_DEPENDENCY_FILE
        if name in LOCK_NAMES or name.endswith(".lockfile")
        else (MAX_BUILD_FILE)
    )
