"""Rebuild the example reports in this folder.

Builds the synthetic 1 KB test app described in README.md (no real app) and scans it.
Run from the repository root:

    python docs/examples/make_examples.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from helpers import apk, dex, manifest_tree  # noqa: E402

OWN = ["com.example.weather.MainActivity", "com.example.weather.App"]
ADMOB = [
    "com.google.android.gms.ads.MobileAds",
    "com.google.android.gms.ads.AdView",
    "com.google.android.gms.ads.AdActivity",
]
SENTRY = [
    "io.sentry.Sentry",
    "io.sentry.android.core.SentryAndroid",
    "io.sentry.android.core.SentryInitProvider",
]
JPUSH = ["cn.jpush.android.api.JPushInterface"]


def main() -> None:
    tree = manifest_tree(
        package="com.example.weather",
        components=[
            ("activity", "com.google.android.gms.ads.AdActivity"),
            ("provider", "io.sentry.android.core.SentryInitProvider"),
        ],
        app_meta={
            "io.sentry.auto-init": False,
            "io.sentry.send-default-pii": True,
            "com.google.android.gms.ads.APPLICATION_ID": "ca-app-pub-0000000000000000~0000000000",
        },
        permissions=[
            "android.permission.INTERNET",
            "android.permission.ACCESS_FINE_LOCATION",
            "com.google.android.gms.permission.AD_ID",
        ],
        app_class="com.example.weather.App",
        launcher="com.example.weather.MainActivity",
    )
    here = Path(__file__).parent
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp) / "example-weather.apk"
        apk(app, tree, {"classes.dex": dex(ADMOB + SENTRY + JPUSH + OWN)})
        scan = [sys.executable, "-m", "sdklens", "scan", str(app), "--quiet"]
        # the short report (the default), JSON, SARIF and a CycloneDX SBOM; then the full report
        out = here / "example-weather.json"
        subprocess.run(
            [*scan, "--format", "markdown,json,sarif,cyclonedx", "-o", str(out)],
            check=True,
            cwd=tmp,
        )
        subprocess.run(
            [*scan, "--format", "markdown", "--full", "-o", str(here / "example-weather-full.md")],
            check=True,
            cwd=tmp,
        )


if __name__ == "__main__":
    main()
