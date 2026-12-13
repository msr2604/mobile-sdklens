"""`sdklens`: the command line entry point. The only module that wires the others together."""

from __future__ import annotations

import argparse
import dataclasses
import os
import sys
import tempfile
import time
from pathlib import Path

from sdklens import __version__
from sdklens.cli import batch
from sdklens.cli.config import (
    EXTENSIONS,
    FORMATS,
    LIST_ALIASES,
    MIN_CONFIDENCE,
    US_LIST_ALIASES,
    ConfigError,
    Options,
    resolve,
    split_list,
)
from sdklens.cli.messages import say
from sdklens.core import (
    ExtractorTable,
    FrameworkAnalyzer,
    InputError,
    Report,
    ReportContext,
    ReportOutput,
    RunInfo,
    ScanResult,
    UnreadableInputError,
    UnsupportedInputError,
    match,
    visible,
)
from sdklens.core import run as runinfo
from sdklens.core.compare import code_queries, combine, match_source, source_only
from sdklens.frameworks.flutter import FlutterAnalyzer
from sdklens.frameworks.react_native import ReactNativeAnalyzer
from sdklens.inputs import binary, source
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.ios import IosExtractor
from sdklens.registry import Registry, RegistryError, default_root, load
from sdklens.registry import command as registry_command
from sdklens.reports.kids import KidsReport
from sdklens.reports.origin import OriginReport
from sdklens.reports.scan import render_json, render_markdown, render_sarif, summary_lines

OK = 0
USAGE = 2  # wrong arguments, unsupported input, unusable registry or config
UNREADABLE = 3  # the app could not be read (corrupt, too large, no permission)


def extractors() -> ExtractorTable:
    """Every platform extractor sdklens has. New platforms register here."""
    return ExtractorTable([AndroidExtractor(), IosExtractor()])


def analyzers() -> tuple[FrameworkAnalyzer, ...]:
    """Every cross-platform framework analyzer. New frameworks register here."""
    return (ReactNativeAnalyzer(), FlutterAnalyzer())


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
        help="scan a finished app, a project's source, or both",
        description="Scan an APK, an App Bundle (.aab), a base APK with its split APKs "
        "(as several files or one folder), an iOS .ipa or a .app folder. With --source, also "
        "read the project's dependency files and compare them with the app. A project folder "
        "given as PATH (build files, no APKs) is read as source.",
    )
    scan.add_argument("paths", nargs="*", type=Path, metavar="PATH", help="the app to scan")
    scan.add_argument(
        "--source",
        type=Path,
        default=None,
        metavar="DIR",
        help="the app's project folder: read its dependency files (nothing is built or run)",
    )
    scan.add_argument(
        "--gradle-deps",
        type=Path,
        default=None,
        metavar="FILE",
        help="saved output of `./gradlew :app:dependencies`: the exact Gradle dependency tree",
    )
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
        help=(
            "leave out SDKs found with a lower confidence (default: low, show all). `high` "
            "needs two independent sources (an app plus --source, or some iOS cases): a scan "
            "of an Android app alone is medium at most, so `high` hides all its SDKs"
        ),
    )
    scan.add_argument(
        "--country-lists",
        type=split_list,
        default=None,
        metavar="LISTS",
        help=f"country lists to apply, comma-separated: {', '.join(LIST_ALIASES)} (default: all)",
    )
    scan.add_argument(
        "--us-lists",
        type=split_list,
        default=None,
        metavar="LISTS",
        help="US government lists that name companies, comma-separated: "
        f"{', '.join(US_LIST_ALIASES)} (default: all; '' for none)",
    )
    scan.add_argument(
        "--config",
        type=Path,
        default=None,
        help="config file (default: sdklens.toml in the current folder; a config file next to "
        "the app is never read)",
    )
    scan.add_argument(
        "--registry",
        type=Path,
        default=None,
        help="registry folder (default: the registry that ships with sdklens)",
    )
    scan.add_argument(
        "--full",
        action="store_true",
        help="Markdown: the full report, with every fact's source, the evidence for each SDK "
        "and the rule text (default: a short report)",
    )
    scan.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="do not print the short summary after writing the report files",
    )
    scan.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="write to this file; with several formats, each gets its own extension "
        "(.json, .md, .sarif)",
    )
    batch.add_arguments(sub.add_parser("batch", **batch.PARSER))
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
    party = {p.id: p for p in registry.party_lists}
    wanted = list(party) if options.us_lists is None else list(options.us_lists)
    unknown = [x for x in wanted if x not in party]
    if unknown:
        names = sorted({*US_LIST_ALIASES, *party})
        raise ConfigError(
            f"unknown US list(s) {', '.join(unknown)}; choose from {', '.join(names)}"
        )
    return ReportContext(
        tool_version=__version__,
        countries=registry.countries,
        country_lists=tuple(known[x] for x in options.country_lists),
        min_confidence=options.min_confidence,
        hidden_findings=hidden,
        today=runinfo.utc_now().date(),
        party_lists=tuple(party[x] for x in wanted),
        party_list_entries=registry.party_list_entries,
        party_list_links=registry.party_list_links,
    )


