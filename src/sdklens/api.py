"""The library entry point: `scan()` an app, its source, or both, and get the result and the
reports back. The command line is a thin shell over this module.

    from sdklens.api import scan

    found = scan(["app.apk"])
    for sdk in found.result.findings:
        print(sdk.name, sdk.confidence.value)
    text = found.to_markdown()

Errors: `InputError` (and its `UnsupportedInputError`, `UnreadableInputError`) for the input,
`RegistryError` for a registry that cannot be used, `OptionError` for a bad option.
"""

from __future__ import annotations

import dataclasses
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from sdklens import __version__
from sdklens.core import (
    Confidence,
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
    code_queries,
    combine,
    match,
    match_source,
    source_only,
    visible,
)
from sdklens.core import run as runinfo
from sdklens.frameworks.flutter import FlutterAnalyzer
from sdklens.frameworks.react_native import ReactNativeAnalyzer
from sdklens.inputs import binary, source
from sdklens.platforms.android import AndroidExtractor
from sdklens.platforms.ios import IosExtractor
from sdklens.registry import Registry, RegistryError, default_root, load
from sdklens.reports.kids import KidsReport
from sdklens.reports.origin import OriginReport
from sdklens.reports.scan import (
    render_cyclonedx,
    render_json,
    render_markdown,
    render_sarif,
    summary_lines,
)

__all__ = [
    "LIST_ALIASES",
    "US_LIST_ALIASES",
    "InputError",
    "OptionError",
    "RegistryError",
    "Scan",
    "UnreadableInputError",
    "UnsupportedInputError",
    "reports",
    "scan",
]

# Short names for the registry's country lists (registry/countries.toml ids).
LIST_ALIASES = {"doj": "doj_28cfr202_601", "padfa": "padfa"}
# Short names for the US government lists that name companies (registry us_lists.toml ids).
US_LIST_ALIASES = {
    "entity_list": "bis_entity_list",
    "fcc": "fcc_covered_list",
    "sdn": "ofac_sdn",
    "non_sdn": "ofac_non_sdn",
    "1260h": "dod_1260h",
}


class OptionError(ValueError):
    """A bad option: an unknown report or list name. The message is for people."""


def extractors() -> ExtractorTable:
    """Every platform extractor sdklens has. New platforms register here."""
    return ExtractorTable([AndroidExtractor(), IosExtractor()])


def analyzers() -> tuple[FrameworkAnalyzer, ...]:
    """Every cross-platform framework analyzer. New frameworks register here."""
    return (ReactNativeAnalyzer(), FlutterAnalyzer())


def reports() -> dict[str, Report]:
    """Every report sdklens has, by name. New reports register here."""
    table: list[Report] = [OriginReport(), KidsReport()]
    return {r.name: r for r in table}


_reports_table = reports  # `scan()` has a parameter named `reports`


def display_path(path: Path) -> str:
    """A path safe to put in output: relative to the current folder when inside it, else the
    file name only (never a full path, which can name the user)."""
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.name


@dataclass(frozen=True, slots=True)
class Scan:
    """What `scan()` returns: the result as shown at `min_confidence`, every chosen report,
    and the ids of the SDKs left out below `min_confidence`."""

    result: ScanResult
    reports: tuple[ReportOutput, ...]
    hidden: tuple[str, ...]
    inputs: tuple[Path, ...]  # the paths that were scanned
    min_confidence: Confidence = Confidence.LOW

    def to_json(self) -> str:
        return render_json(self.result, __version__, self.reports, self.min_confidence, self.hidden)

    def to_markdown(self, full: bool = False) -> str:
        """The short Markdown report, or with `full` every fact and the rule text."""
        return render_markdown(
            self.result, __version__, self.reports, self.min_confidence, self.hidden, full
        )

    def to_sarif(self) -> str:
        artifacts = [display_path(p) for p in self.inputs]
        return render_sarif(self.result, __version__, self.reports, artifacts, self.hidden)

    def to_cyclonedx(self) -> str:
        """A CycloneDX 1.6 SBOM: the app, its SHA-256, and each SDK with its owner and country."""
        return render_cyclonedx(json.loads(self.to_json()))

    def summary(self) -> list[str]:
        """A few plain lines: how many SDKs, which to look at."""
        return summary_lines(self.result, self.reports)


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
    paths: list[Path], source_dir: Path | None, gradle_deps: Path | None, registry: Registry
) -> tuple[ScanResult, list[Path]]:
    """The scan of the app, of its source, or of both compared; and the paths scanned."""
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


