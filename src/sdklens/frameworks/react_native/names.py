"""npm package names in the text of a React Native bundle: the strings of a Hermes file, or a
plain JavaScript bundle.

Two kinds of evidence, kept apart:

- Module paths, `node_modules/<name>/` or `node_modules/@scope/name/`: Metro keeps them for
  assets (images, fonts) in release bundles too, and for every module in development bundles.
  The path names the package exactly, so these are strong (NPM_PACKAGE).
- Package names inside other strings, mostly error messages ("Please check the
  react-native-screens README"). They are weak (STRING): a message may name a package to tell
  the developer to install it. Known false leads are skipped: React Native's own messages about
  modules moved out of it, "Cannot find module" messages, and the keys of `package.json`
  dependency lists that some libraries bundle.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

_NAME = r"(?:@[a-z0-9~][a-z0-9._~-]*/)?[a-z0-9~][a-z0-9._~-]*"
NODE_MODULES = re.compile(r"node_modules/(" + _NAME + r")(?=/|$|[\"'])")
# Scoped names and react-native-* names in text; not part of a longer path or word.
IN_TEXT = re.compile(
    r"(?<![\w@/.$~-])"
    r"(@[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*[a-z0-9]|react-native-[a-z0-9][a-z0-9-]*[a-z0-9])"
    r"(?![\w~-])"
)
_VALID = re.compile(r"(?:@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")
MAX_NAME = 214  # npm's limit

# Text around a name that means it may not be a dependency of the app: a message telling the
# developer to install, update or replace a package, a failed require, a dependency list.
_BEFORE_END = (
    "Cannot find module '",  # a require that failed when the bundle was built
    "install the deprecated '",  # React Native: modules moved out of the core
    "Please upgrade to use either '",
    "try installing '",
    "Please use newer version of ",
)
_BEFORE_ANY = ("Please update ",)  # "Please update @x/a, @x/b and @x/c to version ..."
_AFTER = (
    "' instead of 'react-native'",  # React Native: "It can now be installed ... from 'x' ..."
    " is required",  # "react-native-x is required in order to use ..."
    '":',  # a key of a bundled package.json dependency list: "name":"^1.0"
    "':",
)
_CONTEXT = 80

# Packages that are React Native itself, or names React Native uses that are not packages.
FRAMEWORK_SCOPES = ("@react-native/",)
FRAMEWORK_NAMES = frozenset({"react-native", "react"})
# React's renderer name, a GitHub organisation, a performance entry type.
NOT_PACKAGES = frozenset({"react-native-renderer", "react-native-community", "react-native-mark"})
# Build and type-checking tools: never in the app even when a string names them.
TOOL_SCOPES = ("@babel/", "@types/", "@jest/", "@typescript-eslint/", "@rollup/")


def valid(name: str) -> bool:
    return len(name) <= MAX_NAME and _VALID.fullmatch(name) is not None


def is_framework(name: str) -> bool:
    return name in FRAMEWORK_NAMES or name.startswith(FRAMEWORK_SCOPES)


def _skip(name: str) -> bool:
    return name in NOT_PACKAGES or name.startswith(TOOL_SCOPES) or not valid(name)


@dataclass
class Names:
    """Package names seen, each with an example of the text it was seen in."""

    paths: dict[str, str] = field(default_factory=dict)  # from node_modules paths
    texts: dict[str, str] = field(default_factory=dict)  # from other text (weak)

    def add_text(self, text: str) -> None:
        for m in NODE_MODULES.finditer(text):
            name = m.group(1)
            if valid(name):
                self.paths.setdefault(name, _excerpt(text, m.start(), m.end()))
        for m in IN_TEXT.finditer(text):
            name = m.group(1)
            if name in self.paths or name in self.texts or _skip(name):
                continue
            before = _plain(text[max(0, m.start() - _CONTEXT) : m.start()])
            after = _plain(text[m.end() : m.end() + _CONTEXT])
            if (
                before.endswith(_BEFORE_END)
                or any(b in before for b in _BEFORE_ANY)
                or after.startswith(_AFTER)
            ):
                continue
            self.texts[name] = _excerpt(text, m.start(), m.end())

    def add_all(self, texts: Iterable[str]) -> None:
        for text in texts:
            if "node_modules/" in text or "react-native-" in text or "@" in text:
                self.add_text(text)
        # A name seen in a path is strong; drop it from the weak list.
        for name in self.paths:
            self.texts.pop(name, None)


def _plain(context: str) -> str:
    """Quotes as they are in source, so the phrases above match: \\' and ` become '."""
    return context.replace("\\'", "'").replace("`", "'")


def _excerpt(text: str, start: int, end: int) -> str:
    """A short, single-line piece of the text around a match, for people to check."""
    piece = text[max(0, start - 30) : end + 30]
    piece = " ".join(piece.split())
    return piece if len(piece) <= 120 else piece[:117] + "..."
