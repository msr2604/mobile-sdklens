from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import El, apk, dex, manifest_tree
from sdklens import __version__
from sdklens.cli import main
from sdklens.cli.main import output_path
from sdklens.cli.messages import say
from sdklens.reports.scan import SCHEMA_VERSION


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"sdklens {__version__}"


def test_registry_validate_passes_on_repo_registry(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["registry", "validate"]) == 0
    assert "0 error(s)" in capsys.readouterr().out


def test_registry_validate_fails_on_bad_registry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["registry", "validate", "--registry", str(tmp_path)]) == 1
    assert "error" in capsys.readouterr().err


def test_python_dash_m_registry() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "sdklens.registry", "validate"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr


# --- scan ---------------------------------------------------------------------------------


def _app(tmp_path: Path) -> Path:
    tree = manifest_tree(
        components=[("activity", "com.google.android.gms.ads.AdActivity")],
        app_meta={
            "com.google.android.gms.ads.APPLICATION_ID": "ca-app-pub-0~0",
            "firebase_analytics_collection_enabled": False,
        },
        permissions=["android.permission.ACCESS_FINE_LOCATION"],
        app_class="com.example.app.App",
    )
    return apk(
        tmp_path / "app.apk",
        tree,
        {
            "classes.dex": dex(
                [
                    "com.google.android.gms.ads.MobileAds",
                    "com.google.android.gms.measurement.AppMeasurement",
                    "com.example.app.App",
                    "io.exampletrack.Tracker",
                ]
            ),
            "play-services-ads-lite.properties": b"version=24.0.0\n",
            "firebase-analytics.properties": b"version=22.1.2\n",
        },
    )


def test_scan_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(_app(tmp_path))]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema_version"] == SCHEMA_VERSION == 5
    assert set(doc) == {
        "schema_version",
        "tool",
        "app",
        "summary",
        "findings",
        "ad_networks",
        "settings",
        "age_signals",
        "permissions",
        "data_reach",
        "queries",
        "privacy_manifests",
        "entitlements",
        "unmatched",
        "unreadable",
        "notes",
        "stats",
        "limits",
        "display",
        "reports",
        "frameworks",
        "source",
        "comparison",
        "run",
    }
    assert doc["frameworks"] == []  # a native app
    assert set(doc["reports"]) == {"origin", "kids"}  # both reports by default
    assert doc["display"] == {"min_confidence": "low", "hidden_findings": 0, "hidden_sdk_ids": []}
    assert doc["app"]["id"] == "com.example.app" and doc["app"]["files"] == ["app.apk"]
    found = {f["sdk_id"]: f for f in doc["findings"]}
    assert set(found) == {"google_mobile_ads", "firebase_analytics"}
    assert found["google_mobile_ads"]["confidence"] == "medium"  # one Android library
    assert found["google_mobile_ads"]["independent_sources"] == ["android_library"]
    assert found["google_mobile_ads"]["signal_counts"]["class_prefix"] >= 1
    assert found["google_mobile_ads"]["version"] is None  # play-services-ads-lite is not named
    assert found["firebase_analytics"]["version"] == "22.1.2"
    assert found["firebase_analytics"]["owner_known"] is True
    owned = found["firebase_analytics"]["ownership"]
    assert owned["owners"] == ["Google LLC"]
    assert owned["ultimate_parents"] == ["Alphabet Inc."]
    assert owned["countries"] == ["US"]
    assert owned["sources_disagree"] is False
    fact = owned["facts"][0]
    assert fact["field"] == "owner" and fact["source_url"].startswith("https://")
    assert fact["retrieved"] == "2026-12-01" and fact["confidence"] == "medium"
    assert set(fact) >= {"scope", "control_type", "valid_to", "conflicts_with", "disputed"}
    settings = {s["key"]: s["status"] for s in doc["settings"]}
    assert settings["firebase_analytics_collection_enabled"] == "at_documented_value"
    assert settings["google_analytics_adid_collection_enabled"] == "not_found"
    assert settings["setAgeRestrictedTreatment"] == "set_in_code"
    assert "io.exampletrack" in [r["root"] for r in doc["unmatched"]["package_roots"]]
    assert [c["category"] for c in doc["data_reach"]["categories"]] == ["location_precise"]
    assert doc["age_signals"] == [
        {
            "sdk_id": "google_play_age_signals",
            "name": "Google Play Age Signals API",
            "found": False,
            "kind": "sdk",
            "below_min_confidence": False,
            "evidence": [],
        }
    ]
    assert "not legal advice" in doc["limits"]


