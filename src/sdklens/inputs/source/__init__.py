"""Source input (REQUIREMENTS.md section 5, input B): reads a project's dependency files and
searches its code for known settings. Nothing is built, installed or run, and no file of the
project is executed or imported.

`read(root, gradle_deps, queries)` returns core `SourceSignals`. Files read:

- Android / Gradle: `gradle.lockfile` (and per-project, buildscript and legacy
  per-configuration lock files), `gradle/*.versions.toml` version catalogs, `build.gradle` and
  `build.gradle.kts` (best effort; see gradle.py), `gradle.properties` (for `$var` versions),
  and a saved `./gradlew :app:dependencies` report given with --gradle-deps (exact; tree.py).
- iOS: `Podfile.lock`, `Package.resolved` (v1-v3), `Cartfile.resolved`.
- Flutter: `pubspec.lock`, `pubspec.yaml`.
- JavaScript: `package.json`, `package-lock.json` / `npm-shrinkwrap.json`, `yarn.lock`,
  `pnpm-lock.yaml`; Cordova `config.xml` and plugins' `plugin.xml`.

Folders such as node_modules, build, Pods and .gradle are skipped (files.SKIP_DIRS). Every file
has a size cap; a file that cannot be read is listed in `unreadable` and the rest go on.
"""

from __future__ import annotations

import dataclasses
import json
import tomllib
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path

from sdklens.core import UnreadableInputError, UnsupportedInputError
from sdklens.core.source import (
    CodeHit,
    CodeQuery,
    Dependency,
    Ecosystem,
    Scope,
    SourceFile,
    SourceSignals,
)
from sdklens.inputs.source import code, dart, gradle, ios, js, tree
from sdklens.inputs.source.files import (
    DEPENDENCY_FILES,
    MAX_BUILD_FILE,
    MAX_CODE_FILE,
    MAX_DEPENDENCY_FILE,
    FileTooLarge,
    ProjectFiles,
    limit_for,
    read_text,
    walk,
)
from sdklens.inputs.source.yamlish import YamlError

__all__ = ["looks_like_project", "read"]

# What a parser may raise on a damaged or hostile file. The file is then listed as unreadable
# and the scan goes on: wrong types (a list where a mapping belongs) give TypeError or
# AttributeError, too-deep nesting RecursionError.
_ERRORS = (
    ValueError,
    YamlError,
    json.JSONDecodeError,
    tomllib.TOMLDecodeError,
    KeyError,
    TypeError,
    AttributeError,
    IndexError,
    RecursionError,
)


def looks_like_project(folder: Path) -> bool:
    """True when the folder holds a dependency file sdklens reads, at its top or one or two
    levels down (android/app/build.gradle in a Flutter or React Native project)."""
    if not folder.is_dir():
        return False
    for depth in ("*", "*/*", "*/*/*"):
        for path in folder.glob(depth):
            if path.name in DEPENDENCY_FILES and path.name not in ("config.xml", "plugin.xml"):
                return True
    return False


class _Reader:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.files: list[SourceFile] = []
        self.deps: list[Dependency] = []
        self.unreadable: list[str] = []
        self.notes: list[str] = []
        self.app_id: str | None = None
        self.app_id_from_app = False
        self.version_name: str | None = None
        self.unresolved_accessors = 0
        self.local_files: list[str] = []

    def text(self, rel: Path, limit: int | None = None) -> str | None:
        try:
            return read_text(self.root / rel, limit or limit_for(rel.name))
        except FileTooLarge as e:
            self.unreadable.append(f"{rel.as_posix()}: too large ({e})")
        except OSError as e:
            self.unreadable.append(f"{rel.as_posix()}: cannot read ({e.strerror or e})")
        return None

    def add(self, rel: str, kind: str, deps: Sequence[Dependency]) -> None:
        self.files.append(SourceFile(rel, kind, len(deps)))
        self.deps.extend(deps)

    def bad(self, rel: str, kind: str, error: BaseException) -> None:
        if isinstance(error, RecursionError):
            reason = "nested too deeply"
        elif isinstance(error, ValueError):
            reason = str(error)
        else:  # a value of the wrong type somewhere in the file
            reason = f"unexpected structure ({type(error).__name__}: {error})"
        self.unreadable.append(f"{rel}: not a readable {kind} ({reason[:300]})")


