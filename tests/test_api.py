"""The library entry point, used without the command line."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers import apk, dex, manifest_tree
from sdklens.api import OptionError, UnsupportedInputError, scan


def _app(tmp_path: Path) -> Path:
    tree = manifest_tree(components=[("activity", "com.google.android.gms.ads.AdActivity")])
    return apk(
        tmp_path / "app.apk",
        tree,
        {"classes.dex": dex(["com.google.android.gms.ads.MobileAds", "com.example.app.App"])},
    )


def test_scan_returns_the_result_and_every_report(tmp_path: Path) -> None:
    found = scan([_app(tmp_path)])
    assert "google_mobile_ads" in {f.sdk_id for f in found.result.findings}
    assert [r.name for r in found.reports] == ["origin", "kids"]
    doc = json.loads(found.to_json())
    assert doc["run"]["registry_path"] == "(built in)"
    assert found.to_markdown().startswith("# ")
    assert json.loads(found.to_sarif())["version"] == "2.1.0"
    assert found.summary()


def test_scan_takes_report_and_list_aliases(tmp_path: Path) -> None:
    found = scan([str(_app(tmp_path))], reports=["origin"], country_lists=["doj"], us_lists=[])
    assert [r.name for r in found.reports] == ["origin"]


@pytest.mark.parametrize(
    "option", [{"reports": ["nope"]}, {"country_lists": ["nope"]}, {"us_lists": ["nope"]}]
)
def test_scan_refuses_unknown_names_before_reading_the_app(option: dict[str, list[str]]) -> None:
    with pytest.raises(OptionError, match="nope"):
        scan([Path("missing.apk")], **option)  # type: ignore[arg-type]


def test_scan_needs_an_input() -> None:
    with pytest.raises(UnsupportedInputError):
        scan()
