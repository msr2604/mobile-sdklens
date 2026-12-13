"""Draft the JSON output schema from sample documents, for a person to review.

    SDKLENS_SCHEMA_SAMPLES=samples.jsonl python -m pytest -q
    python tests/infer_schema.py samples.jsonl docs/examples/example-weather.json > draft.json

Every key seen in every sample is required; a key seen in only some is optional; objects allow
no other keys. Objects at MAPS paths are maps (any key, values of one shape). The draft is a
start: read it, then copy it to src/sdklens/reports/scan/data/output.schema.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Objects whose keys are data (ids, categories, counts by name), not field names.
MAPS = {
    "$.summary.by_category",
    "$.summary.by_confidence",
    "$.findings[].signal_counts",
    "$.source.dependency_counts",
}

# Lists whose items have one shape: their samples are merged.
SAME_SHAPE = [
    [
        "$.reports.origin.sdks[].countries",
        "$.reports.origin.sdks[].reported",
        "$.reports.origin.sdks[].other_entities",
        "$.reports.origin.sdks[].historical",
    ],
    ["$.reports.kids.sdks", "$.reports.kids.other_sdks"],
    [
        "$.findings[].evidence",
        "$.ad_networks[].evidence",
        "$.age_signals[].evidence",
        "$.entitlements",
        "$.unmatched.bundles",
        "$.source.sdks[].evidence",
        "$.frameworks[].packages[].evidence",
    ],
]
# A field seen only as null is a string or null, unless named here.
NULL_TYPES = {"$.permissions[].max_sdk": ["integer", "null"]}

_NAMES = {dict: "object", list: "array", str: "string", bool: "boolean", type(None): "null"}


def _type(value: object) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return _NAMES[type(value)]


class Node:
    def __init__(self) -> None:
        self.types: set[str] = set()
        self.props: dict[str, Node] = {}
        self.seen: dict[str, int] = {}
        self.objects = 0
        self.items: Node | None = None
        self.values: Node | None = None  # for maps

    def add(self, value: object, path: str) -> None:
        kind = _type(value)
        self.types.add("number" if kind == "integer" and "number" in self.types else kind)
        if isinstance(value, dict):
            if path in MAPS:
                self.values = self.values or Node()
                for item in value.values():
                    self.values.add(item, f"{path}.*")
                return
            self.objects += 1
            for key, item in value.items():
                self.seen[key] = self.seen.get(key, 0) + 1
                self.props.setdefault(key, Node()).add(item, f"{path}.{key}")
        elif isinstance(value, list):
            self.items = self.items or Node()
            for item in value:
                self.items.add(item, f"{path}[]")

    def merge(self, other: Node) -> None:
        self.types |= other.types
        self.objects += other.objects
        for key, count in other.seen.items():
            self.seen[key] = self.seen.get(key, 0) + count
        for key, node in other.props.items():
            if key in self.props:
                self.props[key].merge(node)
            else:
                self.props[key] = node
        for name in ("items", "values"):
            mine, theirs = getattr(self, name), getattr(other, name)
            if theirs is not None:
                if mine is None:
                    setattr(self, name, theirs)
                else:
                    mine.merge(theirs)

    def schema(self, path: str = "$") -> dict[str, Any]:
        if self.types == {"null"}:
            return {"type": NULL_TYPES.get(path, ["string", "null"])}
        types = sorted(self.types)
        if "integer" in types and "number" in types:
            types.remove("integer")
        out: dict[str, Any] = {"type": types[0] if len(types) == 1 else types}
        if "object" in types:
            if self.values is not None:
                out["additionalProperties"] = self.values.schema(f"{path}.*")
            else:
                out["properties"] = {k: n.schema(f"{path}.{k}") for k, n in self.props.items()}
                out["required"] = [k for k, n in self.seen.items() if n == self.objects]
                out["additionalProperties"] = False
        if "array" in types:
            out["items"] = self.items.schema(f"{path}[]") if self.items and self.items.types else {}
        return out


def _find(root: Node, path: str) -> Node | None:
    """The node at a path like `$.a[].b`."""
    node: Node | None = root
    for part in path[2:].split("."):
        name, lists = part.rstrip("[]"), part.count("[]")
        node = node.props.get(name) if node else None
        for _ in range(lists):
            node = node.items if node else None
    return node


def _unify(root: Node) -> None:
    for group in SAME_SHAPE:
        nodes = [n for n in (_find(root, p) for p in group) if n is not None and n.items]
        merged = Node()
        for n in nodes:
            assert n.items is not None
            merged.merge(n.items)
        for n in nodes:
            n.items = merged


def main(paths: list[str]) -> None:
    root = Node()
    for name in paths:
        text = Path(name).read_text(encoding="utf-8")
        docs = (
            [json.loads(text)]
            if name.endswith(".json")
            else [json.loads(line) for line in text.splitlines() if line.strip()]
        )
        for doc in docs:
            root.add(doc, "$")
    _unify(root)
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "sdklens scan output",
        **root.schema(),
    }
    json.dump(schema, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main(sys.argv[1:])