def _render(
    fmt: str,
    result: ScanResult,
    outputs: tuple[ReportOutput, ...],
    options: Options,
    hidden: tuple[str, ...],
    paths: list[Path],
    full: bool = False,
) -> str:
    if fmt == "sarif":
        return render_sarif(result, __version__, outputs, [_artifact(p) for p in paths], hidden)
    if fmt == "json":
        return render_json(result, __version__, outputs, options.min_confidence, hidden)
    return render_markdown(result, __version__, outputs, options.min_confidence, hidden, full)


def output_path(output: Path, fmt: str, several: bool) -> Path:
    """Where one format is written. With one format, `output` as given. With several, the
    format's extension replaces a known extension (.json, .md, .sarif) and is added to any
    other name, so `-o eu.pretix.scan_103` gives `eu.pretix.scan_103.json`, not `eu.pretix.json`."""
    if not several:
        return output
    if output.suffix.lower() in EXTENSIONS.values():
        return output.with_suffix(EXTENSIONS[fmt])
    return output.with_name(output.name + EXTENSIONS[fmt])


_UMASK = os.umask(0o022)
os.umask(_UMASK)


def _write(texts: dict[str, str], output: Path | None) -> None:
    """Writes every format, or none: each goes to a temporary file next to its target first,
    and the files are renamed into place only when all of them were written."""
    if output is None:
        if len(texts) > 1:
            raise ConfigError("several formats need --output (one file per format)")
        sys.stdout.write(next(iter(texts.values())))
        return
    staged: list[tuple[Path, Path]] = []
    direct: list[tuple[Path, str]] = []
    try:
        for fmt, text in texts.items():
            target = output_path(output, fmt, len(texts) > 1)
            if target.exists() and not target.is_file() and not target.is_dir():
                direct.append((target, text))  # /dev/null, /dev/stdout, a pipe: no rename
                continue
            try:
                fd, name = tempfile.mkstemp(
                    prefix=f".{target.name}.", suffix=".sdklens-tmp", dir=target.parent
                )
                temp = Path(name)
                staged.append((temp, target))
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(text)
                os.chmod(temp, 0o666 & ~_UMASK)  # mkstemp makes it 0600
            except OSError as e:
                raise ConfigError(f"cannot write {target}: {e.strerror or e}") from e
        for target, text in direct:
            try:
                with target.open("w", encoding="utf-8") as f:
                    f.write(text)
            except OSError as e:
                raise ConfigError(f"cannot write {target}: {e.strerror or e}") from e
        for _, target in staged:
            if target.is_dir():
                raise ConfigError(f"cannot write {target}: it is a folder")
        placed: list[Path] = []
        for temp, target in staged:
            try:
                os.replace(temp, target)
            except OSError as e:
                for done in placed:  # all or none: take back what was already written
                    done.unlink(missing_ok=True)
                raise ConfigError(f"cannot write {target}: {e.strerror or e}") from e
            placed.append(target)
    finally:
        for temp, _ in staged:
            temp.unlink(missing_ok=True)


def _is_project(path: Path) -> bool:
    """A folder to read as source: build files, and nothing that makes it an app folder."""
    try:
        if not path.is_dir() or path.suffix.lower() == ".app" or (path / "Info.plist").is_file():
            return False
        if any(p.suffix.lower() == ".apk" for p in path.iterdir()):
            return False
        return source.looks_like_project(path)
    except OSError as e:
        raise UnreadableInputError(f"cannot read the folder {path}: {e.strerror or e}") from e


