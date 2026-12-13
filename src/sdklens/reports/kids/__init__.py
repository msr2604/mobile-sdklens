"""The kids report: ad, analytics, attribution and tracking SDKs and their settings for
child-directed treatment. Imports core only."""

from sdklens.reports.kids.report import KidsReport, build_data
from sdklens.reports.kids.result import KidsResult, KidsSummary

__all__ = ["KidsReport", "KidsResult", "KidsSummary", "build_data"]
