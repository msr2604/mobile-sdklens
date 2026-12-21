"""`sdklens batch`: scan many apps, one at a time by default, each in its own process.

    sdklens batch LISTFILE|DIR --out OUT [--jobs N] [--timeout S] [--resume]

Input: a folder (every .apk, .aab and .ipa file in it, every .app folder, and every subfolder
of split APKs, each one app), or a list file: one app per line, its paths separated by tabs
(a base APK and its splits), relative to the list file; blank lines and lines starting with #
are skipped.

Each app is scanned by `python -m sdklens scan` in a child process, so a crash, a hang (the
per-app `--timeout`) or a memory blow-up (`--max-memory`, where the OS enforces it) stops that
app only. Output in OUT:

- `apps/<name>.json`: the full scan of each app (the JSON of `sdklens scan`, with its `run`
  manifest).
- `apps.csv`: one row per app: whether it was scanned completely, scanned with unreadable
  parts, or failed (and why), how many SDKs were found, time and memory. A failed scan is an
  error, never "no SDKs".
- `findings.csv` and `findings.jsonl`: one row per (app, SDK found).
- `errors.jsonl`: one line per app that failed: exit code, timeout, the end of its stderr.
- `batch.json`: what ran (versions, options, counts).
- `summary.md`: one page: apps scanned, the most common SDKs, apps with a listed-country SDK.

`--resume` skips apps whose `apps/<name>.json` is already complete, so an interrupted batch
can go on where it stopped; failed apps are tried again. The tables are rebuilt from every
app's JSON at the end of each run.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import json
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any

from sdklens import __version__
from sdklens.cli.config import ConfigError, config_registry
from sdklens.cli.messages import say
from sdklens.core import run as runinfo
from sdklens.inputs.binary.detect import group_apks
from sdklens.registry import RegistryError, default_root, load
from sdklens.reports.common.markdown import md

PARSER: dict[str, Any] = {
    "help": "scan many apps (a folder or a list file), each in its own process",
    "description": "Scan every app in a folder, or every app named in a list file (one app per "
    "line, paths separated by tabs), each in its own process with a time limit. Writes one "
    "JSON per app, a findings table (CSV and JSONL), an apps table and an errors file.",
}

APP_SUFFIXES = (".apk", ".aab", ".ipa")
POLL = 0.2  # seconds between checks on running scans
STDERR_TAIL = 2000  # characters of a failed scan's stderr kept in errors.jsonl
OK, USAGE, FAILED = 0, 2, 3

# apps.csv `status`
COMPLETE = "complete"  # scanned; every part read
INCOMPLETE = "incomplete"  # scanned; some parts unreadable (see the app's JSON)
ERROR = "error"  # the scan failed: see errors.jsonl
TIMEOUT = "timeout"  # stopped after --timeout seconds

FINDING_COLUMNS = (
    "app",
    "input",
    "sha256",
    "app_id",
    "platform",
    "sdk_id",
    "sdk_name",
    "category",
    "version",
    "confidence",
    "set_up_only",
    "independent_sources",
    "signal_kinds",
    "countries",
    "detection",
    "owners",
    "ultimate_parents",
    "origin_status",
    "us_lists",
    "kids_settings",
)
APP_COLUMNS = (
    "app",
    "input",
    "sha256",
    "app_id",
    "platform",
    "app_version",
    "registry_version",
    "status",
    "findings",
    "unreadable",
    "exit_code",
    "duration_seconds",
    "peak_rss_bytes",
)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("source", type=Path, metavar="LISTFILE|DIR", help="the apps to scan")
    parser.add_argument("--out", type=Path, required=True, metavar="DIR", help="output folder")
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        metavar="N",
        help="apps scanned at the same time (default: 1; each scan takes one CPU and up to a "
        "few hundred MiB)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=600.0,
        metavar="S",
        help="seconds one app may take before it is stopped (default: 600)",
    )
    parser.add_argument(
        "--max-memory",
        type=int,
        default=None,
        metavar="MIB",
        help="memory limit per scan, where the operating system supports it (Linux)",
    )
    parser.add_argument(
        "--resume", action="store_true", help="skip apps already scanned in OUT; retry failures"
    )
    parser.add_argument("--registry", type=Path, default=None, help="registry folder")
    parser.add_argument("--config", type=Path, default=None, help="config file for every scan")


@dataclass(frozen=True, slots=True)
class App:
    name: str  # unique within the batch; the file name of its JSON
    paths: tuple[Path, ...]


@dataclass
class _Running:
    app: App
    process: subprocess.Popen[bytes]
    started: float
    stderr: IO[bytes]
    stderr_path: Path


@dataclass
class _Outcome:
    app: App
    status: str
    exit_code: int | None
    duration: float
    stderr: str = ""


@dataclass
class _Batch:
    out: Path
    timeout: float
    max_memory: int | None
    scan_args: list[str]
    outcomes: list[_Outcome] = field(default_factory=list)


_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _name(path: Path) -> str:
    stem = path.name.removesuffix("/")
    for suffix in (*APP_SUFFIXES, ".app"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
    return _UNSAFE.sub("_", stem).strip("._") or "app"


def _unique(apps: Sequence[tuple[Path, ...]]) -> list[App]:
    used: set[str] = set()
    out = []
    for paths in apps:
        base = name = _name(paths[0])
        count = 1
        while name in used:  # also when another file is itself named "<base>-2"
            count += 1
            name = f"{base}-{count}"
        used.add(name)
        out.append(App(name, paths))
    return out


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _csv_row(row: dict[str, Any]) -> dict[str, Any]:
    """The row with text cells a spreadsheet would run as a formula made plain text.

    App ids, versions and names come from the scanned apps. Excel, Sheets and LibreOffice treat
    a cell that starts with = + - or @ as a formula, so such a cell gets a leading apostrophe.
    The JSON Lines file keeps the values as they are."""
    return {
        key: f"'{value}" if isinstance(value, str) and value.startswith(_FORMULA_START) else value
        for key, value in row.items()
    }


MAX_FOLDER_DEPTH = 8  # folders inside folders that are searched for apps


def _entries(folder: Path) -> list[Path]:
    """A folder's entries, or none (with a warning) if it cannot be read: one locked folder
    must not stop a batch over a large tree."""
    try:
        return sorted(folder.iterdir())
    except OSError as e:
        print(f"sdklens: skipped {folder}: {e.strerror or e}", file=sys.stderr)
        return []


def _has_info_plist(folder: Path) -> bool:
    """An iOS app folder. False when the folder cannot be read (older Pythons raise there)."""
    try:
        return (folder / "Info.plist").is_file()
    except OSError:
        return False


def _from_folder(folder: Path, depth: int = 0) -> list[tuple[Path, ...]]:
    """The apps in a folder and the folders inside it. APKs in one folder are grouped into apps
    by name (a base APK and its splits); a folder with an Info.plist is an iOS app."""
    apps: list[tuple[Path, ...]] = []
    entries = _entries(folder)
    apks = [e for e in entries if e.is_file() and not e.is_symlink() and e.suffix.lower() == ".apk"]
    groups = group_apks(apks)
    if len(groups) == 1 and depth > 0:
        apps.append((folder,))  # a subfolder of one app's split APKs: named after the folder
    else:
        apps += groups
    for entry in entries:
        if entry.is_symlink():
            continue  # never follow links out of the folder
        if (
            entry.is_file()
            and entry.suffix.lower() in APP_SUFFIXES
            and entry.suffix.lower() != ".apk"
        ):
            apps.append((entry,))
        elif entry.is_dir():
            # Info.plist first; a `.app` folder without one is searched like any folder, since
            # Android package names can end in .app too (com.example.app/com.example.app/*.apk).
            if _has_info_plist(entry):
                apps.append((entry,))
            elif depth < MAX_FOLDER_DEPTH:
                apps += _from_folder(entry, depth + 1)
    return apps


def _from_list(listfile: Path) -> list[tuple[Path, ...]]:
    base = listfile.parent
    apps: list[tuple[Path, ...]] = []
    for line in listfile.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        paths = tuple(base / p.strip() for p in line.split("\t") if p.strip())
        if paths:
            apps.append(paths)
    return apps


def find_apps(source: Path) -> list[App]:
    """The apps a folder or list file names, each with a unique output name."""
    if source.is_dir():
        return _unique(_from_folder(source))
    if source.is_file():
        return _unique(_from_list(source))
    raise FileNotFoundError(f"{source}: no such folder or list file")


def _done(path: Path, registry_hash: str | None = None) -> bool:
    """True when an app's JSON is a finished scan (written whole, with its run manifest), and,
    with `registry_hash`, made with that registry."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(doc, dict) or not isinstance(doc.get("run"), dict):
        return False
    return registry_hash is None or doc["run"].get("registry_content_hash") == registry_hash


