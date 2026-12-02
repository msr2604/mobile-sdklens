"""Settings made in code: a plain token search, not a parser.

For each registry setting made in code (`setTagForChildDirectedTreatment`), sdklens looks for
the key as a whole word in Kotlin, Java, Swift, Objective-C, Dart and JavaScript/TypeScript
files. A hit counts only when the same file also names the SDK (an import of its package,
framework or npm/pub package), so a common word in unrelated code is not taken for the
setting. The value is reported when it is a literal: `true`, a number, a string, a constant
such as `RequestConfiguration.TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE`, or `called` for a call
with no argument. Lines that start as comments are skipped; code that is never run, values
computed at run time and calls made through wrappers are not understood.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from sdklens.core.source import CodeHit, CodeQuery

MAX_HITS_PER_KEY = 20
CALLED = "called"

_LITERAL = re.compile(
    r"""^(?:
        true|false|TRUE|FALSE|YES|NO|null|nil|
        -?\d+(?:\.\d+)?[fFlL]?|
        "[^"\n]{0,200}"|'[^'\n]{0,200}'|
        [A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*\.[A-Z][A-Z0-9_]*|
        [A-Z][A-Z0-9_]{2,}|
        \.[a-z][A-Za-z0-9]*
    )$""",
    re.X,
)
_COMMENT_START = ("//", "/*", "*", "#")


def _first_argument(text: str, start: int) -> str:
    """The first argument of a call whose `(` is at `start`."""
    depth = 0
    for i in range(start, min(len(text), start + 400)):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i].strip()
        elif ch == "," and depth == 1:
            return text[start + 1 : i].strip()
    return ""


def _value(text: str, end: int) -> str | None:
    """The literal after a key that ends at `end`: a call's first argument, or an assigned
    value (`key = x`, `key: x`)."""
    rest = text[end : end + 400]
    stripped = rest.lstrip()
    offset = end + len(rest) - len(stripped)
    if stripped.startswith("("):
        argument = _first_argument(text, offset)
        if not argument:
            return CALLED
    elif stripped.startswith(("=", ":")) and not stripped.startswith(("==", "::")):
        argument = re.split(r"[;,)\n}]", stripped[1:], maxsplit=1)[0].strip()
    else:
        return None
    argument = argument.removesuffix(";").strip()
    if argument.startswith(("value:", "enabled:")):  # Swift and Dart argument labels
        argument = argument.split(":", 1)[1].strip()
    return argument if _LITERAL.match(argument) else None


def search(text: str, path: str, queries: Sequence[CodeQuery]) -> list[CodeHit]:
    """Hits of `queries` in one file."""
    hits: list[CodeHit] = []
    for query in queries:
        if query.key not in text or not any(anchor in text for anchor in query.anchors):
            continue
        pattern = re.compile(rf"(?<![\w$]){re.escape(query.key)}(?![\w$])")
        count = 0
        for match in pattern.finditer(text):
            line_start = text.rfind("\n", 0, match.start()) + 1
            if text[line_start : match.start()].lstrip().startswith(_COMMENT_START):
                continue
            line = text.count("\n", 0, match.start()) + 1
            hits.append(
                CodeHit(query.sdk_id, query.key, f"{path}:{line}", _value(text, match.end()))
            )
            count += 1
            if count >= MAX_HITS_PER_KEY:
                break
    return hits
