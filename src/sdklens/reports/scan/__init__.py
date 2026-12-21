"""The base scan output: every finding with its evidence, as versioned JSON, Markdown, SARIF
or a CycloneDX SBOM.

The `origin` and `kids` reports build on the same ScanResult; their outputs are added here as
sections (Markdown), `reports.<name>` objects (JSON) or results (SARIF).
"""

from sdklens.reports.scan.cyclonedx import render_cyclonedx
from sdklens.reports.scan.render import (
    SCHEMA_VERSION,
    render_json,
    render_markdown,
    summary_lines,
    to_dict,
)
from sdklens.reports.scan.sarif import SARIF_VERSION, render_sarif, to_sarif

__all__ = [
    "SARIF_VERSION",
    "SCHEMA_VERSION",
    "summary_lines",
    "render_cyclonedx",
    "render_json",
    "render_markdown",
    "render_sarif",
    "to_dict",
    "to_sarif",
]
