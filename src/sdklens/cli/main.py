"""`sdklens`: the command line entry point. The only module that wires the others together."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sdklens import __version__
from sdklens.cli.config import (
    EXTENSIONS,
    FORMATS,
    LIST_ALIASES,
    MIN_CONFIDENCE,
    ConfigError,
    Options,
    resolve,
    split_list,
)
from sdklens.core import (
    ExtractorTable,
    InputError,
    Report,
    ReportContext,
    ReportOutput,
    ScanResult,
    UnreadableInputError,
    match,
    visible,
)
from sdklens.inputs import binary
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.ios import IosExtractor
from sdklens.registry import Registry, RegistryError, default_root, load
from sdklens.registry import command as registry_command
from sdklens.reports.kids import KidsReport
from sdklens.reports.origin import OriginReport
from sdklens.reports.scan import render_json, render_markdown, render_sarif

OK = 0
USAGE = 2  # wrong arguments, unsupported input, unusable registry
UNREADABLE = 3  # the app could not be read


def extractors() -> ExtractorTable:
    """Every platform extractor sdklens has. New platforms register here."""
    return ExtractorTable([AndroidExtractor(), IosExtractor()])


def reports() -> dict[str, Report]:
    """Every report sdklens has, by the name users pass to --reports. New reports register
    here; the core does not change."""
    table: list[Report] = [OriginReport(), KidsReport()]
    return {r.name: r for r in table}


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
        "--format",
        dest="formats",
        type=split_list,
        default=None,
        metavar="FORMATS",
        help=f"output format(s), comma-separated: {', '.join(FORMATS)} (default: json)",
    )
    scan.add_argument(
        "--reports",
        type=split_list,
        default=None,
        metavar="NAMES",
        help=f"reports to add, comma-separated: {', '.join(reports())} (default: all)",
    )
    scan.add_argument(
        "--min-confidence",
        choices=MIN_CONFIDENCE,
        default=None,
        help="leave out SDKs found with a lower confidence (default: low, show all)",
    )
    scan.add_argument(
        "--country-lists",
        type=split_list,
        default=None,
        metavar="LISTS",
        help=f"country lists to apply, comma-separated: {', '.join(LIST_ALIASES)} (default: all)",
    )
    scan.add_argument(
        "--config",
        type=Path,
        default=None,
        help="config file (default: sdklens.toml in this folder, else next to the app)",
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


def _artifact(path: Path) -> str:
    """The scanned path for SARIF: relative to the current folder when it is inside it, else
    the file name only (never a full path)."""
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.name


def _context(registry: Registry, options: Options, hidden: tuple[str, ...]) -> ReportContext:
    known = {c.id: c for c in registry.country_lists}
    unknown = [x for x in options.country_lists if x not in known]
    if unknown:
        names = sorted({*LIST_ALIASES, *known})
        raise ConfigError(
            f"unknown country list(s) {', '.join(unknown)}; choose from {', '.join(names)}"
        )
    return ReportContext(
        tool_version=__version__,
        countries=registry.countries,
        country_lists=tuple(known[x] for x in options.country_lists),
        min_confidence=options.min_confidence,
        hidden_findings=hidden,
    )


def _render(
    fmt: str,
    result: ScanResult,
    outputs: tuple[ReportOutput, ...],
    options: Options,
    hidden: tuple[str, ...],
    paths: list[Path],
) -> str:
    if fmt == "sarif":
        return render_sarif(result, __version__, outputs, [_artifact(p) for p in paths])
    render = render_json if fmt == "json" else render_markdown
    return render(result, __version__, outputs, options.min_confidence, hidden)


def _write(texts: dict[str, str], output: Path | None) -> None:
    if output is None:
        if len(texts) > 1:
            raise ConfigError("several formats need --output (one file per format)")
        sys.stdout.write(next(iter(texts.values())))
        return
    for fmt, text in texts.items():
        target = output if len(texts) == 1 else output.with_suffix(EXTENSIONS[fmt])
        try:
            target.write_text(text, encoding="utf-8")
        except OSError as e:
            raise ConfigError(f"cannot write {target}: {e.strerror or e}") from e


def _scan(args: argparse.Namespace) -> int:
    table = reports()
    try:
        options = resolve(vars(args), list(table), args.paths, Path.cwd())
        registry = load(options.registry or default_root())
    except (ConfigError, RegistryError) as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return USAGE
    try:
        full: ScanResult = match(binary.scan(args.paths, extractors()), registry)
    except UnreadableInputError as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return UNREADABLE
    except InputError as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return USAGE
    result, hidden = visible(full, options.min_confidence)
    try:
        context = _context(registry, options, hidden)
        outputs = tuple(table[name].build(result, context) for name in options.reports)
        texts = {
            fmt: _render(fmt, result, outputs, options, hidden, args.paths)
            for fmt in options.formats
        }
        _write(texts, args.output)
    except ConfigError as e:
        print(f"sdklens: {e}", file=sys.stderr)
        return USAGE
    return OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "scan":
        return _scan(args)
    return registry_command.run(args)
