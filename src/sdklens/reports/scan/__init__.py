"""The base scan output: every finding with its evidence, as versioned JSON or Markdown.

The `origin` and `kids` reports (phase 3) build on the same ScanResult.
"""

from sdklens.reports.scan.render import SCHEMA_VERSION, render_json, render_markdown, to_dict

__all__ = ["SCHEMA_VERSION", "render_json", "render_markdown", "to_dict"]
