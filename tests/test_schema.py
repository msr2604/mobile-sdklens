"""The JSON output schema (src/sdklens/reports/scan/data/output.schema.json). tests/conftest.py
checks every JSON document the tests make against it; these tests add documents that cover
every registry SDK, and check the checker itself."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from report_helpers import context, registry, scan_result, tracking_manifest
from schema_check import check, errors, schema
from sdklens.core import Confidence, SettingStatus
from sdklens.registry.schema import FactField
from sdklens.reports.kids import KidsReport
from sdklens.reports.origin import OriginReport
from sdklens.reports.scan import SCHEMA_VERSION, render_json
from test_report_origin import _fact, _with_facts

EXAMPLE = Path(__file__).parent.parent / "docs/examples/example-weather.json"
LEVELS = (Confidence.LOW, Confidence.MEDIUM, Confidence.HIGH)


@pytest.mark.parametrize("platform", ["android", "ios"])
def test_every_registry_sdk_fits_the_schema(platform: str) -> None:
    ids = [s.id for s in registry().sdks]
    review = _with_facts(  # an SDK with status "review"
        _fact(FactField.OWNER, "Example Ltd"),
        _fact(FactField.COUNTRY_INCORPORATION, "US", scope="Example Ltd"),
        _fact(FactField.DATA_CONTROLLER, "Example China Co., Ltd."),
        _fact(FactField.COUNTRY_INCORPORATION, "CN", scope="Example China Co., Ltd."),
    )
    statuses = list(SettingStatus)
    keys = [s.key for sdk in registry().sdks for s in sdk.settings]
    result = scan_result(
        [*ids, review],
        confidence={sdk_id: LEVELS[i % 3] for i, sdk_id in enumerate(ids)},
        settings={key: statuses[i % len(statuses)] for i, key in enumerate(keys)},
        permissions=["android.permission.ACCESS_FINE_LOCATION", "android.permission.CAMERA"],
        manifests=[tracking_manifest(ids[0])],
        queries=["com.vendor.app"],
        platform=platform,
    )
    reports = (OriginReport().build(result, context()), KidsReport().build(result, context()))
    render_json(result, "test", reports)  # checked by tests/conftest.py


def test_example_report_fits_the_schema() -> None:
    check(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def test_schema_states_the_current_version() -> None:
    assert schema()["properties"]["schema_version"]["const"] == SCHEMA_VERSION


def test_checker_refuses_a_renamed_key_and_a_wrong_type() -> None:
    doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    doc["tool"]["versionn"] = doc["tool"].pop("version")
    doc["summary"]["sdks"] = "3"
    found = "\n".join(errors(doc, schema()))
    assert "missing 'version'" in found and "'versionn' is not in the schema" in found
    assert "$.summary.sdks: str is not integer" in found
