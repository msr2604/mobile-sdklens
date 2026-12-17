"""`sdklens batch`: many apps, each scanned in its own process, with resumable output."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

from helpers import apk, dex, manifest_tree
from sdklens.cli import main
from sdklens.cli.batch import find_apps
from sdklens.core import InputKind, UnsupportedInputError
from sdklens.inputs.binary.detect import detect


def _apps(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    apk(
        folder / "eu.example.ads_1.apk",
        manifest_tree(package="eu.example.ads"),
        {"classes.dex": dex(["com.google.android.gms.ads.MobileAds", "eu.example.ads.Main"])},
    )
    apk(
        folder / "org.example.clean_2.apk",
        manifest_tree(package="org.example.clean"),
        {"classes.dex": dex(["org.example.clean.Main"])},
    )
    (folder / "broken.apk").write_bytes(b"not a zip")
    (folder / "notes.txt").write_text("ignored")
    return folder


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_folder_batch(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    assert main(["batch", str(_apps(tmp_path / "apps")), "--out", str(out)]) == 3
    assert sorted(p.name for p in (out / "apps").iterdir()) == [
        "eu.example.ads_1.json",
        "org.example.clean_2.json",
    ]
    apps = {r["app"]: r for r in _rows(out / "apps.csv")}
    # A clean app is "complete, 0 findings"; a broken one is an error, never "no SDKs".
    assert (apps["org.example.clean_2"]["status"], apps["org.example.clean_2"]["findings"]) == (
        "complete",
        "0",
    )
    assert apps["eu.example.ads_1"]["findings"] == "1"
    assert (apps["broken"]["status"], apps["broken"]["exit_code"]) == ("error", "3")
    findings = _rows(out / "findings.csv")
    assert [(r["app"], r["sdk_id"], r["confidence"]) for r in findings] == [
        ("eu.example.ads_1", "google_mobile_ads", "medium")
    ]
    assert len(findings[0]["sha256"]) == 64
    jsonl = [json.loads(line) for line in (out / "findings.jsonl").read_text().splitlines()]
    assert [r["sdk_id"] for r in jsonl] == ["google_mobile_ads"]
    (error,) = [json.loads(line) for line in (out / "errors.jsonl").read_text().splitlines()]
    assert error["app"] == "broken" and "not a zip" in error["stderr"]
    summary = json.loads((out / "batch.json").read_text())
    assert (summary["apps"], summary["scanned"], summary["failed"]) == (3, 2, 1)
    assert "2 scanned, 1 failed" in capsys.readouterr().err


def test_resume_skips_finished_apps(tmp_path: Path) -> None:
    apps = _apps(tmp_path / "apps")
    (apps / "broken.apk").unlink()
    out = tmp_path / "out"
    assert main(["batch", str(apps), "--out", str(out)]) == 0
    done = out / "apps" / "eu.example.ads_1.json"
    stamp = json.loads(done.read_text())["run"]["started_at"]
    (out / "apps" / "org.example.clean_2.json").write_text('{"half": ')  # interrupted write
    assert main(["batch", str(apps), "--out", str(out), "--resume"]) == 0
    assert json.loads(done.read_text())["run"]["started_at"] == stamp  # not scanned again
    assert json.loads((out / "apps" / "org.example.clean_2.json").read_text())["run"]
    summary = json.loads((out / "batch.json").read_text())
    assert (summary["skipped_already_done"], summary["scanned"]) == (1, 2)
    assert len(_rows(out / "findings.csv")) == 1  # the table covers every app, not this run


def test_timeout_is_an_error_not_an_empty_result(tmp_path: Path) -> None:
    apps = _apps(tmp_path / "apps")
    out = tmp_path / "out"
    assert main(["batch", str(apps), "--out", str(out), "--timeout", "0.01"]) == 3
    statuses = {r["app"]: r["status"] for r in _rows(out / "apps.csv")}
    assert set(statuses.values()) <= {"timeout", "error"}
    assert statuses["eu.example.ads_1"] == "timeout"
    assert list((out / "apps").iterdir()) == []


def test_list_file_with_split_apks(tmp_path: Path) -> None:
    folder = tmp_path / "a"
    folder.mkdir()
    apk(folder / "base.apk", manifest_tree())
    apk(folder / "split.apk", manifest_tree(split="config.en"))
    listing = tmp_path / "apps.txt"
    listing.write_text("# base and split, tab-separated\na/base.apk\ta/split.apk\n\na/base.apk\n")
    found = find_apps(listing)
    assert [(a.name, len(a.paths)) for a in found] == [("base", 2), ("base-2", 1)]
    out = tmp_path / "out"
    assert main(["batch", str(listing), "--out", str(out), "--jobs", "2"]) == 0
    doc = json.loads((out / "apps" / "base.json").read_text())
    assert doc["app"]["input_kind"] == "apk_set"


def test_batch_usage_errors(tmp_path: Path) -> None:
    assert main(["batch", str(tmp_path / "missing"), "--out", str(tmp_path / "o")]) == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["batch", str(empty), "--out", str(tmp_path / "o")]) == 2
    assert main(["batch", str(empty), "--out", str(tmp_path / "o"), "--jobs", "0"]) == 2


def test_batch_summary_names_the_registry_and_resume_rescans_on_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    apps = _apps(tmp_path / "apps")
    (apps / "broken.apk").unlink()
    out = tmp_path / "out"
    assert main(["batch", str(apps), "--out", str(out)]) == 0
    summary = json.loads((out / "batch.json").read_text())
    assert summary["registry_content_hash"].startswith("sha256:")
    assert summary["registry_sdks"] > 0
    done = out / "apps" / "org.example.clean_2.json"
    doc = json.loads(done.read_text())
    assert doc["run"]["registry_content_hash"] == summary["registry_content_hash"]
    doc["run"]["registry_content_hash"] = "sha256:other"
    done.write_text(json.dumps(doc))
    capsys.readouterr()
    assert main(["batch", str(apps), "--out", str(out), "--resume"]) == 0
    assert "another registry" in capsys.readouterr().err
    summary = json.loads((out / "batch.json").read_text())
    assert (summary["skipped_already_done"], summary["scanned"]) == (1, 2)


def test_csv_cells_that_look_like_formulas_are_made_text(tmp_path: Path) -> None:
    # The app id and other cells come from the scanned app. A spreadsheet runs a cell that starts
    # with = + - or @ as a formula, so the CSV files quote them; the JSON Lines file does not.
    folder = tmp_path / "apps"
    folder.mkdir()
    apk(
        folder / "a.apk",
        manifest_tree(package="=1+1"),
        {"classes.dex": dex(["com.google.android.gms.ads.MobileAds"])},
    )
    out = tmp_path / "out"
    assert main(["batch", str(folder), "--out", str(out)]) == 0
    (app,) = _rows(out / "apps.csv")
    (finding,) = _rows(out / "findings.csv")
    assert app["app_id"] == "'=1+1" and finding["app_id"] == "'=1+1"
    (raw,) = [json.loads(line) for line in (out / "findings.jsonl").read_text().splitlines()]
    assert raw["app_id"] == "=1+1"


def test_apps_with_colliding_names_keep_separate_results(tmp_path: Path) -> None:
    # "a-2.apk" must not share a result file with the second app named "a".
    folder = tmp_path / "apps"
    folder.mkdir()
    for name in ("a-2.apk", "a.apk", "a.aab"):
        (folder / name).write_bytes(b"x")
    names = [app.name for app in find_apps(folder)]
    assert len(set(names)) == 3, names


def test_apps_in_subfolders_are_found(tmp_path: Path) -> None:
    main_code = {"classes.dex": dex(["com.example.app.Main"])}
    (tmp_path / "a" / "deeper").mkdir(parents=True)
    apk(tmp_path / "a" / "deeper" / "one.apk", manifest_tree(), main_code)
    (tmp_path / "com.example.app").mkdir()  # an Android package name, not an iOS app folder
    apk(tmp_path / "com.example.app" / "base.apk", manifest_tree(), main_code)
    (tmp_path / "Real.app").mkdir()
    (tmp_path / "Real.app" / "Info.plist").write_bytes(b"")
    assert sorted(
        p.relative_to(tmp_path).as_posix() for a in find_apps(tmp_path) for p in a.paths
    ) == [
        "Real.app",
        "a/deeper",
        "com.example.app",
    ]
    assert detect([tmp_path / "com.example.app"])[0] is InputKind.APK


def test_android_app_one_folder_deeper_is_not_read_as_ios(tmp_path: Path) -> None:
    """Some download tools write <id>.app/<id>.app/*.apk; that is an Android app, not iOS."""
    main_code = {"classes.dex": dex(["com.example.app.Main"])}
    inner = tmp_path / "com.example.app" / "com.example.app"
    inner.mkdir(parents=True)
    apk(inner / "com.example.app.apk", manifest_tree(), main_code)
    apk(inner / "com.example.app.config.en.apk", manifest_tree(), {})
    found = find_apps(tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for a in found for p in a.paths] == [
        "com.example.app/com.example.app"
    ]
    assert detect([tmp_path / "com.example.app"])[0] is InputKind.APK_SET


def test_folder_of_different_apps_is_not_one_split_set(tmp_path: Path) -> None:
    main_code = {"classes.dex": dex(["com.example.app.Main"])}
    games = tmp_path / "games"
    games.mkdir()
    apk(games / "one.apk", manifest_tree(), main_code)
    apk(games / "two.apk", manifest_tree(), main_code)
    apk(games / "two.config.en.apk", manifest_tree(), {})
    groups = sorted(tuple(p.name for p in a.paths) for a in find_apps(tmp_path))
    assert groups == [("one.apk",), ("two.apk", "two.config.en.apk")]
    with pytest.raises(UnsupportedInputError, match="2 different apps"):
        detect([games])


def test_unreadable_subfolder_is_skipped_not_fatal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    apk(tmp_path / "one.apk", manifest_tree(), {"classes.dex": dex(["com.example.app.Main"])})
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):  # pragma: no cover - running as root
            pytest.skip("folder permissions are not enforced here")
        assert [a.paths[0].name for a in find_apps(tmp_path)] == ["one.apk"]
        assert "skipped" in capsys.readouterr().err
    finally:
        locked.chmod(0o755)
