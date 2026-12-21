"""`sdklens diff OLD.json NEW.json`: what changed between two scans, for example two builds of
one app. It reads the JSON that `sdklens scan --format json` writes and shows SDKs added and
removed, and for SDKs in both: version, detection, owners, top parents, countries and origin
status. Exit code 0 when nothing changed, 1 when something did, 2 for a file it cannot read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from sdklens.reports.common.markdown import md

PARSER: dict[str, Any] = {
    "help": "compare two scans (JSON files from `sdklens scan --format json`)",
    "description": "Show what changed between two scans of an app: SDKs added and removed, and "
    "changes in version, owner, country and origin status.",
}
SAME, CHANGED, USAGE = 0, 1, 2
FIELDS = (
    ("version", "version"),
    ("detection", "detection"),
    ("confidence", "confidence"),
    ("owners", "owners"),
    ("ultimate_parents", "top parents"),
    ("countries", "countries"),
    ("status", "origin status"),
    ("us_lists", "US lists"),
)


class DiffError(Exception):
    pass


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("old", type=Path, help="the earlier scan (JSON)")
    parser.add_argument("new", type=Path, help="the later scan (JSON)")
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="output format (default: markdown)",
    )


def _load(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DiffError(f"cannot read {path.name}: {error}") from error
    if not isinstance(doc, dict) or "findings" not in doc or "schema_version" not in doc:
        raise DiffError(f"{path.name} is not an sdklens scan (sdklens scan --format json)")
    return doc


def _sdks(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each SDK by id, with the fields compared."""
    origin = {
        s["sdk_id"]: s for s in ((doc.get("reports") or {}).get("origin") or {}).get("sdks", [])
    }
    out: dict[str, dict[str, Any]] = {}
    for f in doc.get("findings") or []:
        ownership = f.get("ownership") or {}
        o = origin.get(f["sdk_id"], {})
        out[f["sdk_id"]] = {
            "name": f.get("name"),
            "version": f.get("version"),
            "detection": f.get("detection"),
            "confidence": f.get("confidence"),
            "owners": sorted(ownership.get("owners") or []),
            "ultimate_parents": sorted(ownership.get("ultimate_parents") or []),
            "countries": sorted(ownership.get("countries") or []),
            "status": o.get("status"),
            "status_text": o.get("status_short"),
            "us_lists": sorted(
                {
                    f"{m.get('entity')}: {', '.join(m.get('lists') or [])}"
                    for m in o.get("us_lists") or []
                }
            ),
        }
    return out


def _app(doc: dict[str, Any]) -> dict[str, Any]:
    app, run = doc.get("app") or {}, doc.get("run") or {}
    return {
        "id": app.get("id"),
        "version": app.get("version_name"),
        "registry": run.get("registry_version"),
        "sha256": [i.get("sha256") for i in run.get("inputs") or []],
    }


def compare(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    a, b = _sdks(old), _sdks(new)
    changed = []
    for sdk_id in sorted(a.keys() & b.keys()):
        changes = [
            {"field": key, "old": a[sdk_id][key], "new": b[sdk_id][key]}
            for key, _ in FIELDS
            if a[sdk_id][key] != b[sdk_id][key]
        ]
        if changes:
            changed.append({"sdk_id": sdk_id, "name": b[sdk_id]["name"], "changes": changes})
    return {
        "old": _app(old),
        "new": _app(new),
        "added": [{"sdk_id": i, **b[i]} for i in sorted(b.keys() - a.keys())],
        "removed": [{"sdk_id": i, **a[i]} for i in sorted(a.keys() - b.keys())],
        "changed": changed,
    }


def _value(v: Any) -> str:
    if v in (None, [], ""):
        return "none"
    return md(", ".join(v) if isinstance(v, list) else str(v))


def _line(sdk: dict[str, Any]) -> str:
    owner = _value(sdk["owners"]) if sdk["owners"] else "owner not recorded"
    status = f"; {md(sdk['status_text'])}" if sdk.get("status_text") else ""
    return f"- {md(sdk['name'])} ({owner}{status})"


def to_markdown(diff: dict[str, Any]) -> str:
    old, new = diff["old"], diff["new"]
    label = {key: text for key, text in FIELDS}
    lines = [
        f"# What changed: {md(new['id'] or old['id'] or 'app')}",
        "",
        f"From version {_value(old['version'])} to {_value(new['version'])}"
        f" (registry {_value(old['registry'])} to {_value(new['registry'])}).",
    ]
    if old["registry"] != new["registry"]:
        lines.append(
            "The registry changed too, so some owner changes may come from new registry facts, "
            "not from the app."
        )
    if not (diff["added"] or diff["removed"] or diff["changed"]):
        lines += ["", "Nothing changed in the SDKs found or their owners."]
        return "\n".join(lines) + "\n"
    for title, key in (("Added", "added"), ("Removed", "removed")):
        if diff[key]:
            lines += ["", f"## {title} ({len(diff[key])})", "", *(_line(s) for s in diff[key])]
    if diff["changed"]:
        lines += ["", f"## Changed ({len(diff['changed'])})", ""]
        for sdk in diff["changed"]:
            parts = [
                f"{label[c['field']]} {_value(c['old'])} → {_value(c['new'])}"
                for c in sdk["changes"]
            ]
            lines.append(f"- {md(sdk['name'])}: {'; '.join(parts)}")
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace) -> int:
    try:
        diff = compare(_load(args.old), _load(args.new))
    except DiffError as error:
        print(f"sdklens: {error}", file=sys.stderr)
        return USAGE
    if args.format == "json":
        sys.stdout.write(json.dumps(diff, indent=2, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(to_markdown(diff))
    return CHANGED if (diff["added"] or diff["removed"] or diff["changed"]) else SAME
