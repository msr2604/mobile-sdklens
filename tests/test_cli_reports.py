"""`sdklens scan` report options: --reports, --format (json, markdown, sarif),
--min-confidence, --country-lists, --config and sdklens.toml discovery and precedence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from helpers import apk, dex, manifest_tree
from sdklens.cli import main
from sdklens.registry import default_root


def _demo(folder: Path) -> Path:
    """An APK with JPush and Pushwoosh (code only) and AdMob (code + manifest): all three
    medium, since everything in a binary scan of a native Android app comes from one library
    (one source of evidence)."""
    folder.mkdir(parents=True, exist_ok=True)
    tree = manifest_tree(
        components=[("activity", "com.google.android.gms.ads.AdActivity")],
        permissions=["android.permission.ACCESS_FINE_LOCATION"],
        app_class="com.example.app.App",
    )
    classes = [
        "com.google.android.gms.ads.MobileAds",
        "cn.jpush.android.api.JPushInterface",
        "com.chartboost.sdk.Chartboost",
        "com.example.app.App",
    ]
    return apk(folder / "demo.apk", tree, {"classes.dex": dex(classes)})


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The demo APK in its own folder; the current folder is an empty one (no config)."""
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return _demo(tmp_path / "build")


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> dict[str, Any]:
    assert main(["scan", *argv]) == 0
    doc: dict[str, Any] = json.loads(capsys.readouterr().out)
    return doc