def _pick(
    names: Sequence[str] | None, known: Sequence[str], aliases: dict[str, str], what: str
) -> tuple[str, ...]:
    """Option names with aliases resolved, checked against `known`. None: every known name."""
    if names is None:
        return tuple(known)
    picked = tuple(dict.fromkeys(aliases.get(n, n) for n in names))
    unknown = [n for n in picked if n not in known]
    if unknown:
        choose = sorted({*aliases, *known})
        raise OptionError(f"unknown {what} {', '.join(unknown)}; choose from {', '.join(choose)}")
    return picked


def scan(
    paths: Sequence[Path | str] = (),
    *,
    source: Path | str | None = None,
    gradle_deps: Path | str | None = None,
    registry: Registry | Path | str | None = None,
    reports: Sequence[str] | None = None,
    country_lists: Sequence[str] | None = None,
    us_lists: Sequence[str] | None = None,
    min_confidence: Confidence | str = Confidence.LOW,
    config_file: tuple[Path, str | None] | None = None,
) -> Scan:
    """Scans `paths` (an APK, an .aab, split APKs, an .ipa or a .app; or one project folder),
    the project at `source`, or both, and builds the chosen reports.

    `registry`: a loaded Registry, a registry folder, or None for the one that ships with
    sdklens. `reports`, `country_lists`, `us_lists`: names or aliases; None means all.
    `config_file`: the config file used and its SHA-256, for the run manifest only."""
    started = time.monotonic()
    started_at = runinfo.iso(runinfo.utc_now())
    table = _reports_table()
    chosen = _pick(reports, list(table), {}, "report(s)")
    level = Confidence(min_confidence)
    registry_path: Path | None = None
    if not isinstance(registry, Registry):
        registry_path = Path(registry) if registry is not None else None
        registry = load(registry_path or default_root())
    lists = {c.id: c for c in registry.country_lists}
    picked_lists = _pick(
        country_lists if country_lists is not None else list(LIST_ALIASES),
        list(lists),
        LIST_ALIASES,
        "country list(s)",
    )
    party = {p.id: p for p in registry.party_lists}
    picked_party = _pick(us_lists, list(party), US_LIST_ALIASES, "US list(s)")
    app_paths = [Path(p) for p in paths]
    source_dir = Path(source) if source is not None else None
    deps = Path(gradle_deps) if gradle_deps is not None else None
    full, scanned = _scan_all(app_paths, source_dir, deps, registry)
    inputs = [*app_paths, *(p for p in (source_dir, deps) if p is not None)]
    run = RunInfo(
        sdklens_version=__version__,
        python_version=runinfo.python_version(),
        platform=runinfo.host(),
        readytoship_version=runinfo.package_version("readytoship"),
        registry_path=display_path(registry_path) if registry_path else "(built in)",
        registry_version=registry.version or None,
        registry_content_hash=registry.content_hash or None,
        registry_sdks=len(registry.sdks),
        config_path=display_path(config_file[0]) if config_file else None,
        config_sha256=config_file[1] if config_file else None,
        inputs=tuple(runinfo.input_file(p) for p in inputs),
        started_at=started_at,
        duration_seconds=round(time.monotonic() - started, 3),
        peak_rss_bytes=runinfo.peak_rss(),
        status=runinfo.INCOMPLETE if full.unreadable else runinfo.COMPLETE,
        findings=len(full.findings),
        unreadable=len(full.unreadable),
    )
    result, hidden = visible(dataclasses.replace(full, run=run), level)
    context = ReportContext(
        tool_version=__version__,
        countries=registry.countries,
        country_lists=tuple(lists[x] for x in picked_lists),
        min_confidence=level,
        hidden_findings=hidden,
        today=runinfo.utc_now().date(),
        party_lists=tuple(party[x] for x in picked_party),
        party_list_entries=registry.party_list_entries,
        party_list_links=registry.party_list_links,
    )
    outputs = tuple(table[name].build(result, context) for name in chosen)
    return Scan(result, outputs, hidden, tuple(scanned), level)
