"""The `registry validate`, `registry show` and `registry list` commands, for `sdklens registry`
and `python -m sdklens.registry`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sdklens.registry.loader import RegistryError, default_root, load
from sdklens.registry.schema import Sdk
from sdklens.registry.validator import validate


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="registry_command", required=True)
    check = sub.add_parser("validate", help="check the registry files; exit 1 on errors")
    check.add_argument(
        "--registry",
        type=Path,
        default=None,
        help="registry folder (default: the registry that ships with sdklens)",
    )
    show = sub.add_parser("show", help="print every fact the registry holds for one SDK")
    show.add_argument("sdk", help="the SDK id (see `sdklens registry list`) or part of its name")
    listing = sub.add_parser("list", help="list the SDKs in the registry (id, category, name)")
    for p in (show, listing):
        p.add_argument("--registry", type=Path, default=None, help="registry folder")


def _find(sdks: tuple[Sdk, ...], wanted: str) -> list[Sdk]:
    exact = [s for s in sdks if s.id == wanted]
    if exact:
        return exact
    low = wanted.lower()
    return [s for s in sdks if low in s.id.lower() or low in s.name.lower()]


def _show(sdk: Sdk) -> str:
    lines = [
        f"{sdk.name} ({sdk.id})",
        f"category: {sdk.category}; platforms: {', '.join(p.value for p in sdk.platforms)}",
    ]
    if sdk.owner_unknown:
        lines.append("owner: not known (no source names one)")
    for f in sdk.facts:
        when = f"as of {f.as_of}" if f.as_of else f"read {f.retrieved}"
        scope = f" [{f.scope}]" if f.scope else ""
        history = f" (until {f.valid_to})" if f.valid_to else ""
        lines += [
            "",
            f"{f.field.value}{scope}: {f.value}{history}",
            f"  {f.statement}",
            f"  source: {f.source_url} ({f.source_type.value}, {when}, {f.confidence.value})",
        ]
        if f.note:
            lines.append(f"  note: {f.note}")
    return "\n".join(lines) + "\n"


def _registry_view(args: argparse.Namespace) -> int:
    try:
        registry = load(args.registry)
    except RegistryError as error:
        print(f"sdklens: {error}", file=sys.stderr)
        return 2
    if args.registry_command == "list":
        for sdk in sorted(registry.sdks, key=lambda s: s.id):
            print(f"{sdk.id}\t{sdk.category}\t{sdk.name}")
        print(f"{len(registry.sdks)} SDKs, registry {registry.version}", file=sys.stderr)
        return 0
    found = _find(registry.sdks, args.sdk)
    if len(found) != 1:
        names = ", ".join(s.id for s in found[:20]) or "none"
        print(f"sdklens: {len(found)} SDKs match '{args.sdk}': {names}", file=sys.stderr)
        return 1
    sys.stdout.write(_show(found[0]))
    print(f"registry {registry.version}", file=sys.stderr)
    return 0


def run(args: argparse.Namespace) -> int:
    if args.registry_command in ("show", "list"):
        return _registry_view(args)
    root: Path = args.registry or default_root()
    result = validate(root)
    for issue in result.issues:
        print(issue, file=sys.stderr if issue.level == "error" else sys.stdout)
    print(
        f"{root}: {len(result.errors)} error(s), {len(result.warnings)} warning(s)",
    )
    return 0 if result.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sdklens.registry")
    add_arguments(parser)
    return run(parser.parse_args(argv))
