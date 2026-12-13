"""A small JSON Schema checker for the output schema: the keywords it uses (`type`,
`properties`, `required`, `additionalProperties`, `items`, `enum`, `const`) and nothing else.
The standard library has no JSON Schema validator, and sdklens adds no dependency for tests."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

SCHEMA = Path(__file__).parent.parent / "src/sdklens/reports/scan/data/output.schema.json"

_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}
KNOWN = {
    "$schema", "$id", "title", "description", "type", "properties", "required",
    "additionalProperties", "items", "enum", "const",
}  # fmt: skip


@cache
def schema() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(SCHEMA.read_text(encoding="utf-8"))
    return loaded


def _is(value: object, name: str) -> bool:
    if isinstance(value, bool) and name in ("integer", "number"):
        return False
    return isinstance(value, _TYPES[name])


def errors(value: object, node: dict[str, Any], path: str = "$") -> list[str]:
    unknown = set(node) - KNOWN
    if unknown:
        return [f"{path}: schema uses unsupported keywords {sorted(unknown)}"]
    out: list[str] = []
    types = node.get("type")
    if types is not None:
        names = [types] if isinstance(types, str) else list(types)
        if not any(_is(value, n) for n in names):
            return [f"{path}: {type(value).__name__} is not {'/'.join(names)}"]
    if "const" in node and value != node["const"]:
        out.append(f"{path}: {value!r} is not {node['const']!r}")
    if "enum" in node and value not in node["enum"]:
        out.append(f"{path}: {value!r} is not one of {node['enum']}")
    if isinstance(value, dict):
        props: dict[str, Any] = node.get("properties", {})
        out += [f"{path}: missing {k!r}" for k in node.get("required", []) if k not in value]
        extra = node.get("additionalProperties", True)
        for key, item in value.items():
            if key in props:
                out += errors(item, props[key], f"{path}.{key}")
            elif extra is False:
                out.append(f"{path}: {key!r} is not in the schema")
            elif isinstance(extra, dict):
                out += errors(item, extra, f"{path}.{key}")
    if isinstance(value, list) and isinstance(node.get("items"), dict):
        for i, item in enumerate(value):
            out += errors(item, node["items"], f"{path}[{i}]")
    return out


def check(doc: object) -> None:
    found = errors(doc, schema())
    assert not found, "JSON output does not match the schema:\n" + "\n".join(found[:20])