def _scan_all(
    paths: list[Path], options: Options, registry: Registry
) -> tuple[ScanResult, list[Path]]:
    """The scan of the app, of its source, or of both compared; and the paths scanned."""
    source_dir, gradle_deps = options.source, options.gradle_deps
    if len(paths) == 1 and source_dir is None and _is_project(paths[0]):
        source_dir, paths = paths[0], []
    if not paths and source_dir is None and gradle_deps is None:
        raise UnsupportedInputError("give an app to scan, or a project folder with --source")
    full: ScanResult | None = None
    if paths:
        app, frameworks = binary.scan_app(paths, extractors(), analyzers())
        full = match(app, registry, frameworks)
    if source_dir is None and gradle_deps is None:
        assert full is not None
        return full, paths
    signals = source.read(source_dir, gradle_deps, code_queries(registry))
    declared = match_source(signals, registry)
    scanned = paths or [p for p in (source_dir, gradle_deps) if p is not None]
    if full is None:
        return source_only(declared, registry), scanned
    return combine(full, declared), scanned


def _display(path: Path) -> str:
    """A path for the run manifest: relative to the current folder when inside it, else its
    name only (never a full path, which can name the user)."""
    return _artifact(path)


def _run_info(
    result: ScanResult,
    registry: Registry,
    options: Options,
    inputs: list[Path],
    started: float,
    started_at: str,
) -> RunInfo:
    if options.registry is not None:
        registry_path: str | None = _display(options.registry)
    else:
        registry_path = "(built in)"
    return RunInfo(
        sdklens_version=__version__,
        python_version=runinfo.python_version(),
        platform=runinfo.host(),
        readytoship_version=runinfo.package_version("readytoship"),
        registry_path=registry_path,
        registry_version=registry.version or None,
        registry_content_hash=registry.content_hash or None,
        registry_sdks=len(registry.sdks),
        config_path=_display(options.config) if options.config else None,
        config_sha256=options.config_sha256,
        inputs=tuple(runinfo.input_file(p) for p in inputs),
        started_at=started_at,
        duration_seconds=round(time.monotonic() - started, 3),
        peak_rss_bytes=runinfo.peak_rss(),
        status=runinfo.INCOMPLETE if result.unreadable else runinfo.COMPLETE,
        findings=len(result.findings),
        unreadable=len(result.unreadable),
    )


def _announce(options: Options) -> None:
    """Says on stderr which config file was used and which files it points sdklens at, so a
    config file never changes a scan silently."""
    if options.config is None:
        return
    where = "found in the current folder" if options.config_found else "given with --config"
    say(f"using config {_display(options.config)} ({where})")
    for key, path in options.from_config:
        say(f"config sets {key} = {path}")


def _scan(args: argparse.Namespace) -> int:
    started = time.monotonic()
    started_at = runinfo.iso(runinfo.utc_now())
    table = reports()
    try:
        inputs = [*args.paths, *([args.source] if getattr(args, "source", None) else [])]
        options = resolve(vars(args), list(table), Path.cwd(), inputs)
        _announce(options)
        registry = load(options.registry or default_root())
    except (ConfigError, RegistryError) as e:
        say(str(e))
        return USAGE
    try:
        full, scanned = _scan_all(list(args.paths), options, registry)
    except UnreadableInputError as e:
        say(str(e))
        return UNREADABLE
    except InputError as e:
        say(str(e))
        return USAGE
    except OSError as e:  # a permission error, a file that vanished: the input is unreadable
        name = Path(e.filename).name if isinstance(e.filename, str) else ""
        say(f"cannot read {name or 'the input'}: {e.strerror or e}")
        return UNREADABLE
    except MemoryError:
        say("the input needs more memory than this machine has; not scanned")
        return UNREADABLE
    inputs = [*args.paths, *(p for p in (options.source, options.gradle_deps) if p is not None)]
    full = dataclasses.replace(
        full, run=_run_info(full, registry, options, inputs, started, started_at)
    )
    result, hidden = visible(full, options.min_confidence)
    if hidden and not result.findings:
        say(
            f"--min-confidence {options.min_confidence.value} hid all {len(hidden)} SDK(s) "
            "found; the reports list none of them"
        )
    try:
        context = _context(registry, options, hidden)
        outputs = tuple(table[name].build(result, context) for name in options.reports)
        texts = {
            fmt: _render(fmt, result, outputs, options, hidden, scanned, args.full)
            for fmt in options.formats
        }
        _write(texts, args.output)
        if args.output is not None and not args.quiet:
            for line in summary_lines(result, outputs):
                say(line)
            names = [output_path(args.output, f, len(texts) > 1).name for f in texts]
            say(f"Report written: {', '.join(names)}")
    except ConfigError as e:
        say(str(e))
        return USAGE
    return OK


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "scan":
        return _scan(args)
    if args.command == "batch":
        return batch.run(args)
    return registry_command.run(args)
