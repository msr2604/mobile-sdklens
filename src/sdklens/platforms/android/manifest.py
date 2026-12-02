"""Manifest signals that readytoship's Manifest model does not keep: every component name,
<meta-data> entries with their values, <queries>, and the version code.

They are read from readytoship's parsed element tree (binary XML in an APK, protobuf XML in an
App Bundle); this module only walks that tree.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from readytoship.android.formats import axml

from sdklens.core import REFERENCE, MetaData

COMPONENT_TAGS = ("activity", "activity-alias", "service", "receiver", "provider")
VERSION_CODE_ID = "0x0101021b"  # android:versionCode, when a shrinker removed the name


@dataclass
class ManifestTree:
    """What one AndroidManifest.xml holds, beyond readytoship's model."""

    package: str
    split: str | None
    version_name: str | None
    version_code: str | None
    location: str = "AndroidManifest.xml"  # where the manifest is, for the evidence
    components: list[tuple[str, str]] = field(default_factory=list)  # (tag, full class name)
    meta_data: list[MetaData] = field(default_factory=list)
    query_packages: list[str] = field(default_factory=list)
    query_providers: list[str] = field(default_factory=list)


def value_text(value: axml.Value | None) -> str | None:
    """An attribute value as text: "true", "42", "abc", or REFERENCE for @resource values."""
    if value is None:
        return None
    if value.is_reference:
        return REFERENCE
    if value.kind == axml.TYPE_BOOLEAN:
        return "true" if value.as_bool() else "false"
    if value.raw is not None:
        return value.raw
    if value.kind in (axml.TYPE_INT_DEC, axml.TYPE_INT_HEX):
        return str(value.as_int())
    if value.kind == axml.TYPE_FLOAT:
        return f"{value.as_float():g}"
    return None


def full_name(name: str, package: str) -> str:
    """Android's rule for class names in a manifest: ".Foo" and "Foo" are relative to the
    package; anything with a dot inside is already complete."""
    if name.startswith("."):
        return package + name
    if "." not in name and package:
        return f"{package}.{name}"
    return name


def _text(el: axml.Element, name: str) -> str | None:
    return value_text(el.attrs.get(name))


def _meta_data(el: axml.Element, where: str, location: str) -> list[MetaData]:
    found = []
    for entry in el.find_all("meta-data"):
        name = _text(entry, "name")
        if not name or name == REFERENCE:
            continue
        value = entry.attrs.get("value")
        if value is None and "resource" in entry.attrs:
            text: str | None = REFERENCE
        else:
            text = value_text(value)
        found.append(MetaData(name, text, f"{location} {where}"))
    return found


def read_tree(root: axml.Element, location: str = "AndroidManifest.xml") -> ManifestTree:
    """The signals in one parsed manifest. `location` names the file in the evidence."""
    package = _text(root, "package") or ""
    code = root.attrs.get("versionCode") or root.attrs.get(VERSION_CODE_ID)
    tree = ManifestTree(
        package=package,
        split=_text(root, "split"),
        version_name=_text(root, "versionName"),
        version_code=value_text(code),
        location=location,
    )
    for app in root.find_all("application"):
        tree.meta_data += _meta_data(app, "<application>", location)
        for tag in COMPONENT_TAGS:
            for el in app.find_all(tag):
                raw = _text(el, "name")
                if not raw or raw == REFERENCE:
                    continue
                name = full_name(raw, package)
                tree.components.append((tag, name))
                tree.meta_data += _meta_data(el, f"<{tag} {name}>", location)
    for queries in root.find_all("queries"):
        for el in queries.find_all("package"):
            wanted = _text(el, "name")
            if wanted and wanted != REFERENCE:
                tree.query_packages.append(wanted)
        for el in queries.find_all("provider"):
            authorities = _text(el, "authorities") or ""
            tree.query_providers += [a for a in authorities.split(";") if a and a != REFERENCE]
    return tree
