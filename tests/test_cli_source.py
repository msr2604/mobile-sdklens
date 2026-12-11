"""`sdklens scan --source` and `--gradle-deps`: source alone, and compared with an app."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sdklens.cli import main
from test_cli import _app

FIXTURES = Path(__file__).parent / "fixtures" / "source"
PROJECT = FIXTURES / "android_app"


def _json(capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    doc: dict[str, object] = json.loads(capsys.readouterr().out)
    return doc


def test_source_alone(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", "--source", str(PROJECT)]) == 0
    doc = _json(capsys)
    app = doc["app"]
    assert isinstance(app, dict)
    assert app["input_kind"] == "source" and app["id"] == "com.example.app"
    findings = {f["sdk_id"]: f for f in doc["findings"]}  # type: ignore[attr-defined]
    assert {"google_mobile_ads", "sentry", "appsflyer"} <= set(findings)
    assert findings["google_mobile_ads"]["confidence"] == "medium"
    assert findings["google_mobile_ads"]["version"] == "23.4.0"
    assert findings["google_mobile_ads"]["evidence"][0]["kind"] == "lockfile"
    # Only in a test or debug configuration, or only for iOS: not a finding.
    assert "mixpanel" not in findings
    settings = {s["key"]: s for s in doc["settings"]}  # type: ignore[attr-defined]
    tag = settings["setTagForChildDirectedTreatment"]
    assert tag["status"] == "found_in_source"
    assert tag["value"] == "RequestConfiguration.TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE"
    assert tag["location"] == "app/src/main/java/com/example/app/App.kt:10"
    source = doc["source"]
    assert isinstance(source, dict)
    assert source["dependency_counts"]["maven"] >= 10
    assert source["code_settings"][0]["key"] == "setTagForChildDirectedTreatment"
    assert doc["comparison"] is None
    kids = doc["reports"]["kids"]  # type: ignore[index]
    statuses = {s["key"]: s["status"] for x in kids["sdks"] for s in x["settings"]}
    assert statuses["setTagForChildDirectedTreatment"] == "found_in_source"


def test_project_folder_as_path_is_read_as_source(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(PROJECT), "--reports", ""]) == 0
    assert _json(capsys)["app"]["input_kind"] == "source"  # type: ignore[index]


def test_app_compared_with_source(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    apk = _app(tmp_path)
    assert main(["scan", str(apk), "--source", str(PROJECT), "--reports", ""]) == 0
    doc = _json(capsys)
    findings = {f["sdk_id"]: f for f in doc["findings"]}  # type: ignore[attr-defined]
    assert findings["google_mobile_ads"]["confidence"] == "high"
    kinds = {e["kind"] for e in findings["google_mobile_ads"]["evidence"]}
    assert "lockfile" in kinds
    comparison = doc["comparison"]
    assert isinstance(comparison, dict)
    presence = {c["sdk_id"]: c["presence"] for c in comparison["sdks"]}
    assert presence["google_mobile_ads"] == "both"
    assert presence["sentry"] == "only_in_source"
    assert presence["firebase_analytics"] == "both"
    assert comparison["summary"]["both"] >= 2
    assert set(comparison["explanations"]) == {
        "both",
        "only_in_source",
        "only_in_build",
        "version_mismatch",
    }
    settings = {s["key"]: s for s in doc["settings"]}  # type: ignore[attr-defined]
    assert settings["setTagForChildDirectedTreatment"]["status"] == "found_in_source"


def test_markdown_explains_the_comparison(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    apk = _app(tmp_path)
    args = ["scan", str(apk), "--source", str(PROJECT), "--format", "markdown", "--full"]
    assert main(args) == 0
    text = capsys.readouterr().out
    assert "## Source compared with the app" in text
    assert "### Only in the source: declared, not found in the app" in text
    assert "### SDKs the source declares" in text
    assert "found in the source code" in text


def test_config_source_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    apk = _app(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)  # the config file is read from the current folder only
    (work / "sdklens.toml").write_text(f'source = "{PROJECT.as_posix()}"\nreports = []\n')
    assert main(["scan", str(apk)]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["comparison"] is not None
    assert "config sets source = " in captured.err


def test_gradle_deps_alone(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["scan", "--gradle-deps", str(FIXTURES / "gradle-dependencies.txt"), "--reports", ""]
    assert main(args) == 0
    doc = _json(capsys)
    ids = {f["sdk_id"] for f in doc["findings"]}  # type: ignore[attr-defined]
    assert {"google_mobile_ads", "google_ump", "sentry"} <= ids
    assert "mixpanel" not in ids  # test classpath only
    app = doc["app"]
    assert isinstance(app, dict) and app["id"] is None  # a Gradle report alone names no app


def test_gradle_deps_with_no_dependency_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "deps.txt"
    empty.write_text("")
    assert main(["scan", "--gradle-deps", str(empty)]) == 2
    assert "no dependency was read" in capsys.readouterr().err


def test_source_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", "--source", str(tmp_path / "missing")]) == 2
    assert "not a folder" in capsys.readouterr().err
    assert main(["scan", "--gradle-deps", str(tmp_path / "missing.txt")]) == 2
