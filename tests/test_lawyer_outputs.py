"""Outputs for reviewers: the CycloneDX SBOM, the input hash in the Markdown footer,
`sdklens diff`, `sdklens registry show/list`, and the batch summary page and CSV columns."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from helpers import apk, dex, manifest_tree
from sdklens.cli import main


def _app(folder: Path, name: str = "demo.apk", jpush: bool = True) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    classes = ["com.google.android.gms.ads.MobileAds", "com.example.app.App"]
    if jpush:
        classes.append("cn.jpush.android.api.JPushInterface")
    tree = manifest_tree(package="com.example.app", app_class="com.example.app.App")
    return apk(folder / name, tree, {"classes.dex": dex(classes)})


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "work"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return folder


def _scan(capsys: pytest.CaptureFixture[str], app: Path, fmt: str) -> str:
    assert main(["scan", str(app), "--format", fmt, "--quiet"]) == 0
    return capsys.readouterr().out


def test_cyclonedx_has_the_app_hash_and_each_sdk_owner(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = _app(work / "build")
    bom: dict[str, Any] = json.loads(_scan(capsys, app, "cyclonedx"))
    assert (bom["bomFormat"], bom["specVersion"]) == ("CycloneDX", "1.6")
    component = bom["metadata"]["component"]
    assert component["name"] == "com.example.app"
    assert len(component["hashes"][0]["content"]) == 64
    by_name = {c["name"]: c for c in bom["components"]}
    admob = next(c for n, c in by_name.items() if "AdMob" in n)
    assert admob["manufacturer"] == {"name": "Google LLC", "address": {"country": "US"}}
    props = {p["name"]: p["value"] for p in admob["properties"]}
    assert props["sdklens:origin_status"] == "not_listed"
    assert props["sdklens:ultimate_parents"] == "Alphabet Inc."
    jpush = next(c for n, c in by_name.items() if "JPush" in n)
    assert {p["name"]: p["value"] for p in jpush["properties"]}["sdklens:origin_status"] == "listed"
    assert bom["dependencies"][0]["dependsOn"] == [c["bom-ref"] for c in bom["components"]]


def test_markdown_footer_names_the_file_and_its_hash(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = _scan(capsys, _app(work / "build"), "markdown")
    assert "Checked: demo.apk (sha256 " in text


def test_diff_shows_added_removed_and_exit_code(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = work / "old.json"
    new = work / "new.json"
    old.write_text(_scan(capsys, _app(work / "a", jpush=False), "json"))
    new.write_text(_scan(capsys, _app(work / "b"), "json"))
    assert main(["diff", str(old), str(new)]) == 1
    text = capsys.readouterr().out
    assert "## Added (1)" in text and "JPush" in text and "Removed" not in text
    assert main(["diff", str(new), str(new), "--format", "json"]) == 0
    same = json.loads(capsys.readouterr().out)
    assert (same["added"], same["removed"], same["changed"]) == ([], [], [])


def test_diff_refuses_a_file_that_is_not_a_scan(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = work / "bad.json"
    bad.write_text("{}")
    assert main(["diff", str(bad), str(bad)]) == 2
    assert "not an sdklens scan" in capsys.readouterr().err


def test_registry_show_and_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["registry", "show", "jpush"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("JPush") and "source: https://" in out
    assert main(["registry", "show", "zz-no-such-sdk"]) == 1
    assert "0 SDKs match" in capsys.readouterr().err
    assert main(["registry", "list"]) == 0
    assert "jpush\tpush\t" in capsys.readouterr().out


def test_batch_writes_a_summary_and_owner_columns(tmp_path: Path) -> None:
    apps = tmp_path / "apps"
    _app(apps, "com.example.one_1.apk")
    _app(apps, "com.example.two_2.apk", jpush=False)
    out = tmp_path / "out"
    assert main(["batch", str(apps), "--out", str(out)]) == 0
    with (out / "findings.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    jpush = next(r for r in rows if r["sdk_id"] == "jpush")
    assert jpush["origin_status"] == "listed" and jpush["owners"]
    admob = next(r for r in rows if r["sdk_id"] == "google_mobile_ads")
    assert "setAgeRestrictedTreatment=" in admob["kids_settings"]
    summary = (out / "summary.md").read_text()
    assert "- Apps: 2; scanned 2, failed 0" in summary
    assert "Apps with an SDK whose owner chain has a country on a chosen list: 1" in summary
    assert "| Google Mobile Ads SDK (AdMob) | 2 |" in summary
