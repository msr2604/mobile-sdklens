"""Every JSON document the tests produce is checked against the output schema
(src/sdklens/reports/scan/data/output.schema.json), so the schema file and the output cannot
drift apart. With SDKLENS_SCHEMA_SAMPLES=<file>, the documents are also written to that file,
one per line (for tests/infer_schema.py)."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from typing import Any

import pytest

from schema_check import check
from sdklens.reports.scan import render

_SAMPLES = os.environ.get("SDKLENS_SCHEMA_SAMPLES")


@pytest.fixture(autouse=True)
def _check_json_output(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    original = render.to_dict

    def checked(*args: Any, **kwargs: Any) -> dict[str, Any]:
        doc = original(*args, **kwargs)
        if _SAMPLES:
            with open(_SAMPLES, "a", encoding="utf-8") as f:
                f.write(json.dumps(doc, ensure_ascii=False) + "\n")
        else:
            check(doc)
        return doc

    monkeypatch.setattr(render, "to_dict", checked)
    yield