def _limit_memory(mib: int) -> None:  # pragma: no cover - runs in the child process
    try:
        import resource

        size = mib << 20
        resource.setrlimit(resource.RLIMIT_AS, (size, size))
    except (ImportError, ValueError, OSError):
        pass  # not supported here (macOS does not enforce RLIMIT_AS)


def _start(batch: _Batch, app: App) -> _Running:
    work = batch.out / ".work"
    work.mkdir(parents=True, exist_ok=True)
    target = batch.out / "apps" / f"{app.name}.json"
    command = [
        sys.executable,
        "-m",
        "sdklens",
        "scan",
        "--quiet",
        "--format",
        "json",
        "-o",
        str(target.absolute()),
        *batch.scan_args,
        "--",  # app paths come from file names: never read them as options
        *(str(p.absolute()) for p in app.paths),
    ]
    stderr_path = work / f"{app.name}.stderr"
    stderr = stderr_path.open("wb")
    memory = batch.max_memory
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=stderr,
        preexec_fn=(lambda: _limit_memory(memory)) if memory and sys.platform != "win32" else None,
    )
    return _Running(app, process, time.monotonic(), stderr, stderr_path)


def _finish(batch: _Batch, running: _Running, timed_out: bool) -> None:
    running.stderr.close()
    try:
        text = running.stderr_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    running.stderr_path.unlink(missing_ok=True)
    code = running.process.returncode
    duration = round(time.monotonic() - running.started, 3)
    target = batch.out / "apps" / f"{running.app.name}.json"
    if timed_out:
        status = TIMEOUT
        target.unlink(missing_ok=True)
    elif code == 0 and _done(target):
        status = COMPLETE
    else:
        status = ERROR
        target.unlink(missing_ok=True)
    batch.outcomes.append(_Outcome(running.app, status, code, duration, text[-STDERR_TAIL:]))


