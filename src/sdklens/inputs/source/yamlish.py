"""A small YAML subset reader for lock files and pubspec.yaml. Standard library only.

It reads block mappings and sequences by indentation, `- key: value` items, plain, single- and
double-quoted scalars, `#` comments, empty flow collections (`{}`, `[]`), simple one-line flow
collections (`[a, b]`, `{a: 1}`) and block scalars (`|`, `>`), which are kept as text. Every
scalar stays a string. Anchors, aliases, tags and multi-document files are not supported: the
files sdklens reads (pubspec.yaml, pubspec.lock, Podfile.lock, pnpm-lock.yaml, yarn berry
yarn.lock) do not use them. It raises YamlError on anything it cannot read, including
nesting deeper than MAX_DEPTH levels (real lock files nest a handful).
"""

from __future__ import annotations

from typing import Any

MAX_DEPTH = 64  # nested mappings, sequences and flow collections, at most


class YamlError(ValueError):
    pass


def _strip_comment(line: str) -> str:
    """The line without a trailing `# comment` (a # at the start or after a space, outside
    quotes)."""
    quote: str | None = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'" and (i == 0 or line[i - 1] in " -:[{,"):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _unquote(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        body = text[1:-1]
        return (
            body.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
        )
    if len(text) >= 2 and text[0] == text[-1] == "'":
        return text[1:-1].replace("''", "'")
    return text


def _split_flow(body: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    quote: str | None = None
    start = 0
    for i, ch in enumerate(body):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(body[start:i])
            start = i + 1
    parts.append(body[start:])
    return [p.strip() for p in parts if p.strip()]


def _scalar(text: str, depth: int = 0) -> Any:
    text = text.strip()
    if text in ("", "~", "null"):
        return None
    if text[0] in "[{" and depth >= MAX_DEPTH:
        raise YamlError(f"flow collections nested more than {MAX_DEPTH} levels")
    if text.startswith("[") and text.endswith("]"):
        return [_scalar(p, depth + 1) for p in _split_flow(text[1:-1])]
    if text.startswith("{") and text.endswith("}"):
        out: dict[str, Any] = {}
        for part in _split_flow(text[1:-1]):
            key, value = _split_key(part)
            if key is None:
                raise YamlError(f"cannot read flow mapping entry {part!r}")
            out[key] = _scalar(value, depth + 1)
        return out
    return _unquote(text)


def _split_key(content: str) -> tuple[str | None, str]:
    """`key: value` -> (key, value). A colon counts when a space or the end follows it, outside
    quotes. Returns (None, content) when the line is not a mapping entry."""
    quote: str | None = None
    for i, ch in enumerate(content):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in "\"'" and i == 0:
            quote = ch
        elif ch == ":" and (i + 1 == len(content) or content[i + 1] in " \t"):
            return _unquote(content[:i]), content[i + 1 :].strip()
    return None, content


class _Parser:
    def __init__(self, text: str) -> None:
        self.lines: list[tuple[int, str, int]] = []  # (indent, content, line number)
        raw = text.splitlines()
        i = 0
        while i < len(raw):
            line = raw[i]
            if "\t" in line[: len(line) - len(line.lstrip())]:
                raise YamlError(f"line {i + 1}: tab in indentation")
            content = _strip_comment(line)
            stripped = content.strip()
            if stripped and stripped not in ("---", "..."):
                self.lines.append((len(content) - len(content.lstrip()), stripped, i + 1))
            i += 1
        self.pos = 0
        self.depth = 0

    def parse(self) -> Any:
        if not self.lines:
            return None
        value = self._block(self.lines[0][0])
        if self.pos < len(self.lines):
            raise YamlError(f"line {self.lines[self.pos][2]}: unexpected indentation")
        return value

    def _block(self, indent: int) -> Any:
        _, content, _ = self.lines[self.pos]
        if content == "-" or content.startswith("- "):
            return self._sequence(indent)
        return self._mapping(indent)

    def _enter(self) -> None:
        if self.depth >= MAX_DEPTH:
            number = self.lines[min(self.pos, len(self.lines) - 1)][2]
            raise YamlError(f"line {number}: nested more than {MAX_DEPTH} levels")
        self.depth += 1

    def _block_scalar(self, indent: int) -> str:
        parts = []
        while self.pos < len(self.lines) and self.lines[self.pos][0] > indent:
            parts.append(self.lines[self.pos][1])
            self.pos += 1
        return "\n".join(parts)

    def _value_after(self, rest: str, indent: int) -> Any:
        """The value of a `key:` or `-` whose inline part is `rest`."""
        if rest in ("|", ">", "|-", ">-", "|+", ">+"):
            return self._block_scalar(indent)
        if rest:
            return _scalar(rest)
        if self.pos < len(self.lines):
            next_indent, next_content, _ = self.lines[self.pos]
            if next_indent > indent:
                return self._block(next_indent)
            if next_indent == indent and (next_content == "-" or next_content.startswith("- ")):
                return self._sequence(indent)  # a list at the key's own indentation
        return None

    def _mapping(self, indent: int) -> dict[str, Any]:
        self._enter()
        out: dict[str, Any] = {}
        while self.pos < len(self.lines):
            line_indent, content, number = self.lines[self.pos]
            if line_indent < indent:
                break
            if line_indent > indent:
                raise YamlError(f"line {number}: unexpected indentation")
            if content == "-" or content.startswith("- "):
                break  # a sequence at the same level ends this mapping (compact lists)
            key, rest = _split_key(content)
            if key is None:
                raise YamlError(f"line {number}: expected `key: value`")
            self.pos += 1
            out[key] = self._value_after(rest, indent)
        self.depth -= 1
        return out

    def _sequence(self, indent: int) -> list[Any]:
        self._enter()
        out: list[Any] = []
        while self.pos < len(self.lines):
            line_indent, content, number = self.lines[self.pos]
            if line_indent != indent or not (content == "-" or content.startswith("- ")):
                if line_indent > indent:
                    raise YamlError(f"line {number}: unexpected indentation")
                break
            rest = content[1:].strip()
            key, _ = _split_key(rest)
            if key is not None:
                # `- key: value`: a mapping whose keys line up with `key`.
                offset = len(content) - len(content[1:].lstrip()) if rest else 2
                self.lines[self.pos] = (indent + offset, rest, number)
                out.append(self._mapping(indent + offset))
            else:
                self.pos += 1
                out.append(self._value_after(rest, indent))
        self.depth -= 1
        return out


def loads(text: str) -> Any:
    """The document's value: dicts, lists and strings (None for empty values)."""
    return _Parser(text).parse()
