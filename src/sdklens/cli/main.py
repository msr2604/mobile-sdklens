"""`sdklens`: the command line entry point. The only module that wires the others together."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from sdklens import __version__
from sdklens.api import (
    LIST_ALIASES,
    US_LIST_ALIASES,
    InputError,
    OptionError,
    Scan,
    UnreadableInputError,
    display_path,
    reports,
    scan,
)
from sdklens.cli import batch, diff
from sdklens.cli.config import (
    EXTENSIONS,
    FORMATS,
    MIN_CONFIDENCE,
    ConfigError,
    Options,
    resolve,
    split_list,
)
from sdklens.cli.messages import say
from sdklens.registry import RegistryError
from sdklens.registry import command as registry_command

OK = 0
USAGE = 2  # wrong arguments, unsupported input, unusable registry or config
UNREADABLE = 3  # the app could not be read (corrupt, too large, no permission)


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
        "(.json, .md, .sarif, .cdx.json)",
    )
    batch.add_arguments(sub.add_parser("batch", **batch.PARSER))
    diff.add_arguments(sub.add_parser("diff", **diff.PARSER))
    registry = sub.add_parser("registry", help="work with the SDK registry")
    registry_command.add_arguments(registry)
    return parser


def _render(fmt: str, found: Scan, full: bool) -> str:
    if fmt == "sarif":
        return found.to_sarif()
    if fmt == "cyclonedx":
        return found.to_cyclonedx()
    if fmt == "json":
        return found.to_json()
    return found.to_markdown(full)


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


def _announce(options: Options) -> None:
    """Says on stderr which config file was used and which files it points sdklens at, so a
    config file never changes a scan silently."""
    if options.config is None:
        return
    where = "found in the current folder" if options.config_found else "given with --config"
    say(f"using config {display_path(options.config)} ({where})")
    for key, path in options.from_config:
        say(f"config sets {key} = {path}")


def _scan(args: argparse.Namespace) -> int:
    try:
        inputs = [*args.paths, *([args.source] if getattr(args, "source", None) else [])]
        options = resolve(vars(args), list(reports()), Path.cwd(), inputs)
        _announce(options)
        config = (options.config, options.config_sha256) if options.config else None
        found = scan(
            args.paths,
            source=options.source,
            gradle_deps=options.gradle_deps,
            registry=options.registry,
            reports=options.reports,
            country_lists=options.country_lists,
            us_lists=options.us_lists,
            min_confidence=options.min_confidence,
            config_file=config,
        )
    except (ConfigError, OptionError, RegistryError) as e:
        say(str(e))
        return USAGE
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
    if found.hidden and not found.result.findings:
        say(
            f"--min-confidence {options.min_confidence.value} hid all {len(found.hidden)} "
            "SDK(s) found; the reports list none of them"
        )
    try:
        texts = {fmt: _render(fmt, found, args.full) for fmt in options.formats}
        _write(texts, args.output)
        if args.output is not None and not args.quiet:
            for line in found.summary():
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
    if args.command == "diff":
        return diff.run(args)
    return registry_command.run(args)
