"""Builds tiny synthetic apps for the tests: DEX files, binary and protobuf manifests, APKs and
App Bundles. Nothing here is a real app; every file is a few hundred bytes."""

from __future__ import annotations

import struct
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

# --- DEX --------------------------------------------------------------------------------------


def _uleb128(n: int) -> bytes:
    out = bytearray()
    while True:
        byte, n = n & 0x7F, n >> 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def descriptor(class_name: str) -> str:
    """com.example.Foo -> Lcom/example/Foo;"""
    return "L" + class_name.replace(".", "/") + ";"


def dex(
    defined: Sequence[str],
    referenced: Sequence[str] = (),
    version: bytes = b"035",
    extra_types: Sequence[str] = (),
) -> bytes:
    """A DEX file that defines the `defined` classes and only references the others.
    `extra_types` are raw descriptors (arrays, primitives) added to the type list."""
    types = [descriptor(c) for c in [*defined, *referenced]] + list(extra_types)
    strings = list(dict.fromkeys(types))
    header_size = 0x78 if version == b"041" else 0x70
    string_ids_off = header_size
    type_ids_off = string_ids_off + 4 * len(strings)
    class_defs_off = type_ids_off + 4 * len(types)
    data_off = class_defs_off + 32 * len(defined)
    data = bytearray()
    string_offsets = []
    for s in strings:
        string_offsets.append(data_off + len(data))
        data += _uleb128(len(s)) + s.encode() + b"\0"
    size = data_off + len(data)
    header = bytearray(header_size)
    header[0:8] = b"dex\n" + version + b"\0"
    struct.pack_into("<II", header, 32, size, header_size)
    struct.pack_into("<I", header, 40, 0x12345678)
    struct.pack_into("<II", header, 56, len(strings), string_ids_off)
    struct.pack_into("<II", header, 64, len(types), type_ids_off)
    struct.pack_into("<II", header, 88, 3, 0)  # three method ids, table not read
    struct.pack_into("<II", header, 96, len(defined), class_defs_off if defined else 0)
    if version == b"041":
        struct.pack_into("<II", header, 0x70, size, 0)
    body = bytearray()
    body += b"".join(struct.pack("<I", off) for off in string_offsets)
    body += b"".join(struct.pack("<I", strings.index(t)) for t in types)
    for i in range(len(defined)):
        body += struct.pack("<I", i) + b"\0" * 28
    return bytes(header + body + data)


# --- manifests --------------------------------------------------------------------------------


@dataclass
class El:
    """An XML element for the manifest builders. Attribute values: str, bool or int; a str
    starting with "@" becomes a resource reference."""

    tag: str
    attrs: dict[str, str | bool | int] = field(default_factory=dict)
    children: list[El] = field(default_factory=list)


def manifest_tree(
    package: str = "com.example.app",
    components: Sequence[tuple[str, str]] = (),
    app_meta: dict[str, str | bool | int] | None = None,
    permissions: Sequence[str] = (),
    queries: Sequence[str] = (),
    split: str | None = None,
    app_class: str | None = None,
    launcher: str | None = ".MainActivity",
) -> El:
    """A typical manifest: application with meta-data and components, permissions, queries."""
    app = El("application", {"name": app_class} if app_class else {})
    for name, value in (app_meta or {}).items():
        app.children.append(El("meta-data", {"name": name, "value": value}))
    if launcher and split is None:
        intent = El(
            "intent-filter",
            {},
            [
                El("action", {"name": "android.intent.action.MAIN"}),
                El("category", {"name": "android.intent.category.LAUNCHER"}),
            ],
        )
        app.children.append(El("activity", {"name": launcher}, [intent]))
    for tag, name in components:
        app.children.append(El(tag, {"name": name}))
    root_attrs: dict[str, str | bool | int] = {
        "package": package,
        "versionCode": 42,
        "versionName": "1.2.3",
    }
    if split:
        root_attrs["split"] = split
    children = [El("uses-sdk", {"minSdkVersion": 24, "targetSdkVersion": 35})]
    children += [El("uses-permission", {"name": p}) for p in permissions]
    if queries:
        children.append(El("queries", {}, [El("package", {"name": q}) for q in queries]))
    children.append(app)
    return El("manifest", root_attrs, children)


