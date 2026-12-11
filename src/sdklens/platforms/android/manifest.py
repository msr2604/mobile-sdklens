"""Manifest signals that readytoship's Manifest model does not keep: every component name,
<meta-data> entries with their values, <queries>, and the version code.

They are read from readytoship's parsed element tree (binary XML in an APK, protobuf XML in an
App Bundle); this module only walks that tree.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from readytoship.android.formats import axml

from sdklens.core import REFERENCE, MetaData

COMPONENT_TAGS = ("activity", "activity-alias", "service", "receiver", "provider")
VERSION_CODE_ID = "0x0101021b"  # android:versionCode, when a shrinker removed the name
SPLIT_TYPES_ID = "0x0101064f"  # android:splitTypes, likewise
# <meta-data> that Google Play's bundletool adds to a base APK that cannot run without its
# split APKs (bundletool's AndroidManifest.META_DATA_KEY_SPLITS_REQUIRED).
SPLITS_REQUIRED_KEY = "com.android.vending.splits.required"

# Chunk types of Android binary XML (ResourceTypes.h).
_STRING_POOL = 0x0001
_RESOURCE_MAP = 0x0180
_START_ELEMENT = 0x0102
_ATTRIBUTE_SIZE = 20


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
    # The entries directly under <application>, in document order: the only ones Android puts
    # in ApplicationInfo.metaData, where SDKs read their settings. Also in `meta_data`.
    app_meta_data: list[MetaData] = field(default_factory=list)
    split_types: tuple[str, ...] = ()  # android:splitTypes: the kinds of split this APK is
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


def meta_data_text(value: axml.Value | None) -> str | None:
    """A <meta-data> value as text. Android keeps the value's type (a boolean, a number or
    text) and SDKs ask for a boolean, so the text "true" is not the boolean true: it is shown
    in quotes with a remark, and never equals a setting's documented "true" or "false"."""
    text = value_text(value)
    if (
        value is not None
        and text is not None
        and value.kind == axml.TYPE_STRING
        and text.strip().lower() in ("true", "false")
    ):
        return f'"{text}" (text, not a boolean: the SDK may not read it as {text.strip().lower()})'
    return text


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
            text = meta_data_text(value)
        found.append(MetaData(name, text, f"{location} {where}"))
    return found


def _list(text: str | None) -> tuple[str, ...]:
    """`base__abi,base__density` -> ("base__abi", "base__density")."""
    if not text or text == REFERENCE:
        return ()
    return tuple(part.strip() for part in text.split(",") if part.strip())


_POOL_HEADER = 28  # ResStringPool_header: chunk header (8) + five 32-bit fields


def string_pool_problem(data: bytes) -> str | None:
    """Why a binary manifest's string pool cannot be what a build tool wrote, else None.

    A string pool's header and its table of string offsets lie inside the pool's own chunk.
    The reader this module uses (readytoship's `read_string_pool`) checks the declared string
    count against the whole file only, so a manifest packed with tiny chunks marked as string
    pools, each claiming millions of strings, makes it build millions of numbers per chunk: a
    130 KB app then costs gigabytes and minutes. Call this first, and refuse such a manifest.
    The walk over the chunks is the one the reader does."""
    try:
        kind, pos, size = struct.unpack_from("<HHI", data, 0)
        end = min(size, len(data))
        while pos + 8 <= end:
            kind, header, chunk = struct.unpack_from("<HHI", data, pos)
            if chunk < 8 or pos + chunk > end:
                return None  # the reader stops here with its own error
            if kind == _STRING_POOL:
                if header < _POOL_HEADER or header > chunk:
                    return f"the string pool at {pos} has a header that does not fit its chunk"
                count = struct.unpack_from("<I", data, pos + 8)[0]
                if header + 4 * count > chunk:
                    return f"the string pool at {pos} claims {count} strings, more than it holds"
            pos += chunk
    except struct.error:
        return None
    return None


def shadowed_attributes(data: bytes) -> list[str]:
    """The names of attributes that an element of a binary manifest has twice: once with a
    resource id (android:name) and once without (a plain name="..."). Android reads manifest
    attributes by resource id, so it ignores the plain one; the parsed tree keys attributes by
    name and keeps whichever comes last. Such a manifest is not what a build tool writes."""
    names: set[str] = set()
    strings: list[str] = []
    ids: tuple[int, ...] = ()

    def label(index: int) -> str:
        text = strings[index] if index < len(strings) else ""
        if not text and index < len(ids):
            return axml.ANDROID_ATTR_IDS.get(ids[index], "")
        return text

    try:
        pos = struct.unpack_from("<H", data, 2)[0]
        end = min(struct.unpack_from("<I", data, 4)[0], len(data))
        while pos + 8 <= end:
            kind, header, size = struct.unpack_from("<HHI", data, pos)
            if size < 8 or pos + size > end:
                break
            if kind == _STRING_POOL:
                strings = axml.read_string_pool(data, pos)
            elif kind == _RESOURCE_MAP:
                ids = struct.unpack_from(f"<{(size - header) // 4}I", data, pos + header)
            elif kind == _START_ELEMENT:
                ext = pos + header
                start, step, count = struct.unpack_from("<HHH", data, ext + 8)
                step = step or _ATTRIBUTE_SIZE
                # Attributes lie inside their own chunk, so the work is bounded by the file.
                if step >= _ATTRIBUTE_SIZE and ext + start + count * step <= pos + size:
                    indexes = [
                        struct.unpack_from("<I", data, ext + start + i * step + 4)[0]
                        for i in range(count)
                    ]
                    with_id = {label(i) for i in indexes if i < len(ids)}
                    names.update(label(i) for i in indexes if i >= len(ids) and label(i) in with_id)
            pos += size
    except (struct.error, axml.AxmlError):
        pass
    names.discard("")
    return sorted(names)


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
        split_types=_list(_text(root, "splitTypes") or _text(root, SPLIT_TYPES_ID)),
    )
    for app in root.find_all("application"):
        entries = _meta_data(app, "<application>", location)
        tree.meta_data += entries
        tree.app_meta_data += entries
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
