from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import apk, dex, manifest_tree
from sdklens import __version__
from sdklens.cli import main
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
    assert doc["schema_version"] == SCHEMA_VERSION == 1
    assert set(doc) == {
        "schema_version",
        "tool",
        "app",
        "findings",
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
    }
    assert doc["frameworks"] == []  # a native app
    assert set(doc["reports"]) == {"origin", "kids"}  # both reports by default
    assert doc["display"] == {"min_confidence": "low", "hidden_findings": 0, "hidden_sdk_ids": []}
    assert doc["app"]["id"] == "com.example.app" and doc["app"]["files"] == ["app.apk"]
    found = {f["sdk_id"]: f for f in doc["findings"]}
    assert set(found) == {"google_mobile_ads", "firebase_analytics"}
    assert found["google_mobile_ads"]["confidence"] == "high"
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
    assert settings["firebase_analytics_collection_enabled"] == "safe"
    assert settings["google_analytics_adid_collection_enabled"] == "not_set"
    assert settings["setAgeRestrictedTreatment"] == "not_visible"
    assert [r["root"] for r in doc["unmatched"]["package_roots"]] == ["io.exampletrack"]
    assert [c["category"] for c in doc["data_reach"]["categories"]] == ["location_precise"]
    assert doc["age_signals"] == [
        {
            "sdk_id": "google_play_age_signals",
            "name": "Google Play Age Signals API",
            "found": False,
            "kind": "sdk",
            "evidence": [],
        }
    ]
    assert "not legal advice" in doc["limits"]


def test_scan_markdown_to_file(tmp_path: Path) -> None:
    out = tmp_path / "report.md"
    assert main(["scan", str(_app(tmp_path)), "--format", "markdown", "-o", str(out)]) == 0
    text = out.read_text()
    assert text.startswith("# sdklens scan: com.example.app")
    assert "| Google Mobile Ads SDK (AdMob) (`google_mobile_ads`) | ads | unknown | high |" in text
    assert "- Ultimate parent: Alphabet Inc." in text
    assert "- Countries named: US" in text
    assert "Source: https://api.gleif.org/api/v1/lei-records/7ZW8QJWVPR4P1J1KQY45" in text
    assert "not visible in the manifest; set in code" in text
    assert "`io.exampletrack`" in text


def test_scan_unreadable_input_exits_3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.apk"
    bad.write_bytes(b"nope")
    assert main(["scan", str(bad)]) == 3
    assert "not a zip" in capsys.readouterr().err


def test_scan_usage_errors_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["scan", str(tmp_path / "missing.apk")]) == 2
    assert main(["scan", str(_app(tmp_path)), "--registry", str(tmp_path / "none")]) == 2
    assert "registry has" in capsys.readouterr().err
    assert main(["scan"]) == 2  # neither an app nor --source
    assert "--source" in capsys.readouterr().err
