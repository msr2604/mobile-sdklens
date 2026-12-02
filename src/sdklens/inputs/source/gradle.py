"""Gradle: lock files, version catalogs and build files (Groovy and Kotlin DSL).

Build files are programs. sdklens does not run them: it reads `dependencies` declarations with
patterns, best effort. It understands string notation (`"g:a:v"`), map notation
(`group: "g", name: "a", version: "v"`), version catalog accessors (`libs.x.y`,
`libs.bundles.z`), `platform(...)` bills of materials, simple `$var` versions, Kotlin
Multiplatform source sets (`commonMain.dependencies { }`) and `if` blocks (marked as
conditional). It misses dependencies added by convention plugins, loops or functions. For the
exact list, give the output of `./gradlew :app:dependencies` (see `tree.py`).
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sdklens.core.source import Dependency, Ecosystem, Scope

LOCKED_HOW = "gradle.lockfile"

# --- configurations ------------------------------------------------------------------------

_RUNTIME_SUFFIXES = ("Implementation", "Api", "RuntimeOnly", "Compile", "Apk")
_BUILD_SUFFIXES = ("CompileOnly", "Provided", "AnnotationProcessor", "CompileOnlyApi")
_EXACT: dict[str, Scope] = {
    "implementation": Scope.RUNTIME,
    "api": Scope.RUNTIME,
    "runtimeOnly": Scope.RUNTIME,
    "compile": Scope.RUNTIME,  # Gradle before 7
    "apk": Scope.RUNTIME,
    "coreLibraryDesugaring": Scope.RUNTIME,
    "compileOnly": Scope.BUILD,
    "compileOnlyApi": Scope.BUILD,
    "provided": Scope.BUILD,
    "annotationProcessor": Scope.BUILD,
    "kapt": Scope.BUILD,
    "ksp": Scope.BUILD,
    "classpath": Scope.BUILD,
    "lintChecks": Scope.BUILD,
    "lintPublish": Scope.BUILD,
    "detektPlugins": Scope.BUILD,
    "testImplementation": Scope.TEST,
    "androidTestImplementation": Scope.TEST,
}
_BUILD_TYPES = ("release", "debug")
_CAMEL = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])")


def _words(name: str) -> list[str]:
    return [w.lower() for w in _CAMEL.findall(name)]


def _flavor(prefix: str) -> str | None:
    """`fdroidRelease` -> "fdroid"; `release` -> None."""
    words = [w for w in _CAMEL.findall(prefix) if w.lower() not in _BUILD_TYPES]
    if not words:
        return None
    text = "".join(words)
    return text[0].lower() + text[1:]


def classify(configuration: str) -> tuple[Scope, str | None] | None:
    """The scope and flavour a dependency configuration gives, or None when the name is not a
    dependency configuration."""
    if configuration in _EXACT:
        return _EXACT[configuration], None
    if (configuration.startswith("kapt") and configuration[4:5].isupper()) or (
        configuration.startswith("ksp") and configuration[3:4].isupper()
    ):
        return Scope.BUILD, None
    for suffix in (*_BUILD_SUFFIXES, *_RUNTIME_SUFFIXES):
        if configuration.endswith(suffix) and len(configuration) > len(suffix):
            prefix = configuration[: -len(suffix)]
            if not prefix[0].islower():
                return None
            words = _words(prefix)
            if "test" in words or "androidtest" in words or prefix.startswith("testFixtures"):
                return Scope.TEST, None
            if "debug" in words:
                return Scope.DEBUG, _flavor(prefix)
            scope = Scope.BUILD if suffix in _BUILD_SUFFIXES else Scope.RUNTIME
            return scope, _flavor(prefix)
    return None


def classify_classpath(configuration: str) -> tuple[Scope, str | None]:
    """The scope and flavour of a resolved configuration in a lock file or tree:
    `fdroidReleaseRuntimeClasspath` -> (TRANSITIVE, "fdroid")."""
    words = _words(configuration)
    if "test" in words or "androidtest" in words or "unittest" in words:
        return Scope.TEST, None
    if "debug" in words:
        return Scope.DEBUG, None
    if configuration.endswith("RuntimeClasspath") or configuration == "runtimeClasspath":
        prefix = configuration.removesuffix("RuntimeClasspath").removesuffix("runtimeClasspath")
        return Scope.TRANSITIVE, _flavor(prefix) if prefix else None
    return Scope.BUILD, None


# --- coordinates ---------------------------------------------------------------------------

_COORD = re.compile(r"^(?P<g>[A-Za-z0-9_.\-]+):(?P<a>[A-Za-z0-9_.\-]+)(?::(?P<v>[^:@\s]*))?")


def parse_coordinate(text: str) -> tuple[str, str | None] | None:
    """`g:a:v@aar` -> ("g:a", "v"); None for text that is not a Maven coordinate."""
    if "//" in text or " " in text.strip():
        return None
    match = _COORD.match(text.strip())
    if match is None or not any(c.isalpha() for c in match["g"]):
        return None
    version = match["v"] or None
    return f"{match['g']}:{match['a']}", version


# --- comments, strings and blocks ----------------------------------------------------------


def strip_comments(text: str) -> tuple[str, str]:
    """(clean, masked): `clean` is the text with comments blanked out; `masked` also blanks the
    inside of strings. Both keep every offset and line break, so positions line up."""
    clean = list(text)
    masked = list(text)
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            for j in range(i, end):
                clean[j] = masked[j] = " "
            i = end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for j in range(i, end):
                if text[j] != "\n":
                    clean[j] = masked[j] = " "
            i = end
        elif text.startswith('"""', i) or text.startswith("'''", i):
            quote = text[i : i + 3]
            end = text.find(quote, i + 3)
            end = n if end < 0 else end
            for j in range(i + 3, end):
                if text[j] != "\n":
                    masked[j] = " "
            i = end + 3
        elif ch in "\"'":
            j = i + 1
            while j < n and text[j] != ch and text[j] != "\n":
                if text[j] == "\\":
                    masked[j] = " "
                    j += 1
                if j < n:
                    masked[j] = " "
                j += 1
            i = j + 1
        else:
            i += 1
    return "".join(clean), "".join(masked)