def test_scan_markdown_to_file(tmp_path: Path) -> None:
    out = tmp_path / "report.md"
    assert (
        main(["scan", str(_app(tmp_path)), "--format", "markdown", "--full", "-o", str(out)]) == 0
    )
    text = out.read_text()
    assert text.startswith("# sdklens scan: com.example.app")
    row = "| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | found (medium) |"
    assert row in text
    assert "- Ultimate parent: Alphabet Inc." in text
    assert "Countries by rule: owner incorporation US" in text
    assert "(<https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45" in text
    assert "set in code: not visible in a built app" in text
    assert "`io.exampletrack`" in text


def test_scan_unreadable_input_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.apk"
    bad.write_bytes(b"nope")
    assert main(["scan", str(bad)]) == 3
    assert "not a zip" in capsys.readouterr().err


def test_scan_usage_errors_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(tmp_path / "missing.apk")]) == 2
    assert main(["scan", str(_app(tmp_path)), "--registry", str(tmp_path / "none")]) == 2
    assert "registry" in capsys.readouterr().err
    assert main(["scan"]) == 2  # neither an app nor --source
    assert "--source" in capsys.readouterr().err


# --- run manifest -------------------------------------------------------------------------


def test_run_manifest(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    app = _app(tmp_path)
    assert main(["scan", str(app)]) == 0
    run = json.loads(capsys.readouterr().out)["run"]
    assert run["sdklens_version"] == __version__
    assert run["python_version"].count(".") == 2
    assert run["readytoship_version"]
    assert run["registry_path"] == "(built in)"
    assert run["registry_version"] and run["registry_sdks"] > 0
    assert run["registry_content_hash"]
    assert run["config_path"] is None and run["config_sha256"] is None
    (given,) = run["inputs"]
    assert given == {
        "name": "app.apk",
        "kind": "file",
        "size": app.stat().st_size,
        "sha256": hashlib.sha256(app.read_bytes()).hexdigest(),
    }
    assert run["started_at"].endswith("Z") and run["duration_seconds"] >= 0
    assert run["peak_rss_bytes"] is None or run["peak_rss_bytes"] > 1 << 20
    assert (run["status"], run["findings"], run["unreadable"]) == ("complete", 2, 0)


def test_run_manifest_tells_incomplete_from_nothing_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = apk(tmp_path / "empty.apk", manifest_tree())  # no DEX code: unreadable parts
    assert main(["scan", str(empty), "--format", "markdown"]) == 0
    text = capsys.readouterr().out
    assert "scan incomplete" in text
    assert main(["scan", str(empty)]) == 0
    run = json.loads(capsys.readouterr().out)["run"]
    assert (run["status"], run["findings"]) == ("incomplete", 0)


# --- output files -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("output", "several", "expected"),
    [
        ("report.json", False, "report.json"),
        ("report.json", True, "report.md"),
        ("eu.pretix.pretixscan.droid_103", True, "eu.pretix.pretixscan.droid_103.md"),
        ("scan.v2", True, "scan.v2.md"),
        ("scan.SARIF", True, "scan.md"),
    ],
)
def test_output_names_keep_dotted_names(output: str, several: bool, expected: str) -> None:
    assert output_path(Path(output), "markdown", several).name == expected


def test_several_formats_are_written_all_or_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = _app(tmp_path)
    out = tmp_path / "out" / "eu.pretix.scan_103"
    out.parent.mkdir()
    assert main(["scan", str(app), "--format", "json,markdown", "-o", str(out)]) == 0
    assert sorted(p.name for p in out.parent.iterdir()) == [
        "eu.pretix.scan_103.json",
        "eu.pretix.scan_103.md",
    ]
    second = tmp_path / "fail"
    second.mkdir()
    (second / "r.md").mkdir()  # the Markdown target cannot be written
    assert main(["scan", str(app), "--format", "json,markdown", "-o", str(second / "r")]) == 2
    assert "cannot write" in capsys.readouterr().err
    assert sorted(p.name for p in second.iterdir()) == ["r.md"]  # no JSON left behind


