"""`sdklens`: the command line entry point. The only module that wires the others together."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sdklens import __version__
from sdklens.core import (
    ExtractorTable,
    InputError,
    ScanResult,
    UnreadableInputError,
    match,
)
from sdklens.inputs import binary
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.ios import IosExtractor
from sdklens.registry import RegistryError, default_root, load
from sdklens.registry import command as registry_command
from sdklens.reports.scan import render_json, render_markdown

OK = 0
USAGE = 2  # wrong arguments, unsupported input, unusable registry
UNREADABLE = 3  # the app could not be read


def extractors() -> ExtractorTable:
    """Every platform extractor sdklens has. New platforms register here."""
    return ExtractorTable([AndroidExtractor(), IosExtractor()])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdklens",
        description="Find the third-party SDKs in a mobile app and who owns them.",
    )
    parser.add_argument("--version", action="version", version=f"sdklens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser(
        "scan",
        help="scan a finished app",
        description="Scan an APK, an App Bundle (.aab), a base APK with its split APKs "
        "(as several files or one folder), an iOS .ipa or a .app folder.",
    )
    scan.add_argument("paths", nargs="+", type=Path, metavar="PATH", help="the app to scan")
    scan.add_argument(
        "--format", choices=("json", "markdown"), default="json", help="output format"
    )
    scan.add_argument(
        "--registry",
        type=Path,
        default=None,
        help="registry folder (default: the registry/ folder of this checkout)",
    )
    scan.add_argument("-o", "--output", type=Path, default=None, help="write to this file")
    registry = sub.add_parser("registry", help="work with the SDK registry")
    registry_command.add_arguments(registry)
    return parser


def _scan(args: argparse.Namespace) -> int:
    try:
        registry = load(args.registry or default_root())
    except RegistryError as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return USAGE
    try:
        result: ScanResult = match(binary.scan(args.paths, extractors()), registry)
    except UnreadableInputError as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return UNREADABLE
    except InputError as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return USAGE
    render = render_json if args.format == "json" else render_markdown
    text = render(result, __version__)
    if args.output is None:
        sys.stdout.write(text)
    else:
        try:
            args.output.write_text(text, encoding="utf-8")
        except OSError as e:
            print(f"sdklens: cannot write {args.output}: {e.strerror or e}", file=sys.stderr)
            return USAGE
    return OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "scan":
        return _scan(args)
    return registry_command.run(args)