@dataclass(frozen=True, slots=True)
class _Context:
    headers: tuple[str, ...]

    @property
    def conditional(self) -> bool:
        return any(re.match(r"(?:else\b|if\s*\()", h) for h in self.headers)

    def has(self, word: str) -> bool:
        return any(re.search(rf"\b{word}\b", h) for h in self.headers)

    def source_set(self) -> str | None:
        for header in reversed(self.headers):
            match = re.search(r"\b([a-z][A-Za-z0-9]*(?:Main|Test))\b", header)
            if match:
                return match.group(1)
        return None


def _contexts(clean: str, masked: str, positions: Sequence[int]) -> dict[int, _Context]:
    """The enclosing block headers (`dependencies`, `if (x)`, `commonMain.dependencies`...)
    at each position."""
    out: dict[int, _Context] = {}
    wanted = sorted(set(positions))
    stack: list[str] = []
    k = 0
    boundary = 0
    for i, ch in enumerate(masked):
        while k < len(wanted) and wanted[k] <= i:
            out[wanted[k]] = _Context(tuple(stack))
            k += 1
        if ch == "{":
            stack.append(" ".join(clean[boundary:i].split()))
            boundary = i + 1
        elif ch == "}":
            if stack:
                stack.pop()
            boundary = i + 1
        elif ch in ";\n":
            boundary = i + 1
    while k < len(wanted):
        out[wanted[k]] = _Context(tuple(stack))
        k += 1
    return out


# --- version catalogs ----------------------------------------------------------------------


def _alias_key(alias: str) -> str:
    return re.sub(r"[-_.]", ".", alias).lower()


@dataclass
class Catalog:
    """One version catalog (`gradle/libs.versions.toml`): accessor -> (group:artifact,
    version, line)."""

    name: str  # the accessor root: libs for libs.versions.toml
    path: str
    libraries: dict[str, tuple[str, str | None, int]] = field(default_factory=dict)
    bundles: dict[str, list[str]] = field(default_factory=dict)
    used: set[str] = field(default_factory=set)