# --- exit codes ---------------------------------------------------------------------------


def test_empty_source_folder_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "README.md").write_text("no build files here")
    assert main(["scan", "--source", str(tmp_path)]) == 2
    assert "no dependency file" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a non-root POSIX")
def test_permission_error_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    locked = tmp_path / "locked"
    locked.mkdir()
    apk(locked / "base.apk", manifest_tree())
    locked.chmod(0)
    try:
        assert main(["scan", str(locked)]) == 3
    finally:
        locked.chmod(0o700)
    err = capsys.readouterr().err
    assert "Traceback" not in err and "ermission" in err


def test_two_base_apks_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    one = apk(tmp_path / "one.apk", manifest_tree())
    two = apk(tmp_path / "two.apk", manifest_tree())
    assert main(["scan", str(one), str(two)]) == 2
    assert "more than one base APK" in capsys.readouterr().err


def test_stderr_shows_control_characters(capsys: pytest.CaptureFixture[str]) -> None:
    say("bad\x1b]0;pwned\x07name‮.apk")
    err = capsys.readouterr().err
    assert "\x1b" not in err and "‮" not in err and "\\x1b]0;pwned" in err


def test_output_to_a_device_or_pipe(tmp_path: Path) -> None:
    # /dev/null cannot get a temporary file next to it, so it is written directly.
    assert main(["scan", str(_app(tmp_path)), "-o", os.devnull]) == 0


