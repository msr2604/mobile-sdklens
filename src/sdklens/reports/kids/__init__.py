"""The kids report: ad and tracking SDKs, child-safe settings, age-signal APIs. Imports core
only."""

from sdklens.reports.kids.report import KidsReport, build_data, setting_status

__all__ = ["KidsReport", "build_data", "setting_status"]