def _line_of(lines: Sequence[str], alias: str) -> int:
    pattern = re.compile(rf"^\s*\"?{re.escape(alias)}\"?\s*=")
    for number, line in enumerate(lines, 1):
        if pattern.match(line):
            return number
    return 0


def _catalog_version(value: object, versions: dict[str, object]) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if "ref" in value:
            return _catalog_version(versions.get(str(value["ref"])), versions)
        for key in ("strictly", "require", "prefer"):
            if isinstance(value.get(key), str):
                return str(value[key])
    return None


def parse_catalog(text: str, path: str) -> Catalog:
    """Raises ValueError when the file is not valid TOML."""
    data = tomllib.loads(text)
    name = path.rsplit("/", 1)[-1].removesuffix(".versions.toml")
    catalog = Catalog(name, path)
    lines = text.splitlines()
    versions = data.get("versions", {})
    versions = versions if isinstance(versions, dict) else {}
    for alias, value in (data.get("libraries") or {}).items():
        coordinate: str | None = None
        version: str | None = None
        if isinstance(value, str):
            parsed = parse_coordinate(value)
            if parsed:
                coordinate, version = parsed
        elif isinstance(value, dict):
            if isinstance(value.get("module"), str):
                coordinate = value["module"]
            elif isinstance(value.get("group"), str) and isinstance(value.get("name"), str):
                coordinate = f"{value['group']}:{value['name']}"
            if "version" in value:
                version = _catalog_version(value["version"], versions)
            elif "version.ref" in value:  # dotted key written as a quoted string
                version = _catalog_version({"ref": value["version.ref"]}, versions)
        if coordinate and coordinate.count(":") == 1:
            catalog.libraries[_alias_key(alias)] = (coordinate, version, _line_of(lines, alias))
    for alias, members in (data.get("bundles") or {}).items():
        if isinstance(members, list):
            catalog.bundles[_alias_key(alias)] = [_alias_key(str(m)) for m in members]
    return catalog


def catalog_leftovers(catalogs: Iterable[Catalog]) -> list[Dependency]:
    """Catalog libraries no build file read refers to: declared, but not used (as far as sdklens
    can tell)."""
    out = []
    for catalog in catalogs:
        for key, (coordinate, version, line) in sorted(catalog.libraries.items()):
            if key in catalog.used:
                continue
            out.append(
                Dependency(
                    Ecosystem.MAVEN,
                    coordinate,
                    version,
                    f"{catalog.path}:{line}" if line else catalog.path,
                    "version catalog",
                    Scope.UNREFERENCED,
                    platform="android",
                )
            )
    return out


# --- build files ---------------------------------------------------------------------------

_CONF = r"(?<![\w.$])(?P<conf>[a-z][A-Za-z0-9]*)\s*\(?\s*"
_PLATFORM = r"(?P<bom>platform|enforcedPlatform)\s*\(\s*"
_STRING = r"(?P<q>[\"'])(?P<coord>[^\"'\n]+)(?P=q)"
_ACCESSOR = r"(?P<acc>[a-z][A-Za-z0-9]*(?:\.[A-Za-z][A-Za-z0-9_]*)+)(?![\w.]|\s*\()"
_RE_STRING = re.compile(_CONF + rf"(?:{_PLATFORM})?{_STRING}")
_RE_ACCESSOR = re.compile(_CONF + rf"(?:{_PLATFORM})?{_ACCESSOR}")
_RE_MAP = re.compile(
    _CONF
    + r"group\s*[:=]\s*[\"'](?P<g>[^\"'\n]+)[\"']\s*,\s*name\s*[:=]\s*[\"'](?P<n>[^\"'\n]+)[\"']"
    + r"(?:\s*,\s*version\s*[:=]\s*[\"'](?P<v>[^\"'\n]+)[\"'])?"
)
_RE_FILES = re.compile(r"(?<![\w.])(?:files|fileTree)\s*\(")
_VAR_PATTERNS = (
    re.compile(r"(?:val|var|def)\s+(\w+)\s*(?::\s*String\s*)?=\s*[\"']([^\"'$\n]+)[\"']"),
    re.compile(r"(?:ext\.|extra\[\"|set\(\")(\w+)\"?\]?\s*(?:=|,)\s*[\"']([^\"'$\n]+)[\"']"),
    re.compile(r"^\s*(\w+)\s*=\s*[\"']([^\"'$\n]+)[\"']", re.MULTILINE),
    re.compile(r"(?<![\w.])(\w+)\s*:\s*[\"'](\d[^\"'$\n]*)[\"']"),
)
_INTERPOLATION = re.compile(r"\$\{([^}]+)\}|\$([A-Za-z_][\w.]*)")
_BUILD_TOOL_DIRS = ("buildSrc", "build-logic", "build-plugin", "build-plugins", "buildLogic")