def axml(root: El) -> bytes:
    """Android binary XML for the tree (string pool in UTF-8, no resource map)."""
    strings: list[str] = []

    def index(text: str) -> int:
        if text not in strings:
            strings.append(text)
        return strings.index(text)

    chunks = bytearray()

    def visit(el: El) -> None:
        name = index(el.tag)
        attrs = b""
        for key, value in el.attrs.items():
            key_idx = index(key)
            if isinstance(value, bool):
                raw, kind, data = 0xFFFFFFFF, 0x12, 0xFFFFFFFF if value else 0
            elif isinstance(value, int):
                raw, kind, data = 0xFFFFFFFF, 0x10, value
            elif value.startswith("@"):
                raw, kind, data = 0xFFFFFFFF, 0x01, 0x7F010001
            else:
                raw = index(value)
                kind, data = 0x03, raw
            attrs += struct.pack("<IIIHBBI", 0xFFFFFFFF, key_idx, raw, 8, 0, kind, data)
        ext = struct.pack("<IIHHHHHH", 0xFFFFFFFF, name, 20, 20, len(el.attrs), 0, 0, 0)
        body = ext + attrs
        chunks.extend(struct.pack("<HHIII", 0x0102, 16, 16 + len(body), 1, 0xFFFFFFFF) + body)
        for child in el.children:
            visit(child)
        end = struct.pack("<II", 0xFFFFFFFF, name)
        chunks.extend(struct.pack("<HHIII", 0x0103, 16, 16 + len(end), 1, 0xFFFFFFFF) + end)

    visit(root)
    encoded = [s.encode() for s in strings]
    offsets, blob = [], bytearray()
    for s in encoded:
        offsets.append(len(blob))
        blob += bytes([len(s), len(s)]) + s + b"\0"  # strings here are all < 128 bytes
    while len(blob) % 4:
        blob += b"\0"
    pool_header = 28
    strings_start = pool_header + 4 * len(offsets)
    pool_size = strings_start + len(blob)
    pool = struct.pack(
        "<HHIIIIII", 0x0001, pool_header, pool_size, len(strings), 0, 1 << 8, strings_start, 0
    )
    pool += b"".join(struct.pack("<I", o) for o in offsets) + bytes(blob)
    body = pool + bytes(chunks)
    return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body


def pb(number: int, value: int | bytes) -> bytes:
    """One protobuf field: a varint for ints, length-delimited for bytes."""
    if isinstance(value, int):
        return _uleb128(number << 3) + _uleb128(value)
    return _uleb128(number << 3 | 2) + _uleb128(len(value)) + value


def proto_xml(root: El) -> bytes:
    """aapt2's protobuf XmlNode for the tree, as App Bundles store manifests."""

    def element(el: El) -> bytes:
        out = pb(3, el.tag.encode())
        for key, value in el.attrs.items():
            attr = pb(2, key.encode())
            if isinstance(value, bool):
                attr += pb(6, pb(7, pb(8, int(value))))  # Item.prim.boolean
            elif isinstance(value, int):
                attr += pb(6, pb(7, pb(6, value)))  # Item.prim.int_decimal
            elif value.startswith("@"):
                attr += pb(6, pb(1, pb(2, 0x7F010001)))  # Item.ref.id
            else:
                attr += pb(3, value.encode())
            out += pb(4, attr)
        for child in el.children:
            out += pb(5, pb(1, element(child)))
        return out

    return pb(1, element(root))


# --- archives -----------------------------------------------------------------------------


def apk(path: Path, manifest: El, files: dict[str, bytes] | None = None) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("AndroidManifest.xml", axml(manifest), zipfile.ZIP_DEFLATED)
        for name, data in (files or {}).items():
            zf.writestr(name, data, zipfile.ZIP_DEFLATED)
    return path


def aab(path: Path, manifest: El, files: dict[str, bytes] | None = None) -> Path:
    """An App Bundle: base/manifest/AndroidManifest.xml in protobuf XML, plus `files`."""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("base/manifest/AndroidManifest.xml", proto_xml(manifest))
        zf.writestr("BundleConfig.pb", b"")
        for name, data in (files or {}).items():
            zf.writestr(name, data, zipfile.ZIP_DEFLATED)
    return path
