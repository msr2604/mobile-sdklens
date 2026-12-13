"""Markdown that shows untrusted text as plain text (see sdklens.core.text for why).

- `md(text)`: `escape_controls`, then Markdown punctuation escaped, so it renders as plain
  text. It is for inline use (after a list marker, in a cell, in a heading): with newlines
  folded, the text cannot start a block of its own.
- `code(text)`: `escape_controls`, as an inline code span whose fence is longer than any
  backtick run inside it.
- `cell(text)`: Markdown already escaped, made safe for a table cell (`|` escaped).
- `link(url, label)`: a link to a plain https URL; anything else is escaped text.
"""

from __future__ import annotations

import re

from sdklens.core import NEWLINES, escape_controls

# ASCII punctuation with a meaning in CommonMark or GitHub Markdown inline text.
_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|~&!#{}])")
# GitHub autolinks bare URLs: escape the `:` of `scheme://` and the `.` after `www`.
_AUTOLINK = re.compile(r"(?<=[A-Za-z]):(?=//)|(?<=\bwww)\.", re.I)


def md(text: object) -> str:
    """Text that renders as itself in Markdown: no headings, links, HTML or emphasis. Bare
    URLs are broken up (`https\\://`, `www\\.`) so GitHub does not turn them into links."""
    return _AUTOLINK.sub(
        lambda m: "\\" + m.group(0), _MD_SPECIAL.sub(r"\\\1", escape_controls(text))
    )


def code(text: object) -> str:
    """An inline code span holding `text` exactly (after `escape_controls`)."""
    body = escape_controls(text)
    runs = [len(r) for r in re.findall(r"`+", body)]
    fence = "`" * (max(runs, default=0) + 1)
    if body.startswith("`") or body.endswith("`") or not body.strip():
        body = f" {body} "
    return f"{fence}{body}{fence}"


def cell(text: str) -> str:
    """Already-escaped Markdown made safe for a table cell: pipes escaped (also inside code
    spans, as GitHub Markdown needs), no line breaks."""
    return re.sub(r"(?<!\\)\|", r"\\|", NEWLINES.sub(" ", text))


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
