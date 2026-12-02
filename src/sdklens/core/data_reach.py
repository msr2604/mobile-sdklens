"""Data reach: which kinds of personal data the app can reach, from the permissions it asks for.

The mapping lives in data/data_reach.toml, with a link to the page that defines each
permission. Static analysis cannot prove which SDK uses a permission (the build merges every
library's permissions into one manifest), so data reach is reported for the whole app.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from importlib import resources

from sdklens.core.app import Permission

APP = "app"  # DataReach.attributed_to for reach that belongs to the whole app

APP_LEVEL_NOTE = (
    "Data reach comes from the permissions the whole app asks for. The build merges the "
    "permissions of every library into one manifest, so a scan of the finished app cannot "
    "tell which SDK uses which permission."
)


@dataclass(frozen=True, slots=True)
class Category:
    id: str
    label: str
    permissions: frozenset[str]
    prefixes: tuple[str, ...]
    sources: tuple[str, ...]

    def covers(self, permission: str) -> bool:
        return permission in self.permissions or permission.startswith(self.prefixes)


@dataclass(frozen=True, slots=True)
class DataReach:
    """One kind of data the app can reach, and the permissions that give it."""

    category: str
    label: str
    permissions: tuple[Permission, ...]
    attributed_to: str  # APP, or an SDK id when that is clear from the app
    sources: tuple[str, ...]


@cache
def categories() -> tuple[Category, ...]:
    text = resources.files("sdklens.core").joinpath("data/data_reach.toml").read_text("utf-8")
    return tuple(
        Category(
            id=c["id"],
            label=c["label"],
            permissions=frozenset(c.get("permissions", ())),
            prefixes=tuple(c.get("prefixes", ())),
            sources=tuple(c["sources"]),
        )
        for c in tomllib.loads(text)["category"]
    )


def data_reach(permissions: Iterable[Permission]) -> tuple[DataReach, ...]:
    """The data categories the given permissions reach, in the order of the mapping file."""
    given = list(permissions)
    found: list[DataReach] = []
    for category in categories():
        matched = tuple(p for p in given if category.covers(p.name))
        if matched:
            found.append(DataReach(category.id, category.label, matched, APP, category.sources))
    return tuple(found)