def test_default_runs_both_reports(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = _json(capsys, str(app))
    assert list(doc["reports"]) == ["origin", "kids"]
    origin = doc["reports"]["origin"]
    assert origin["summary"] == {
        "listed": 1,
        "review": 0,
        "not_listed": 1,
        "parent_unknown": 1,  # Pushwoosh: no parent recorded (news facts never count)
        "owner_unknown": 0,
        "sources_disagree": 1,
        "possible": 0,
        "listed_possible": 0,
        "review_possible": 0,
        "us_lists": 0,
        "owner_outside_us": 2,
        "stakes": 1,
    }
    assert [s["sdk_id"] for s in doc["reports"]["kids"]["sdks"]] == [
        "chartboost",
        "google_mobile_ads",
    ]


def test_reports_flag_picks_one(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert list(_json(capsys, str(app), "--reports", "kids")["reports"]) == ["kids"]
    assert _json(capsys, str(app), "--reports", "")["reports"] == {}


def test_markdown_sections_follow_the_scan_summary(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["scan", str(app), "--format", "markdown", "--full"]) == 0
    text = capsys.readouterr().out
    order = [
        text.index("> **Not legal advice; evidence for review.**"),
        text.index("## Summary"),
        text.index("### Next steps"),
        text.index("## SDKs"),
        text.index("## Details"),
        text.index("## What the app can reach"),
        text.index("## Country lists and rules"),
        text.index("## Children's data: rule context"),
        text.index("## How to read this report"),
    ]
    assert order == sorted(order)
    for once in ("## What the app can reach", "Age-signal APIs", "**Detection confidence**"):
        assert text.count(once) == 1


def test_min_confidence_hides_but_counts(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = _json(capsys, str(app), "--min-confidence", "high")
    assert doc["findings"] == []
    assert doc["display"] == {
        "min_confidence": "high",
        "hidden_findings": 3,
        "hidden_sdk_ids": ["chartboost", "google_mobile_ads", "jpush"],
    }
    assert doc["reports"]["origin"]["hidden_below_min_confidence"] == 3
    assert doc["run"]["findings"] == 3  # the manifest counts what was found, before hiding
    assert (
        main(["scan", str(app), "--format", "markdown", "--full", "--min-confidence", "high"]) == 0
    )
    text = capsys.readouterr().out
    assert "3 SDK(s) found with confidence below high are not shown" in text
    # U7: no contradiction between "hidden" and "nothing found"
    assert "No SDK from the registry was found" not in text
    assert "No SDK at or above `high` confidence; 3 lower-confidence SDK(s) hidden" in text
    assert [
        f["sdk_id"] for f in _json(capsys, str(app), "--min-confidence", "medium")["findings"]
    ] == ["chartboost", "google_mobile_ads", "jpush"]


def test_country_lists_flag(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    origin = _json(capsys, str(app), "--country-lists", "padfa")["reports"]["origin"]
    assert [c["id"] for c in origin["country_lists"]] == ["padfa"]
    assert origin["doj_context"] is None


def test_sarif(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = _json(capsys, str(app), "--format", "sarif")
    assert doc["version"] == "2.1.0" and doc["$schema"].endswith("sarif-2.1.0.json")
    assert len(doc["runs"]) == 1
    run = doc["runs"][0]
    driver = run["tool"]["driver"]
    assert driver["name"] == "sdklens" and driver["version"]
    rule_ids = [r["id"] for r in driver["rules"]]
    assert len(rule_ids) == len(set(rule_ids))
    assert all(r["shortDescription"]["text"] for r in driver["rules"])
    # Outside the current folder: the file name only, never a full path.
    assert run["artifacts"] == [{"location": {"uri": "demo.apk"}}]
    results = run["results"]
    assert results
    for r in results:
        assert r["ruleId"] == rule_ids[r["ruleIndex"]]
        assert r["level"] in ("note", "warning")
        assert r["message"]["text"]
        uri = r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        assert uri == run["artifacts"][0]["location"]["uri"]
    assert driver["version"] == driver["semanticVersion"]
    assert all(r["helpUri"] and r["help"]["text"] for r in driver["rules"])
    # M7: nothing for an SDK whose recorded countries are on no list (AdMob)
    origin = [r for r in results if r["ruleId"].startswith("sdklens/origin/")]
    assert {r["properties"]["sdk_id"] for r in origin} == {"jpush", "chartboost"}
    listed = next(r for r in origin if r["properties"]["sdk_id"] == "jpush")
    assert listed["ruleId"] == "sdklens/origin/country-list-match"
    assert listed["level"] == "note"
    disputed = next(r for r in origin if r["properties"]["sdk_id"] == "chartboost")
    assert disputed["ruleId"] == "sdklens/origin/sources-disagree"
    # no result just for listing an SDK in the kids report
    assert not any(r["ruleId"] == "sdklens/kids/third-party-sdk" for r in results)
    prints = [r["partialFingerprints"]["sdklens/v1"] for r in results]
    assert len(prints) == len(set(prints))
    again = _json(capsys, str(app), "--format", "sarif")["runs"][0]["results"]
    assert [r["partialFingerprints"] for r in again] == [r["partialFingerprints"] for r in results]


def test_sarif_artifact_is_relative_inside_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    _demo(tmp_path / "out")
    doc = _json(capsys, "out/demo.apk", "--format", "sarif", "--reports", "origin")
    assert doc["runs"][0]["artifacts"] == [{"location": {"uri": "out/demo.apk"}}]


def test_several_formats_need_output(app: Path, tmp_path: Path) -> None:
    assert main(["scan", str(app), "--format", "json,markdown"]) == 2
    out = tmp_path / "result"
    assert main(["scan", str(app), "--format", "json,markdown,sarif", "-o", str(out)]) == 0
    assert json.loads((tmp_path / "result.json").read_text())["schema_version"] == 5
    assert (tmp_path / "result.md").read_text().startswith("# sdklens scan")
    assert json.loads((tmp_path / "result.sarif").read_text())["version"] == "2.1.0"


@pytest.mark.parametrize(
    "argv",
    [
        ["--reports", "origin,nope"],
        ["--format", "xml"],
        ["--country-lists", "eu"],
    ],
)
def test_bad_flags_exit_2(app: Path, argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(app), *argv]) == 2
    assert "unknown" in capsys.readouterr().err


def test_bad_min_confidence_is_an_argparse_error(app: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["scan", str(app), "--min-confidence", "certain"])
    assert exit_info.value.code == 2


# --- config file --------------------------------------------------------------------------


def test_config_in_cwd(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    Path("sdklens.toml").write_text(
        'reports = ["kids"]\nformats = ["json"]\nmin_confidence = "high"\ncountry_lists = ["doj"]\n'
    )
    doc = _json(capsys, str(app))
    assert list(doc["reports"]) == ["kids"]
    assert doc["display"]["min_confidence"] == "high"


def test_flags_override_config(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    Path("sdklens.toml").write_text('reports = ["kids"]\ncountry_lists = ["doj"]\n')
    doc = _json(capsys, str(app), "--reports", "origin")
    assert list(doc["reports"]) == ["origin"]
    lists = [c["id"] for c in doc["reports"]["origin"]["country_lists"]]
    assert lists == ["doj_28cfr202_601"]  # from the config: no flag given


def test_config_next_to_the_app_is_never_read(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # M1: whoever supplies the input must not control the scan (registry, filters, files read)
    (app.parent / "sdklens.toml").write_text(
        'formats = ["markdown"]\nreports = ["origin"]\nmin_confidence = "high"\n'
        'registry = "../evil"\nsource = "../outside"\n'
    )
    doc = _json(capsys, str(app))  # JSON, both reports, nothing hidden: the defaults
    assert list(doc["reports"]) == ["origin", "kids"]
    assert doc["display"]["min_confidence"] == "low"
    assert doc["source"] is None
    assert doc["run"]["config_path"] is None and doc["run"]["config_sha256"] is None


def test_config_used_is_announced_and_recorded(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Path("sdklens.toml").write_text(f'registry = "{default_root().as_posix()}"\n')
    assert main(["scan", str(app)]) == 0
    captured = capsys.readouterr()
    assert "using config sdklens.toml (found in the current folder)" in captured.err
    assert "config sets registry = " in captured.err
    run = json.loads(captured.out)["run"]
    assert run["config_path"] == "sdklens.toml"
    assert len(run["config_sha256"]) == 64


def test_deeply_nested_config_is_a_clean_error(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Path("sdklens.toml").write_text("formats = " + "[" * 5000 + "]" * 5000 + "\n")
    assert main(["scan", str(app)]) == 2
    assert "nested too deeply" in capsys.readouterr().err


def test_cwd_config_is_used_not_the_one_next_to_the_app(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (app.parent / "sdklens.toml").write_text('reports = ["origin"]\n')
    Path("sdklens.toml").write_text('reports = ["kids"]\n')
    assert list(_json(capsys, str(app))["reports"]) == ["kids"]


def test_explicit_config_and_registry_path(
    app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "conf" / "custom.toml"
    config.parent.mkdir()
    config.write_text(f'registry = "{default_root().as_posix()}"\nreports = ["origin"]\n')
    assert list(_json(capsys, str(app), "--config", str(config))["reports"]) == ["origin"]
    config.write_text('registry = "missing-registry"\n')  # relative to the config's folder
    assert main(["scan", str(app), "--config", str(config)]) == 2


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("colour = 'blue'\n", "unknown key(s) colour"),
        ("reports = 3\n", "must be a list of strings"),
        ("min_confidence = 'maybe'\n", "unknown min_confidence maybe"),
        ("formats = []\n", "at least one format"),
        ("reports = [\n", "not valid TOML"),
        ("country_lists = ['eu']\n", "unknown country list(s) eu"),
    ],
)
def test_bad_config_exits_2(
    app: Path, content: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    Path("sdklens.toml").write_text(content)
    assert main(["scan", str(app)]) == 2
    assert message in capsys.readouterr().err


def test_missing_explicit_config_exits_2(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(app), "--config", "nope.toml"]) == 2
    assert "config file not found" in capsys.readouterr().err
