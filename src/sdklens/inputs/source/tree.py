"""The saved output of `./gradlew :app:dependencies` (Gradle's dependency report).

This is the accurate Gradle path: Gradle itself resolved every configuration, with transitive
dependencies, conflict resolution and BOMs applied. sdklens only reads the text; the user runs
Gradle (in a sandbox: build scripts run arbitrary code). The report looks like this:

    releaseRuntimeClasspath - Resolved configuration for runtime for variant: release
    +--- androidx.core:core-ktx:1.12.0
    |    +--- androidx.annotation:annotation:1.1.0 -> 1.7.0
    |    \\--- org.jetbrains.kotlin:kotlin-stdlib:1.9.0 -> 1.9.20 (*)
    +--- project :core
    |    \\--- com.squareup.okhttp3:okhttp:4.12.0
    +--- org.jetbrains.kotlin:kotlin-bom:1.9.20 (c)
    \\--- com.google.firebase:firebase-analytics -> 21.5.0

Markers: `a -> b` (version b was chosen), `(*)` (subtree shown before), `(c)` (a constraint,
not a dependency: skipped), `(n)` (not resolved: a declared-only configuration), `FAILED`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sdklens.core.source import Dependency, Ecosystem, Scope
from sdklens.inputs.source.gradle import classify, classify_classpath, parse_coordinate

HOW = "gradle dependencies output"

_HEADER = re.compile(r"^([a-z][A-Za-z0-9]*) - ")
_NODE = re.compile(r"^(?P<lead>[| ]*)[+\\]--- (?P<body>.+)$")
_RICH_VERSION = re.compile(r"\{(?:strictly|require|prefer)\s++([^{}]+)\}")
# Matches only at the start of a run of whitespace, and never gives any back: linear.
_MARKERS = re.compile(r"(?<!\s)\s++(?:\((?:\*|c|n)\)|FAILED)$")


@dataclass
class _Seen:
    dep: Dependency
    rank: int  # lower is better: shipping and direct first


def _version(spec: str) -> tuple[str, str | None] | None:
    """`g:a:1.0 -> 1.2` -> ("g:a", "1.2"); `g:a:{strictly 1.0}` -> ("g:a", "1.0")."""
    left, arrow, right = spec.partition(" -> ")
    left = _RICH_VERSION.sub(r"\1", left)
    parsed = parse_coordinate(left)
    if parsed is None:
        return None
    name, version = parsed
    if arrow:
        version = right.strip() or version
    return name, version


def parse_tree(text: str, path: str) -> tuple[list[Dependency], list[str]]:
    """The dependencies in the report (one per name, from its best configuration), and notes."""
    lines = text.splitlines()
    configurations: list[str] = []
    current: str | None = None
    entries: list[tuple[str, int, int, str]] = []  # configuration, depth, line, body
    for number, line in enumerate(lines, 1):
        header = _HEADER.match(line)
        if header:
            current = header.group(1)
            configurations.append(current)
            continue
        node = _NODE.match(line)
        if node and current:
            entries.append((current, len(node["lead"]) // 5, number, node["body"].strip()))
    notes: list[str] = []
    resolved = [c for c in configurations if c.endswith(("RuntimeClasspath", "runtimeClasspath"))]
    shipping_compile = False
    if not any(classify_classpath(c)[0] is Scope.TRANSITIVE for c in resolved):
        shipping_compile = True
        notes.append(
            f"{path}: no release runtime classpath in this report; its compile classpaths were "
            "used instead (run `./gradlew :app:dependencies` without --configuration, or with "
            "--configuration releaseRuntimeClasspath)"
        )
    seen: dict[str, _Seen] = {}
    for configuration, depth, number, body in entries:
        constraint = body.endswith("(c)")
        unresolved = body.endswith("(n)")
        body = _MARKERS.sub("", body).strip()
        if constraint or body.startswith("project "):
            continue
        parsed = _version(body)
        if parsed is None:
            continue
        name, version = parsed
        if configuration.endswith(("Classpath", "classpath")):
            scope, flavor = classify_classpath(configuration)
            if (
                shipping_compile
                and scope is Scope.BUILD
                and configuration.endswith(("CompileClasspath", "compileClasspath"))
            ):
                scope = Scope.TRANSITIVE
        else:
            classified = classify(configuration)
            if classified is None:
                continue
            scope, flavor = classified
        if scope is Scope.TRANSITIVE and depth == 0:
            scope = Scope.RUNTIME
        dep = Dependency(
            Ecosystem.MAVEN,
            name,
            version,
            f"{path}:{number}",
            HOW,
            scope,
            locked=not unresolved,
            configuration=configuration,
            direct=depth == 0,
            flavor=flavor,
            platform="android",
        )
        rank = (0 if dep.ships else 2) + (0 if dep.locked else 1)
        if name not in seen or rank < seen[name].rank:
            seen[name] = _Seen(dep, rank)
    if not configurations:
        notes.append(f"{path}: no configuration found; is this `gradle dependencies` output?")
    return [s.dep for s in seen.values()], notes