def test_output_file_keeps_the_umask_permissions(tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    assert main(["scan", str(_app(tmp_path)), "-o", str(out)]) == 0
    umask = os.umask(0o022)
    os.umask(umask)
    assert out.stat().st_mode & 0o777 == 0o666 & ~umask
    assert not list(tmp_path.glob(".*sdklens-tmp"))


def test_format_error_names_the_flag_typed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["scan", str(_app(tmp_path)), "--format", "html"]) == 2
    err = capsys.readouterr().err
    assert "--format: unknown format html" in err and "--formats" not in err


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs a non-root POSIX")
def test_unreadable_folder_is_named(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    locked = tmp_path / "noperm"
    locked.mkdir()
    locked.chmod(0)
    try:
        assert main(["scan", str(locked)]) == 3
    finally:
        locked.chmod(0o700)
    err = capsys.readouterr().err
    assert "noperm" in err and "Info.plist" not in err


def test_folder_inputs_are_hashed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "split"
    folder.mkdir()
    _app(tmp_path).rename(folder / "base.apk")
    assert main(["scan", str(folder)]) == 0
    (entry,) = json.loads(capsys.readouterr().out)["run"]["inputs"]
    assert entry["kind"] == "folder" and entry["size"] == (folder / "base.apk").stat().st_size
    assert entry["sha256"] and len(entry["sha256"]) == 64
    assert main(["scan", str(folder)]) == 0  # the same files give the same hash
    assert json.loads(capsys.readouterr().out)["run"]["inputs"][0]["sha256"] == entry["sha256"]


def test_min_confidence_high_says_what_it_hid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = [
        "scan",
        str(_app(tmp_path)),
        "--min-confidence",
        "high",
        "--format",
        "markdown",
        "--full",
    ]
    assert main(args) == 0
    captured = capsys.readouterr()
    assert "hid all" in captured.err
    out = captured.out
    assert "no ad, analytics, attribution or tracking SDK from the registry found" not in out
    assert "hidden below the chosen confidence" in out
    assert "SDK(s) below it are hidden" in out  # the COPPA context line


def test_manifest_settings_are_read_the_way_android_reads_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tree = manifest_tree()
    app_el = tree.children[-1]
    app_el.children += [
        # the same key twice: Android keeps the last one
        El("meta-data", {"name": "firebase_analytics_collection_enabled", "value": True}),
        El("meta-data", {"name": "firebase_analytics_collection_enabled", "value": False}),
        # text, not a boolean: an SDK that asks for a boolean gets its default instead
        El("meta-data", {"name": "google_analytics_adid_collection_enabled", "value": "FALSE"}),
        # inside a component: not among the application's settings
        El(
            "activity",
            {"name": ".Other"},
            [El("meta-data", {"name": "firebase_analytics_collection_deactivated", "value": True})],
        ),
    ]
    files = {
        "classes.dex": dex(["com.example.app.Main"]),
        "firebase-analytics.properties": b"version=22.1.2\n",
    }
    assert main(["scan", str(apk(tmp_path / "app.apk", tree, files))]) == 0
    doc = json.loads(capsys.readouterr().out)
    settings = {s["key"]: (s["status"], s["value"]) for s in doc["settings"]}
    assert settings["firebase_analytics_collection_enabled"] == ("at_documented_value", "false")
    assert settings["google_analytics_adid_collection_enabled"] == (
        "differs_from_documented_value",
        '"FALSE" (text, not a boolean: the SDK may not read it as false)',
    )
    assert settings["firebase_analytics_collection_deactivated"] == ("not_found", None)


def test_scan_to_a_file_prints_a_short_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = _app(tmp_path)
    assert main(["scan", str(app), "-o", str(tmp_path / "r.json")]) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    assert (
        "SDK found" in captured.err
        or "SDKs found" in captured.err
        and "Report written: r.json" in captured.err
    )
    assert "not legal advice" in captured.err
    assert main(["scan", str(app), "-o", str(tmp_path / "r.json"), "--quiet"]) == 0
    assert capsys.readouterr().err == ""
    # to stdout: the report only, so it can be piped
    assert main(["scan", str(app)]) == 0
    assert "found" not in capsys.readouterr().err


def test_markdown_is_short_unless_full_is_asked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = _app(tmp_path)
    assert main(["scan", str(app), "--format", "markdown"]) == 0
    short = capsys.readouterr().out
    assert main(["scan", str(app), "--format", "markdown", "--full"]) == 0
    full = capsys.readouterr().out
    assert "## In short" in short and "## In short" in full
    assert "## Details" in full and "## Details" not in short
    assert "## Country lists and rules" in full and "## Country lists and rules" not in short
    assert len(short.split()) < len(full.split())
    # JSON is the same with or without the flag
    assert main(["scan", str(app)]) == 0
    one = json.loads(capsys.readouterr().out)
    assert main(["scan", str(app), "--full"]) == 0
    two = json.loads(capsys.readouterr().out)
    one["run"] = two["run"] = None
    assert one == two


# --- the GitHub Action (action.yml) ---------------------------------------------------------

ACTION = Path(__file__).resolve().parents[1] / "action.yml"


def test_empty_config_file_switches_off_the_one_in_the_current_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # What the action does by default: a sdklens.toml in the workspace (which a pull request
    # controls) must not change the scan.
    app = _app(tmp_path)
    work = tmp_path / "workspace"
    work.mkdir()
    (work / "sdklens.toml").write_text('min_confidence = "high"\nreports = []\n')
    empty = tmp_path / "sdklens-no-config.toml"
    empty.write_bytes(b"")
    monkeypatch.chdir(work)
    assert main(["scan", str(app)]) == 0
    hidden = json.loads(capsys.readouterr().out)
    assert hidden["findings"] == [] and hidden["display"]["hidden_findings"]
    assert main(["scan", str(app), "--config", str(empty)]) == 0
    captured = capsys.readouterr()
    doc = json.loads(captured.out)
    assert doc["findings"] and not doc["display"]["hidden_findings"]
    assert "origin" in doc["reports"]
    assert "given with --config" in captured.err


def test_action_never_scans_without_an_explicit_config() -> None:
    text = ACTION.read_text(encoding="utf-8")
    scan = text.split("- name: Scan", 1)[1].split("- name:", 1)[0]
    assert "SDKLENS_CONFIG: ${{ inputs.config }}" in scan
    assert 'config="$RUNNER_TEMP/sdklens-no-config.toml"' in scan
    assert '--config "$config"' in scan


def test_action_python_never_imports_from_the_workspace(tmp_path: Path) -> None:
    # Composite steps run in the workspace, which a pull request controls. Without -I, Python
    # puts that folder first on its import path for `-m` and for a script read from stdin.
    text = ACTION.read_text(encoding="utf-8")
    calls = [
        line.strip()
        for line in text.splitlines()
        if re.search(r"(^|[/\s\"])python\"? ", line) and not line.strip().startswith("#")
    ]
    assert len(calls) == 3
    assert all(re.search(r"python\"? -I ", line) for line in calls), calls
    # and -I does what the action relies on, for both forms it uses
    (tmp_path / "json.py").write_text("raise SystemExit('imported from the workspace')\n")
    (tmp_path / "venv.py").write_text("raise SystemExit('imported from the workspace')\n")
    for args, stdin in (
        (["-I", "-"], "import json\nprint(json.dumps(1))\n"),
        (["-I", "-m", "venv", "--help"], None),
    ):
        done = subprocess.run(
            [sys.executable, *args], input=stdin, cwd=tmp_path, capture_output=True, text=True
        )
        assert done.returncode == 0 and "workspace" not in done.stderr, done.stderr


def test_action_check_step_escapes_workflow_commands(tmp_path: Path) -> None:
    text = ACTION.read_text(encoding="utf-8")
    lines = text.split("<<'PY'\n", 1)[1].split("\n        PY\n", 1)[0].splitlines()
    script = "\n".join(line.removeprefix("        ") for line in lines)
    hostile = "50%0A::set-output name=x::1\r\n::error file=a.py::injected ::stop-commands::t"
    sarif = {
        "runs": [
            {
                "results": [
                    {"ruleId": "sdklens/a\n::warning::b", "level": "note", "message": {}},
                    {"ruleId": "sdklens/sdk", "level": "warning", "message": {"text": hostile}},
                ]
            }
        ]
    }
    (tmp_path / "out.sarif").write_text(json.dumps(sarif), encoding="utf-8")
    env = {
        "SDKLENS_SARIF": str(tmp_path / "out.sarif"),
        "SDKLENS_FAIL_ON": "note",
        "GITHUB_OUTPUT": str(tmp_path / "github_output"),
    }
    done = subprocess.run(
        [sys.executable, "-I", "-c", script], capture_output=True, text=True, check=False, env=env
    )
    assert done.returncode == 1, done.stderr
    assert (tmp_path / "github_output").read_text() == "results=2\n"
    out = done.stdout.splitlines()
    assert out == [
        "sdklens: 2 result(s)",
        "::warning::sdklens/a : :warning: :b:",
        "::error::sdklens/sdk: 50%250A: :set-output name=x: :1 : :error file=a.py: :injected "
        ": :stop-commands: :t",
    ]
    # Each line is one command: nothing after the first `::name::` can start another.
    assert all("::" not in line[len("::warning::") :] for line in out[1:])


def test_action_check_step_shows_the_coverage_note_but_never_counts_it(tmp_path: Path) -> None:
    text = ACTION.read_text(encoding="utf-8")
    lines = text.split("<<'PY'\n", 1)[1].split("\n        PY\n", 1)[0].splitlines()
    script = "\n".join(line.removeprefix("        ") for line in lines)
    coverage = {
        "ruleId": "sdklens/scan/coverage",
        "level": "note",
        "message": {"text": "This scan is incomplete. 1 part could not be read."},
        "properties": {"incomplete": True},
    }
    (tmp_path / "out.sarif").write_text(json.dumps({"runs": [{"results": [coverage]}]}))

    def run(**extra: str) -> subprocess.CompletedProcess[str]:
        env = {
            "SDKLENS_SARIF": str(tmp_path / "out.sarif"),
            "SDKLENS_FAIL_ON": "note",
            "GITHUB_OUTPUT": str(tmp_path / "github_output"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"),
            **extra,
        }
        cmd = [sys.executable, "-I", "-c", script]
        return subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)

    done = run()
    assert done.returncode == 0, done.stderr  # `fail-on: note` does not trip on it
    assert done.stdout.splitlines() == [
        "sdklens: 0 result(s)",
        "::notice::This scan is incomplete. 1 part could not be read.",
    ]
    assert "This scan is incomplete." in (tmp_path / "summary.md").read_text()
    assert run(SDKLENS_FAIL_ON_INCOMPLETE="true").returncode == 1
