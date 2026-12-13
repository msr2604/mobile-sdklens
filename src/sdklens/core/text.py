"""Safe text for the outputs (Markdown escaping is in sdklens.reports.common.markdown).
Strings from a scanned app (file names, package names, manifest
values, plist keys) and from a registry folder given with `--registry` are not trusted: they
must not add Markdown structure (headings, links, HTML, table cells), and must not reach a
terminal as control sequences (ANSI/OSC escapes) or reorder what is shown (Unicode direction
overrides).

- `escape_controls(text)`: control and direction characters shown as `\\uXXXX`; newlines and tabs
  folded to a space. For any one-line text.
- `json_safe(text)`: a JSON document with C1 controls and direction characters escaped as
  `\\uXXXX` (json.dumps already escapes C0 controls); still valid JSON with the same data.
- `terminal_safe(text)`: a whole Markdown document: every control character other than a
  newline made visible. The last step before Markdown is written.
- `json_loads(text)`: `json.loads` with lone UTF-16 surrogates (`"\\ud800"`) in any string
  replaced by U+FFFD, so the data can always be encoded as UTF-8. Every JSON the tool reads
  from a scanned app or project goes through it.

Lone surrogates are also a backstop in every function above: `escape_controls`, `terminal_safe` and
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
NEWLINES = re.compile(r"[\t\n\r\u2028\u2029]+")


def _escape(match: re.Match[str]) -> str:
    return f"\\u{ord(match.group(0)):04x}"


def escape_controls(text: object) -> str:
    """One line of text with control and direction characters shown as \\uXXXX."""
    return _CONTROL.sub(_escape, NEWLINES.sub(" ", str(text)))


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