def _read_gradle(reader: _Reader, found: ProjectFiles) -> None:
    values: dict[str, str] = {}
    texts: dict[Path, str] = {}
    for rel in found.dependency:
        if rel.name == "gradle.properties":
            text = reader.text(rel, MAX_BUILD_FILE)
            if text is not None:
                try:
                    gradle.properties(text, values)
                except _ERRORS as e:
                    reader.bad(rel.as_posix(), rel.name, e)
        elif rel.name in ("build.gradle", "build.gradle.kts"):
            text = reader.text(rel, MAX_BUILD_FILE)
            if text is not None:
                try:
                    gradle.variables(text, values)
                except _ERRORS as e:
                    reader.bad(rel.as_posix(), rel.name, e)
                    continue
                texts[rel] = text
    catalogs: dict[str, gradle.Catalog] = {}
    for rel in found.catalogs:
        text = reader.text(rel, MAX_BUILD_FILE)
        if text is None:
            continue
        try:
            catalog = gradle.parse_catalog(text, rel.as_posix())
        except _ERRORS as e:
            reader.bad(rel.as_posix(), "version catalog", e)
            continue
        catalogs.setdefault(catalog.name, catalog)
    for rel, text in texts.items():
        try:
            parsed = gradle.parse_build_file(text, rel.as_posix(), catalogs, values)
        except _ERRORS as e:
            reader.bad(rel.as_posix(), rel.name, e)
            continue
        reader.add(rel.as_posix(), rel.name, parsed.dependencies)
        reader.unresolved_accessors += parsed.unresolved_accessors
        if parsed.local_files:
            reader.local_files.append(rel.as_posix())
        if parsed.capped:
            reader.notes.append(
                f"{rel.as_posix()}: only the first {gradle.MAX_DECLARATIONS:,} dependency "
                "declarations were read; the rest of the file was not"
            )
        if (
            parsed.application_id
            and (parsed.is_application or reader.app_id is None)
            and not reader.app_id_from_app
        ):
            reader.app_id = parsed.application_id
            reader.version_name = parsed.version_name or reader.version_name
            reader.app_id_from_app = parsed.is_application
    for catalog in catalogs.values():
        leftovers = gradle.catalog_leftovers([catalog])
        referenced = len(catalog.libraries) - len(leftovers)
        reader.files.append(SourceFile(catalog.path, "version catalog", referenced))
        reader.deps.extend(leftovers)
    if texts and reader.unresolved_accessors:
        reader.notes.append(
            f"{reader.unresolved_accessors} version catalog reference(s) in build files could "
            "not be resolved (a catalog file is missing, or the accessor is built in code)"
        )


def _read_gradle_locks(reader: _Reader, found: ProjectFiles) -> None:
    for rel in found.dependency:
        if not rel.name.endswith(".lockfile"):
            continue
        text = reader.text(rel)
        if text is None:
            continue
        try:
            deps = gradle.parse_lockfile(text, rel.as_posix())
        except _ERRORS as e:
            reader.bad(rel.as_posix(), rel.name, e)
            continue
        reader.add(rel.as_posix(), "gradle.lockfile", deps)
    for rel in found.legacy_locks:
        text = reader.text(rel)
        if text is None:
            continue
        try:
            deps = gradle.parse_lockfile(text, rel.as_posix(), configuration=rel.stem)
        except _ERRORS as e:
            reader.bad(rel.as_posix(), rel.name, e)
            continue
        reader.add(rel.as_posix(), "gradle lock file (per configuration)", deps)


def _read_ios(reader: _Reader, found: ProjectFiles) -> None:
    parsers = {
        "Podfile.lock": ios.parse_podfile_lock,
        "Package.resolved": ios.parse_package_resolved,
        "Cartfile.resolved": ios.parse_cartfile_resolved,
    }
    for rel in found.dependency:
        parser = parsers.get(rel.name)
        if parser is None:
            continue
        text = reader.text(rel)
        if text is None:
            continue
        try:
            reader.add(rel.as_posix(), rel.name, parser(text, rel.as_posix()))
        except _ERRORS as e:
            reader.bad(rel.as_posix(), rel.name, e)


def _read_dart(reader: _Reader, found: ProjectFiles) -> str | None:
    name: str | None = None
    for rel in found.dependency:
        if rel.name not in ("pubspec.lock", "pubspec.yaml"):
            continue
        text = reader.text(rel)
        if text is None:
            continue
        try:
            if rel.name == "pubspec.lock":
                reader.add(rel.as_posix(), rel.name, dart.parse_pubspec_lock(text, rel.as_posix()))
                continue
            deps, package, version = dart.parse_pubspec_yaml(text, rel.as_posix())
        except _ERRORS as e:
            reader.bad(rel.as_posix(), rel.name, e)
            continue
        reader.add(rel.as_posix(), rel.name, deps)
        if len(rel.parts) == 1 or name is None:
            name = package or name
            reader.version_name = reader.version_name or version
    return name


