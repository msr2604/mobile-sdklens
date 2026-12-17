"""Package names: which belong to the platform, which look renamed by a code shrinker, and the
"root" a package belongs to (com.example.ads.internal -> com.example)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from functools import cache
from importlib import resources

# R8 and ProGuard rename packages to "a", "b.c", "o8" and, in large apps, "q00" or "he3".
MAX_SEGMENT_OBFUSCATED = 3
# How real package names start. Two-letter country codes are left out on purpose: "de.ab" is
# more often renamed code than a company's name.
REAL_STARTS = frozenset({"app", "biz", "com", "dev", "edu", "gov", "mil", "net", "org", "xyz"})
# Platform namespaces and registry package prefixes are a few segments long (eight at most
# today), so nothing deeper than this can match one.
MAX_PREFIX_SEGMENTS = 32


@dataclass(frozen=True, slots=True)
class Namespaces:
    platform: frozenset[str]
    shared: frozenset[str]
    open_source: frozenset[str]


@cache
def namespaces() -> Namespaces:
    data = tomllib.loads(
        resources.files("sdklens.core").joinpath("data/namespaces.toml").read_text("utf-8")
    )
    return Namespaces(
        frozenset(data["platform"]), frozenset(data["shared"]), frozenset(data["open_source"])
    )


def is_under(name: str, prefix: str) -> bool:
    """`name` is `prefix` or inside it, on a package boundary: com.foo.ads is under com.foo,
    com.foobar is not."""
    return name == prefix or name.startswith(prefix + ".")


def prefixes(name: str) -> list[str]:
    """The dotted prefixes of `name`, longest first: a.b.c -> [a.b.c, a.b, a]. At most
    MAX_PREFIX_SEGMENTS segments deep: a DEX file can hold names thousands of segments deep,
    and listing every prefix of those takes time that grows with the square of the depth."""
    ends = []
    at = -1
    for _ in range(MAX_PREFIX_SEGMENTS):
        at = name.find(".", at + 1)
        if at < 0:
            ends.append(len(name))
            break
        ends.append(at)
    return [name[:end] for end in reversed(ends)]


def is_platform(package: str) -> bool:
    platform = namespaces().platform
    return any(p in platform for p in prefixes(package))


def is_open_source(package: str) -> bool:
    """A well-known open-source library, or one of Google's helper packages."""
    known = namespaces().open_source
    return any(p in known for p in prefixes(package))


def looks_obfuscated(package: str) -> bool:
    """The unnamed package, or one whose every segment is one to three characters long, unless
    it starts like a real name (com.ibm)."""
    if not package:
        return True
    parts = package.split(".")
    if len(parts) > 1 and parts[0] in REAL_STARTS:
        return False
    return all(len(part) <= MAX_SEGMENT_OBFUSCATED for part in parts)


def root_of(package: str) -> str:
    """com.duckduckgo.sync.impl -> com.duckduckgo; io.github.alice.notes -> io.github.alice.
    A root has two segments, plus one more while it is a shared namespace."""
    parts = package.split(".")
    shared = namespaces().shared
    size = min(2, len(parts))
    while size < len(parts) and ".".join(parts[:size]) in shared:
        size += 1
    return ".".join(parts[:size])