# Output files never fail on text they cannot encode (a lone surrogate in a file name).
_TEXT: dict[str, Any] = {"encoding": "utf-8", "errors": "replace"}
_CSV: dict[str, Any] = {**_TEXT, "newline": ""}


def _run_all(batch: _Batch, todo: Sequence[App], jobs: int) -> None:
    queue = list(todo)
    running: list[_Running] = []
    while queue or running:
        while queue and len(running) < jobs:
            running.append(_start(batch, queue.pop(0)))
        # Wake at the next deadline at the latest, so a scan is checked when its time is up.
        now = time.monotonic()
        next_deadline = min(item.started + batch.timeout for item in running)
        time.sleep(max(0.0, min(POLL, next_deadline - now)))
        still: list[_Running] = []
        for item in running:
            # The time limit first: a scan seen to have exited only after its deadline did
            # not finish in time (it may have exited between two checks, but not provably).
            over = time.monotonic() - item.started > batch.timeout
            if over:
                if item.process.poll() is None:
                    item.process.kill()
                item.process.wait()
                _finish(batch, item, timed_out=True)
            elif item.process.poll() is not None:
                _finish(batch, item, timed_out=False)
            else:
                still.append(item)
        running = still


def _load(path: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _first_input(doc: dict[str, Any]) -> dict[str, Any]:
    inputs = (doc.get("run") or {}).get("inputs") or [{}]
    first = inputs[0]
    return first if isinstance(first, dict) else {}


def _kids_settings(entry: dict[str, Any] | None) -> str:
    """The kids report's settings for one SDK, as `key=status` pairs."""
    return ";".join(
        f"{s.get('key')}={s.get('status')}" for s in (entry or {}).get("settings") or []
    )


def _finding_rows(app: App, doc: dict[str, Any]) -> Iterator[dict[str, Any]]:
    first = _first_input(doc)
    identity = doc.get("app") or {}
    reports = doc.get("reports") or {}
    origin = {s["sdk_id"]: s for s in (reports.get("origin") or {}).get("sdks", [])}
    kids = {s["sdk_id"]: s for s in (reports.get("kids") or {}).get("sdks", [])}
    for f in doc.get("findings") or []:
        o = origin.get(f.get("sdk_id"), {})
        ownership = f.get("ownership") or {}
        yield {
            "app": app.name,
            "input": first.get("name"),
            "sha256": first.get("sha256"),
            "app_id": identity.get("id"),
            "platform": identity.get("platform"),
            "sdk_id": f.get("sdk_id"),
            "sdk_name": f.get("name"),
            "category": f.get("category"),
            "version": f.get("version"),
            "confidence": f.get("confidence"),
            "set_up_only": bool(f.get("set_up_only")),
            "independent_sources": len(f.get("independent_sources") or []),
            "signal_kinds": ";".join(sorted((f.get("signal_counts") or {}).keys())),
            "countries": ";".join(ownership.get("countries") or []),
            "detection": f.get("detection"),
            "owners": ";".join(ownership.get("owners") or []),
            "ultimate_parents": ";".join(ownership.get("ultimate_parents") or []),
            "origin_status": o.get("status"),
            "us_lists": ";".join(
                f"{m.get('entity')}: {','.join(m.get('lists') or [])}"
                for m in o.get("us_lists") or []
            ),
            "kids_settings": _kids_settings(kids.get(f.get("sdk_id"))),
        }


def _app_row(app: App, doc: dict[str, Any] | None, outcome: _Outcome | None) -> dict[str, Any]:
    row: dict[str, Any] = dict.fromkeys(APP_COLUMNS)
    row["app"] = app.name
    row["input"] = "\t".join(p.name for p in app.paths)
    if doc is not None:
        run = doc.get("run") or {}
        first = _first_input(doc)
        identity = doc.get("app") or {}
        row.update(
            sha256=first.get("sha256"),
            app_id=identity.get("id"),
            platform=identity.get("platform"),
            app_version=identity.get("version_name"),
            registry_version=run.get("registry_version"),
            status=run.get("status"),
            findings=run.get("findings"),
            unreadable=run.get("unreadable"),
            exit_code=0,
            duration_seconds=run.get("duration_seconds"),
            peak_rss_bytes=run.get("peak_rss_bytes"),
        )
    elif outcome is not None:
        row.update(
            status=outcome.status, exit_code=outcome.exit_code, duration_seconds=outcome.duration
        )
    return row


def _tables(batch: _Batch, apps: Sequence[App]) -> tuple[int, int]:
    """Writes apps.csv, findings.csv, findings.jsonl and errors.jsonl; returns the number of
    apps scanned and failed."""
    outcomes = {o.app.name: o for o in batch.outcomes}
    scanned = failed = 0
    with contextlib.ExitStack() as stack:
        apps_csv = csv.DictWriter(
            stack.enter_context((batch.out / "apps.csv").open("w", **_CSV)),
            fieldnames=APP_COLUMNS,
        )
        findings_csv = csv.DictWriter(
            stack.enter_context(
                (batch.out / "findings.csv").open(
                    "w", newline="", encoding="utf-8", errors="replace"
                )
            ),
            fieldnames=FINDING_COLUMNS,
        )
        jsonl = stack.enter_context((batch.out / "findings.jsonl").open("w", **_TEXT))
        errors = stack.enter_context((batch.out / "errors.jsonl").open("w", **_TEXT))
        apps_csv.writeheader()
        findings_csv.writeheader()
        for app in apps:
            doc = _load(batch.out / "apps" / f"{app.name}.json")
            outcome = outcomes.get(app.name)
            if doc is not None and isinstance(doc.get("run"), dict):
                scanned += 1
                for row in _finding_rows(app, doc):
                    findings_csv.writerow(_csv_row(row))
                    jsonl.write(json.dumps(row, ensure_ascii=False) + "\n")
                apps_csv.writerow(_csv_row(_app_row(app, doc, None)))
                continue
            failed += 1
            status = outcome.status if outcome else "not_run"
            apps_csv.writerow(_csv_row(_app_row(app, None, outcome)))
            record = {
                "app": app.name,
                "paths": [str(p) for p in app.paths],
                "status": status,
                "exit_code": outcome.exit_code if outcome else None,
                "duration_seconds": outcome.duration if outcome else None,
                "stderr": outcome.stderr if outcome else "",
            }
            errors.write(json.dumps(record, ensure_ascii=False) + "\n")
    return scanned, failed


TOP_SDKS = 15


def _read_csv(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except OSError:
        return []


def summary_markdown(out: Path, summary: dict[str, Any]) -> str:
    """A one-page view of a batch, from apps.csv and findings.csv."""
    apps = _read_csv(out / "apps.csv")
    findings = _read_csv(out / "findings.csv")
    by_status = Counter(a.get("status") or "" for a in apps)
    sdk_apps: dict[str, set[str]] = {}
    names: dict[str, str] = {}
    flagged: dict[str, set[str]] = {"listed": set(), "review": set()}
    unknown: set[str] = set()
    for f in findings:
        sdk_apps.setdefault(f["sdk_id"], set()).add(f["app"])
        names[f["sdk_id"]] = f["sdk_name"]
        if f.get("origin_status") in flagged:
            flagged[f["origin_status"]].add(f["app"])
        if f.get("origin_status") in ("parent_unknown", "owner_unknown"):
            unknown.add(f["app"])
    lines = [
        "# Batch summary",
        "",
        f"sdklens {md(summary['sdklens_version'])}, registry "
        f"{md(summary['registry_version'] or 'unversioned')}, started {md(summary['started_at'])}.",
        "",
        f"- Apps: {summary['apps']}; scanned {summary['scanned']}, failed {summary['failed']}"
        + (" (see errors.jsonl)" if summary["failed"] else ""),
        f"- Scanned completely: {by_status.get(COMPLETE, 0)}; with unreadable parts: "
        f"{by_status.get(INCOMPLETE, 0)}",
        f"- SDK rows: {len(findings)}, {len(sdk_apps)} different SDKs",
        f"- Apps with an SDK whose owner chain has a country on a chosen list: "
        f"{len(flagged['listed'])}",
        f"- Apps with an SDK to review (stake or other reason): {len(flagged['review'])}",
        f"- Apps with an SDK whose owner or parent is not recorded: {len(unknown)}",
        "",
        "These counts are evidence for review, not a legal finding. Each app's report is in "
        "`apps/`.",
    ]
    if sdk_apps:
        lines += ["", f"## Most common SDKs (top {min(TOP_SDKS, len(sdk_apps))})", ""]
        lines += ["| SDK | Apps |", "|---|---|"]
        top = sorted(sdk_apps.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:TOP_SDKS]
        lines += [f"| {md(names[i])} | {len(a)} |" for i, a in top]
    if flagged["listed"]:
        lines += ["", "## Apps with a listed-country SDK", ""]
        lines += [f"- {md(a)}" for a in sorted(flagged["listed"])]
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace) -> int:
    if args.jobs < 1 or args.timeout <= 0:
        say("--jobs must be 1 or more and --timeout above 0")
        return USAGE
    try:
        apps = find_apps(args.source)
    except (OSError, UnicodeDecodeError) as e:
        say(f"cannot read {args.source}: {e}")
        return USAGE
    if not apps:
        say(f"no apps found in {args.source}")
        return USAGE
    out: Path = args.out
    (out / "apps").mkdir(parents=True, exist_ok=True)
    scan_args: list[str] = []
    for flag, value in (("--registry", args.registry), ("--config", args.config)):
        if value is not None:
            scan_args += [flag, str(value.resolve())]
    try:  # the registry the scans will use, as `sdklens scan` resolves it
        root = args.registry or config_registry(args.config, Path.cwd()) or default_root()
        registry = load(root)
    except (ConfigError, RegistryError) as e:
        say(str(e))
        return USAGE
    registry_hash = registry.content_hash or None
    batch = _Batch(out, args.timeout, args.max_memory, scan_args)
    started_at = runinfo.iso(runinfo.utc_now())
    started = time.monotonic()
    todo, stale = [], 0
    for app in apps:
        target = out / "apps" / f"{app.name}.json"
        if not args.resume or not _done(target):
            todo.append(app)
        elif not _done(target, registry_hash):
            todo.append(app)  # a finished scan, but made with another registry
            stale += 1
    if stale:
        say(f"{stale} app(s) were scanned with another registry; scanning them again")
    skipped = len(apps) - len(todo)
    for app in todo:
        (out / "apps" / f"{app.name}.json").unlink(missing_ok=True)
    _run_all(batch, todo, args.jobs)
    scanned, failed = _tables(batch, apps)
    summary = {
        "sdklens_version": __version__,
        "python_version": runinfo.python_version(),
        "platform": runinfo.host(),
        "started_at": started_at,
        "duration_seconds": round(time.monotonic() - started, 3),
        "registry_version": registry.version or None,
        "registry_content_hash": registry_hash,
        "registry_sdks": len(registry.sdks),
        "options": {
            "jobs": args.jobs,
            "timeout": args.timeout,
            "max_memory_mib": args.max_memory,
            "resume": args.resume,
            "registry": str(args.registry) if args.registry else None,
            "config": str(args.config) if args.config else None,
        },
        "apps": len(apps),
        "skipped_already_done": skipped,
        "scanned": scanned,
        "failed": failed,
    }
    (out / "batch.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(summary_markdown(out, summary), encoding="utf-8")
    with contextlib.suppress(OSError):
        (out / ".work").rmdir()
    say(
        f"{len(apps)} app(s): {scanned} scanned, {failed} failed (see {out / 'errors.jsonl'})",
    )
    return FAILED if failed else OK