def _read_js(reader: _Reader, found: ProjectFiles) -> str | None:
    by_dir: dict[Path, dict[str, Path]] = defaultdict(dict)
    for rel in found.dependency:
        by_dir[rel.parent][rel.name] = rel
    top_name: str | None = None
    plugins: list[tuple[Path, str | None, list[Dependency]]] = []
    for folder in sorted(by_dir):
        names = by_dir[folder]
        info: js.PackageJson | None = None
        if "package.json" in names:
            rel = names["package.json"]
            text = reader.text(rel)
            if text is not None:
                try:
                    info = js.read_package_json(text)
                    reader.add(
                        rel.as_posix(),
                        "package.json",
                        js.package_json_dependencies(info, text, rel.as_posix()),
                    )
                    if folder == Path(".") or top_name is None:
                        top_name = info.name or top_name
                except _ERRORS as e:
                    reader.bad(rel.as_posix(), "package.json", e)
        for lock, parser in (
            ("package-lock.json", js.parse_package_lock),
            ("npm-shrinkwrap.json", js.parse_package_lock),
            ("yarn.lock", js.parse_yarn_lock),
            ("pnpm-lock.yaml", js.parse_pnpm_lock),
        ):
            if lock not in names:
                continue
            rel = names[lock]
            text = reader.text(rel, MAX_DEPENDENCY_FILE)
            if text is None:
                continue
            try:
                reader.add(rel.as_posix(), lock, parser(text, rel.as_posix(), info))
            except _ERRORS as e:
                reader.bad(rel.as_posix(), lock, e)
        if "config.xml" in names:
            rel = names["config.xml"]
            text = reader.text(rel)
            if text is not None:
                try:
                    deps = js.parse_config_xml(text, rel.as_posix())
                except _ERRORS as e:
                    reader.bad(rel.as_posix(), "config.xml", e)
                    deps = []
                if deps:
                    reader.add(rel.as_posix(), "config.xml", deps)
        if "plugin.xml" in names:
            rel = names["plugin.xml"]
            text = reader.text(rel)
            if text is not None:
                try:
                    pid = js.plugin_id(text)
                    plugin_deps = js.parse_plugin_xml(text, rel.as_posix())
                except _ERRORS as e:
                    reader.bad(rel.as_posix(), "plugin.xml", e)
                else:
                    plugins.append((rel, pid, plugin_deps))
    # A Cordova plugin kept in the repository ships only when the app installs it: its id is
    # in package.json (dependencies or cordova.plugins) or config.xml.
    installed = {d.name for d in reader.deps if d.ecosystem is Ecosystem.NPM}
    for rel, pid, deps in plugins:
        if installed and pid and pid not in installed:
            deps = [
                dataclasses.replace(d, scope=Scope.UNREFERENCED, how=f"{d.how} (not installed)")
                for d in deps
            ]
        reader.add(rel.as_posix(), "plugin.xml", deps)
    return top_name


def _read_tree(reader: _Reader, path: Path) -> None:
    if not path.is_file():
        what = "not a regular file" if path.exists() else "no such file"
        raise UnsupportedInputError(f"{path}: {what} (--gradle-deps)")
    try:
        text = read_text(path, MAX_DEPENDENCY_FILE)
    except (FileTooLarge, OSError) as e:
        raise UnreadableInputError(f"{path.name}: cannot read the Gradle report: {e}") from e
    try:
        deps, notes = tree.parse_tree(text, path.name)
    except _ERRORS as e:
        raise UnreadableInputError(f"{path.name}: not a readable Gradle report ({e})") from e
    if not deps:
        # Most likely the wrong file: an empty report would look like "no third-party SDKs".
        raise UnsupportedInputError(
            f"{path.name}: no dependency was read from it (--gradle-deps needs a saved "
            "`./gradlew :app:dependencies` report)"
        )
    reader.add(path.name, "gradle dependencies output", deps)
    reader.notes.extend(notes)


def _search_code(
    reader: _Reader, found: ProjectFiles, queries: Sequence[CodeQuery]
) -> tuple[list[CodeHit], int]:
    hits: list[CodeHit] = []
    searched = 0
    if not queries:
        return hits, searched
    for rel in found.code:
        try:
            text = read_text(found.root / rel, MAX_CODE_FILE)
        except (FileTooLarge, OSError):
            continue  # large or unreadable source files are skipped quietly; counted below
        searched += 1
        try:
            hits.extend(code.search(text, rel.as_posix(), queries))
        except _ERRORS:
            continue
    return hits, searched


