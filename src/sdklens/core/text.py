"""Safe text for the outputs. Strings from a scanned app (file names, package names, manifest
values, plist keys) and from a registry folder given with `--registry` are not trusted: they
must not add Markdown structure (headings, links, HTML, table cells), and must not reach a
terminal as control sequences (ANSI/OSC escapes) or reorder what is shown (Unicode direction
overrides).

- `visible(text)`: control and direction characters shown as `\\uXXXX`; newlines and tabs
  folded to a space. For any one-line text.
- `md(text)`: `visible`, then Markdown punctuation escaped, so it renders as plain text. It is
  for inline use (after a list marker, in a cell, in a heading): with newlines folded, the
  text cannot start a block of its own.
- `code(text)`: `visible`, as an inline code span whose fence is longer than any backtick run
  inside it.
- `cell(text)`: Markdown already escaped, made safe for a table cell (`|` escaped).
- `json_safe(text)`: a JSON document with C1 controls and direction characters escaped as
  `\\uXXXX` (json.dumps already escapes C0 controls); still valid JSON with the same data.
- `terminal_safe(text)`: a whole Markdown document: every control character other than a
  newline made visible. The last step before Markdown is written.
- `json_loads(text)`: `json.loads` with lone UTF-16 surrogates (`"\\ud800"`) in any string
  replaced by U+FFFD, so the data can always be encoded as UTF-8. Every JSON the tool reads
  from a scanned app or project goes through it.

Lone surrogates are also a backstop in every function above: `visible`, `terminal_safe` and
`json_safe` replace them (as `\\uXXXX` text, or U+FFFD in JSON), so no output can fail to
encode as UTF-8.
"""

from __future__ import annotations

import json
import re
from typing import Any

# C0 (except tab and newline, folded separately), DEL, C1, and the Unicode bidirectional
# marks, embeddings, overrides and isolates (ALM, LRM, RLM, LRE..RLO, LRI..PDI).
# Lone UTF-16 surrogates last: they cannot be encoded as UTF-8.
_CONTROL = re.compile(
    r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069\ud800-\udfff]"
)
# The same, minus the C0 range json.dumps already escapes.
_JSON_UNSAFE = re.compile(r"[\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069\u2028\u2029]")
_NEWLINES = re.compile(r"[\t\n\r\u2028\u2029]+")
# ASCII punctuation with a meaning in CommonMark or GitHub Markdown inline text.
_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|~&!#{}])")
# GitHub autolinks bare URLs: escape the `:` of `scheme://` and the `.` after `www`.
_AUTOLINK = re.compile(r"(?<=[A-Za-z]):(?=//)|(?<=\bwww)\.", re.I)


def _escape(match: re.Match[str]) -> str:
    return f"\\u{ord(match.group(0)):04x}"


def visible(text: object) -> str:
    """One line of text with control and direction characters shown as \\uXXXX."""
    return _CONTROL.sub(_escape, _NEWLINES.sub(" ", str(text)))


def md(text: object) -> str:
    """Text that renders as itself in Markdown: no headings, links, HTML or emphasis. Bare
    URLs are broken up (`https\\://`, `www\\.`) so GitHub does not turn them into links."""
    return _AUTOLINK.sub(lambda m: "\\" + m.group(0), _MD_SPECIAL.sub(r"\\\1", visible(text)))


def code(text: object) -> str:
    """An inline code span holding `text` exactly (after `visible`)."""
    body = visible(text)
    runs = [len(r) for r in re.findall(r"`+", body)]
    fence = "`" * (max(runs, default=0) + 1)
    if body.startswith("`") or body.endswith("`") or not body.strip():
        body = f" {body} "
    return f"{fence}{body}{fence}"


def cell(text: str) -> str:
    """Already-escaped Markdown made safe for a table cell: pipes escaped (also inside code
    spans, as GitHub Markdown needs), no line breaks."""
    return re.sub(r"(?<!\\)\|", r"\\|", _NEWLINES.sub(" ", text))


_SURROGATE = re.compile(r"[\ud800-\udfff]")


def json_safe(text: str) -> str:
    return _JSON_UNSAFE.sub(_escape, _SURROGATE.sub("\ufffd", text))


def no_surrogates(value: Any) -> Any:
    """`value` (parsed JSON) with lone surrogates in every string, key included, replaced by
    U+FFFD."""
    if isinstance(value, str):
        return _SURROGATE.sub("\ufffd", value) if _SURROGATE.search(value) else value
    if isinstance(value, list):
        return [no_surrogates(v) for v in value]
    if isinstance(value, dict):
        return {no_surrogates(k): no_surrogates(v) for k, v in value.items()}
    return value


def json_loads(text: str) -> Any:
    """`json.loads`, with no lone surrogate left in the result."""
    return no_surrogates(json.loads(text))


def terminal_safe(text: str) -> str:
    """A multi-line document with every control character but the newline made visible."""
    return "\n".join(_CONTROL.sub(_escape, line.replace("\t", " ")) for line in text.split("\n"))


_URL = re.compile(
    r"https://[^\s<>\\`\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]+"
)
_HOST = re.compile(r"https://([^/?#]+)")


def link(url: str, label: str | None = None) -> str:
    """A Markdown link to an https URL, labelled with `label` or the URL's host. Anything that
    is not a plain https URL is shown as escaped text, never as a link."""
    if not _URL.fullmatch(url):
        return md(url)
    host = _HOST.match(url)
    text = label if label is not None else (host.group(1) if host else url)
    return f"[{md(text.removeprefix('www.'))}](<{url}>)"
