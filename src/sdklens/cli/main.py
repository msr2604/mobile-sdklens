"""`sdklens`: the command line entry point."""

from __future__ import annotations

import argparse
import sys

from sdklens import __version__
from sdklens.registry import command as registry_command

NOT_IMPLEMENTED = 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdklens",
        description="Find the third-party SDKs in a mobile app and who owns them.",
    )
    parser.add_argument("--version", action="version", version=f"sdklens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan an app (not implemented yet)")
    scan.add_argument("paths", nargs="*", help="app files to scan")
    registry = sub.add_parser("registry", help="work with the SDK registry")
    registry_command.add_arguments(registry)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "scan":
        print("sdklens scan: not implemented yet (phase 1)", file=sys.stderr)
        return NOT_IMPLEMENTED
    return registry_command.run(args)
