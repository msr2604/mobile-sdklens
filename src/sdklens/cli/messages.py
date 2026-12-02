"""Messages to the terminal (stderr)."""

from __future__ import annotations

import re
import sys

# C0 and C1 control characters (ESC among them) and Unicode direction overrides: text from
# the scanned input that reaches the terminal (file names in messages) must not move the
# cursor, set the title or reorder what is shown.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def visible(text: str) -> str:
    """`text` with control characters shown as \\xNN escapes."""
    return _CONTROL.sub(lambda m: f"\\x{ord(m.group(0)):02x}", text)


def say(message: str) -> None:
    """A message to stderr, prefixed `sdklens:`, with control characters made visible."""
    print(f"sdklens: {visible(message)}", file=sys.stderr)
