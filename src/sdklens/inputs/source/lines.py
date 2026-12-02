"""Line numbers for evidence locations, worked out once per file.

Parsers used to look for each dependency's line by scanning the file again (or counting its
newlines from the start), which made the cost dependencies x lines. These indexes are built in
one pass, then each lookup is a dictionary lookup or a binary search. A name that is not found
gets line 0 ("somewhere in the file"); nothing is scanned again.
"""

from __future__ import annotations

import bisect
import re
from array import array

_NEWLINE = re.compile("\n")
_QUOTED = re.compile(r'"((?:[^"\\\n]|\\.)*+)"')


class LineIndex:
    """Line numbers by character offset: the newline offsets are found once, then each lookup
    is a binary search."""

    def __init__(self, text: str) -> None:
        # an array of machine integers: a 4 MB file of line breaks stays at 32 MB
        self._starts = array("q", (m.end() for m in _NEWLINE.finditer(text)))

    def line(self, pos: int) -> int:
        return bisect.bisect_right(self._starts, pos) + 1


def quoted_lines(text: str) -> dict[str, int]:
    """The first line of each double-quoted string, by its text as written (without the
    quotes): for JSON keys and values."""
    index = LineIndex(text)
    out: dict[str, int] = {}
    for found in _QUOTED.finditer(text):
        out.setdefault(found.group(1), index.line(found.start()))
    return out


def _unquote(key: str) -> str:
    key = key.strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in "\"'":
        return key[1:-1]
    return key


def yaml_keys(text: str) -> tuple[dict[tuple[int, str], int], dict[str, int]]:
    """The first line of each YAML mapping key: by (indentation, key), and by key alone.
    A key is the text before `: ` or a trailing `:` on a line (quotes removed); a leading
    `- ` (a list item) is skipped over and counted as indentation."""
    by_indent: dict[tuple[int, str], int] = {}
    by_key: dict[str, int] = {}
    for number, line in enumerate(text.splitlines(), 1):
        content = line.lstrip(" ")
        indent = len(line) - len(content)
        if content.startswith("- "):
            indent += 2
            content = content[2:]
        if not content or content[0] == "#":
            continue
        stripped = content.rstrip()
        if stripped.endswith(":"):
            key = stripped[:-1]
        else:
            colon = stripped.find(": ")
            if colon < 0:
                continue
            key = stripped[:colon]
        key = _unquote(key)
        by_indent.setdefault((indent, key), number)
        by_key.setdefault(key, number)
    return by_indent, by_key
