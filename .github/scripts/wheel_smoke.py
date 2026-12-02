"""Smoke test for an installed sdklens wheel: build a tiny synthetic APK with the test helpers,
then run the installed `sdklens` console script on it from a folder outside the checkout.

Usage: python wheel_smoke.py <path to tests/> <sdklens executable> <work dir>
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    tests, sdklens, work = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    sys.path.insert(0, str(tests))
    from helpers import apk, dex, manifest_tree  # helpers live in tests/

    work.mkdir(parents=True, exist_ok=True)
    app = apk(
        work / "smoke.apk",
        manifest_tree(),
        {"classes.dex": dex(["io.sentry.Sentry", "io.sentry.android.core.SentryAndroid"])},
    )
    validate = subprocess.run(
        [sdklens, "registry", "validate"], cwd=work, capture_output=True, text=True, check=False
    )
    if validate.returncode != 0:
        print(validate.stdout, validate.stderr, sep="\n", file=sys.stderr)
        print("registry validate failed in the installed wheel", file=sys.stderr)
        return 1
    done = subprocess.run(
        [sdklens, "scan", str(app)], cwd=work, capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        print(done.stdout, done.stderr, sep="\n", file=sys.stderr)
        return 1
    ids = {item["sdk_id"] for item in json.loads(done.stdout)["findings"]}
    if "sentry" not in ids:
        print(f"expected sentry in the scan, got {sorted(ids)}", file=sys.stderr)
        return 1
    print(f"wheel smoke test passed: {sorted(ids)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