def variables(text: str, into: dict[str, str]) -> None:
    """Simple `name = "value"` assignments (ext, val, def, extra, gradle.properties-like)."""
    clean, _ = strip_comments(text)
    for pattern in _VAR_PATTERNS:
        for match in pattern.finditer(clean):
            into.setdefault(match.group(1), match.group(2).strip())


def properties(text: str, into: dict[str, str]) -> None:
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith(("#", "!")) and "=" in line:
            key, _, value = line.partition("=")
            into.setdefault(key.strip(), value.strip())


def _resolve(text: str, values: dict[str, str]) -> str | None:
    """Fills `$var` and `${a.b.var}`; None when a variable is unknown."""
    missing = False

    def fill(match: re.Match[str]) -> str:
        nonlocal missing
        expr = (match.group(1) or match.group(2) or "").strip()
        expr = re.sub(r"\.get\(\)$", "", expr)
        for key in (expr, expr.rsplit(".", 1)[-1]):
            if key in values:
                return values[key]
        missing = True
        return ""

    out = _INTERPOLATION.sub(fill, text)
    return None if missing else out


@dataclass
class BuildFile:
    dependencies: list[Dependency] = field(default_factory=list)
    unresolved_accessors: int = 0
    local_files: bool = False
    application_id: str | None = None
    version_name: str | None = None
    is_application: bool = False


def _scope_in(context: _Context, scope: Scope, path: str) -> tuple[Scope, str | None, bool]:
    """The scope after the enclosing blocks are taken into account, the platform, and whether
    the declaration is conditional."""
    platform: str | None = "android"
    if context.has("buildscript") or any(part in path.split("/") for part in _BUILD_TOOL_DIRS):
        return Scope.BUILD, platform, False
    source_set = context.source_set()
    if source_set:
        if source_set.endswith("Test"):
            scope = Scope.TEST
        else:
            target = source_set.removesuffix("Main").lower()
            if target.startswith(("ios", "apple", "darwin", "macos", "watchos", "tvos")):
                platform = "ios"
                if target.startswith("macos"):
                    scope = Scope.OTHER_PLATFORM
            elif target not in ("common", "android", "commonjvmandroid", "jvmandroid", "main"):
                scope = Scope.OTHER_PLATFORM
    return scope, platform, context.conditional


