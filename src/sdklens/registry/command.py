"""The `registry validate` command, for `sdklens registry` and `python -m sdklens.registry`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sdklens.registry.loader import default_root
from sdklens.registry.validator import validate


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="registry_command", required=True)
    check = sub.add_parser("validate", help="check the registry files; exit 1 on errors")
    check.add_argument(
        "--registry",
        type=Path,
        default=None,
        help="registry folder (default: the registry/ folder of this checkout)",
    )


def run(args: argparse.Namespace) -> int:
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
