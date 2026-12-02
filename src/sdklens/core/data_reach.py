"""Data reach: which kinds of personal data the app can reach, from the permissions it asks for.

The mapping lives in data/data_reach.toml, with a link to the page that defines each
permission. Static analysis cannot prove which SDK uses a permission (the build merges every
library's permissions into one manifest), so data reach is reported for the whole app.

iOS adds two sources. Info.plist usage descriptions (NSCameraUsageDescription...) play the part
of permissions and are app-level too. Privacy manifests (PrivacyInfo.xcprivacy) are per bundle:
when one lives inside an SDK's bundle, what it declares is attributed to that SDK.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from importlib import resources

from sdklens.core.app import Permission, PrivacyManifest

APP = "app"  # DataReach.attributed_to for reach that belongs to the whole app
BUNDLE_PREFIX = "bundle:"  # DataReach.attributed_to for a third-party bundle not in the registry

# DataReach.basis values
PERMISSION = "permission"  # an Android permission
USAGE_DESCRIPTION = "usage_description"  # an iOS Info.plist usage-description key
PRIVACY_MANIFEST = "privacy_manifest"  # a data type a privacy manifest declares

COLLECTED_SOURCE = (
    "https://developer.apple.com/documentation/bundleresources/app-privacy-configuration/"
    "nsprivacycollecteddatatypes/nsprivacycollecteddatatype"
)

APP_LEVEL_NOTE = (
    "Data reach comes from the permissions the whole app asks for. The build merges the "
    "permissions of every library into one manifest, so a scan of the finished app cannot "
    "tell which SDK uses which permission."
)

IOS_NOTE = (
    "Data reach comes from two places. Usage descriptions (NS...UsageDescription keys) are in "
    "the app's own Info.plist, so they belong to the whole app: a scan cannot tell which SDK "
    "asks for the permission. Privacy manifests are per bundle: an entry attributed to an SDK "
    "was declared by the SDK's own privacy manifest. Both say what can be reached or what is "
    "declared, not what is sent."
)


@dataclass(frozen=True, slots=True)
class Category:
    id: str
    label: str
    permissions: frozenset[str]
    prefixes: tuple[str, ...]
    sources: tuple[str, ...]
    ios_keys: frozenset[str] = frozenset()
    ios_sources: tuple[str, ...] = ()
    ios_collected: frozenset[str] = frozenset()

    def covers(self, permission: str) -> bool:
        return (
            permission in self.permissions
            or permission in self.ios_keys
            or (bool(self.prefixes) and permission.startswith(self.prefixes))
        )


@dataclass(frozen=True, slots=True)
class DataReach:
    """One kind of data the app can reach, and the permissions that give it.

    For a privacy-manifest declaration, `permissions` is empty, `declared` names the data
    types and `declared_in` the manifest."""

    category: str
    label: str
    permissions: tuple[Permission, ...]
    attributed_to: str  # APP, an SDK id, or BUNDLE_PREFIX + a bundle path
    sources: tuple[str, ...]
    basis: str = PERMISSION
    declared: tuple[str, ...] = ()
    declared_in: str | None = None


@cache
def categories() -> tuple[Category, ...]:
    text = resources.files("sdklens.core").joinpath("data/data_reach.toml").read_text("utf-8")
    return tuple(
        Category(
            id=c["id"],
            label=c["label"],
            permissions=frozenset(c.get("permissions", ())),
            prefixes=tuple(c.get("prefixes", ())),
            sources=tuple(c.get("sources", ())),
            ios_keys=frozenset(c.get("ios_keys", ())),
            ios_sources=tuple(c.get("ios_sources", ())),
            ios_collected=frozenset(c.get("ios_collected", ())),
        )
        for c in tomllib.loads(text)["category"]
    )


def data_reach(
    permissions: Iterable[Permission], platform: str = "android"
) -> tuple[DataReach, ...]:
    """The data categories the given permissions (or iOS usage descriptions) reach, in the
    order of the mapping file."""
    given = list(permissions)
    ios = platform == "ios"
    found: list[DataReach] = []
    for category in categories():
        matched = tuple(p for p in given if category.covers(p.name))
        if matched:
            found.append(
                DataReach(
                    category.id,
                    category.label,
                    matched,
                    APP,
                    category.ios_sources if ios else category.sources,
                    USAGE_DESCRIPTION if ios else PERMISSION,
                )
            )
    return tuple(found)


def declared_reach(manifest: PrivacyManifest, attributed_to: str) -> tuple[DataReach, ...]:
    """The data categories a privacy manifest declares it collects. Data types sdklens does
    not know go under the "other_data" category, with their names kept."""
    by_category: dict[str, list[str]] = {}
    known = categories()
    other = next(c for c in known if c.id == "other_data")
    for item in manifest.collected:
        category = next((c for c in known if item.type in c.ios_collected), other)
        types = by_category.setdefault(category.id, [])
        if item.type not in types:
            types.append(item.type)
    return tuple(
        DataReach(
            c.id,
            c.label,
            (),
            attributed_to,
            (COLLECTED_SOURCE,),
            PRIVACY_MANIFEST,
            tuple(by_category[c.id]),
            manifest.location,
        )
        for c in known
        if c.id in by_category
    )