def _platform(deps: Sequence[Dependency], files: Sequence[SourceFile]) -> str | None:
    kinds = {f.kind for f in files}
    if any(d.platform == "android" for d in deps) or kinds & {"build.gradle", "build.gradle.kts"}:
        return "android"
    if any(d.platform == "ios" for d in deps):
        return "ios"
    return None


def _notes(reader: _Reader, found: ProjectFiles | None, platform: str | None) -> None:
    kinds = {f.kind for f in reader.files}
    locked_maven = any(d.locked and d.ecosystem is Ecosystem.MAVEN for d in reader.deps)
    if kinds & {"build.gradle", "build.gradle.kts"} and not locked_maven:
        reader.notes.append(
            "Gradle: only build files were read, which list direct dependencies; transitive "
            "ones are not known. Save `./gradlew :app:dependencies` and give it with "
            "--gradle-deps for the full resolved tree."
        )
    if "package.json" in kinds and not kinds & {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}:
        reader.notes.append(
            "npm: no lock file found, so versions are the ranges package.json asks for"
        )
    if "pubspec.yaml" in kinds and "pubspec.lock" not in kinds:
        reader.notes.append("pub: no pubspec.lock found, so versions are the ranges asked for")
    if reader.local_files:
        reader.notes.append(
            "build files add local library files (files(...) or fileTree(...)) in: "
            + ", ".join(reader.local_files[:5])
        )
    if found is not None:
        reader.notes.extend(found.truncated)
    if platform == "android" and any(d.platform == "ios" for d in reader.deps):
        reader.notes.append(
            "the project also declares iOS dependencies (CocoaPods, Swift packages or iOS "
            "source sets); they are listed under source, not as findings for Android"
        )


def read(
    root: Path | None,
    gradle_deps: Path | None = None,
    queries: Sequence[CodeQuery] = (),
) -> SourceSignals:
    """Reads the project folder `root` and/or a saved Gradle dependency report. Raises
    UnsupportedInputError when neither is usable."""
    if root is None and gradle_deps is None:
        raise UnsupportedInputError("no source given")
    if root is not None and not root.is_dir():
        raise UnsupportedInputError(f"{root}: not a folder (--source needs a project folder)")
    reader = _Reader(root or Path("."))
    found: ProjectFiles | None = None
    hits: list[CodeHit] = []
    searched = 0
    js_name = dart_name = None
    if root is not None:
        found = walk(root)
        _read_gradle(reader, found)
        _read_gradle_locks(reader, found)
        _read_ios(reader, found)
        dart_name = _read_dart(reader, found)
        js_name = _read_js(reader, found)
        hits, searched = _search_code(reader, found, queries)
    if gradle_deps is not None:
        _read_tree(reader, gradle_deps)
    if root is not None and gradle_deps is None and not reader.files and not reader.unreadable:
        # Most likely a wrong path: an empty report would look like "no third-party SDKs".
        raise UnsupportedInputError(
            f"{root.name or root}: no dependency file sdklens reads was found in this folder "
            "(build.gradle, gradle.lockfile, Podfile.lock, Package.resolved, pubspec.yaml, "
            "package.json, ...)"
        )
    platform = _platform(reader.deps, reader.files)
    _notes(reader, found, platform)
    unique = Counter(e for e, _ in {(d.ecosystem.value, d.name) for d in reader.deps})
    stats = [
        ("files_read", len(reader.files)),
        ("dependency_entries", len(reader.deps)),
        *((f"dependencies_{e.value}", unique.get(e.value, 0)) for e in Ecosystem),
        ("vendored_library_files", len(found.vendored) if found else 0),
        ("code_files_searched", searched),
        ("code_setting_hits", len(hits)),
    ]
    name = root.resolve().name if root is not None else ""  # no folder with --gradle-deps alone
    return SourceSignals(
        root=name,
        files=tuple(reader.files),
        dependencies=tuple(reader.deps),
        code_hits=tuple(hits),
        vendored=tuple(found.vendored) if found else (),
        app_id=reader.app_id or dart_name or js_name,
        version_name=reader.version_name,
        platform=platform,
        unreadable=tuple(reader.unreadable),
        notes=tuple(reader.notes),
        stats=tuple(stats),
    )