def parse_build_file(
    text: str,
    path: str,
    catalogs: dict[str, Catalog],
    values: dict[str, str],
) -> BuildFile:
    clean, masked = strip_comments(text)
    out = BuildFile()
    found: list[tuple[int, str, str, str | None, bool]] = []  # pos, conf, name, version, bom
    accessor_hits: list[tuple[int, str, str, bool]] = []  # pos, conf, accessor, bom
    for match in _RE_STRING.finditer(clean):
        if masked[match.start()] != clean[match.start()]:
            continue  # inside a string
        raw = _resolve(match["coord"], values)
        parsed = parse_coordinate(raw if raw is not None else match["coord"].split("$")[0])
        if parsed is None:
            continue
        name, version = parsed
        if raw is None:
            version = None
        found.append((match.start(), match["conf"], name, version, bool(match["bom"])))
    for match in _RE_MAP.finditer(clean):
        if masked[match.start()] != clean[match.start()]:
            continue
        version = _resolve(match["v"], values) if match["v"] else None
        found.append((match.start(), match["conf"], f"{match['g']}:{match['n']}", version, False))
    for match in _RE_ACCESSOR.finditer(clean):
        if masked[match.start()] != clean[match.start()]:
            continue
        accessor_hits.append((match.start(), match["conf"], match["acc"], bool(match["bom"])))
    out.local_files = bool(_RE_FILES.search(masked))
    positions = [f[0] for f in found] + [a[0] for a in accessor_hits]
    contexts = _contexts(clean, masked, positions)

    def line(pos: int) -> int:
        return clean.count("\n", 0, pos) + 1

    def add(pos: int, conf: str, name: str, version: str | None, bom: bool, how: str) -> None:
        classified = classify(conf)
        if classified is None:
            return
        context = contexts[pos]
        if context.has("constraints") or context.has("plugins"):
            return
        scope, flavor = classified
        scope, platform, conditional = _scope_in(context, scope, path)
        if bom and scope in (Scope.RUNTIME, Scope.TRANSITIVE):
            scope = Scope.BOM
        out.dependencies.append(
            Dependency(
                Ecosystem.MAVEN,
                name,
                version,
                f"{path}:{line(pos)}",
                how,
                scope,
                configuration=conf,
                direct=True,
                flavor=flavor,
                platform=platform,
                conditional=conditional,
            )
        )

    for pos, conf, name, version, bom in found:
        add(pos, conf, name, version, bom, "build file")
    for pos, conf, accessor, bom in accessor_hits:
        if classify(conf) is None:
            continue
        root, _, rest = accessor.partition(".")
        catalog = catalogs.get(root)
        if catalog is None:
            if root not in ("projects", "project", "rootProject", "files", "kotlin"):
                out.unresolved_accessors += 1
            continue
        key = _alias_key(rest)
        if key.startswith(("plugins.", "versions.")):
            continue
        members = [key]
        if key.startswith("bundles."):
            members = catalog.bundles.get(key.removeprefix("bundles."), [])
        for member in members:
            library = catalog.libraries.get(member)
            if library is None:
                out.unresolved_accessors += 1
                continue
            catalog.used.add(member)
            coordinate, version, _ = library
            add(pos, conf, coordinate, version, bom, f"build file, catalog {catalog.name}")

    app = re.search(r"\bapplicationId\s*=?\s*[\"']([\w.]+)[\"']", clean)
    out.application_id = app.group(1) if app else None
    named = re.search(r"\bversionName\s*=?\s*[\"']([^\"'$\n]+)[\"']", clean)
    out.version_name = named.group(1) if named else None
    out.is_application = bool(
        re.search(r"com\.android\.application|android\.application|androidApplication", clean)
    )
    return out


# --- lock files ----------------------------------------------------------------------------


def parse_lockfile(text: str, path: str, configuration: str | None = None) -> list[Dependency]:
    """`gradle.lockfile` (`g:a:v=conf1,conf2`), or a legacy per-configuration lock file
    (`gradle/dependency-locks/<configuration>.lockfile`, one `g:a:v` per line)."""
    tooling = path.rsplit("/", 1)[-1] in ("buildscript-gradle.lockfile", "settings-gradle.lockfile")
    out = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        coordinate, _, confs = line.partition("=")
        if coordinate == "empty":
            continue
        parsed = parse_coordinate(coordinate)
        if parsed is None:
            continue
        name, version = parsed
        if confs:  # the docs write them `conf1, conf2`
            names = [c.strip() for c in confs.split(",") if c.strip()]
        else:
            names = [configuration or ""]
        classified = [classify_classpath(c) for c in names if c]
        scope, flavor = Scope.BUILD, None
        shipping = [c for c in classified if c[0] is Scope.TRANSITIVE]
        if tooling:
            scope = Scope.BUILD
        elif shipping:
            scope = Scope.TRANSITIVE
            flavors = {f for _, f in shipping}
            flavor = flavors.pop() if len(flavors) == 1 else None
        elif classified:
            scope = classified[0][0]
        out.append(
            Dependency(
                Ecosystem.MAVEN,
                name,
                version,
                f"{path}:{number}",
                LOCKED_HOW,
                scope,
                locked=True,
                configuration=",".join(names)[:200] or None,
                flavor=flavor,
                platform="android",
            )
        )
    return out
