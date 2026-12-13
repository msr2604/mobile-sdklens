"""The one place sdklens imports readytoship, the library that opens APKs, App Bundles and
.ipa files. Every readytoship name sdklens uses is listed here, so a readytoship change shows
up in one file (tests/test_architecture.py refuses readytoship imports anywhere else).

Used from readytoship: `core` (LoadError, freeze, is_array), `android.load`, `android.model`,
`android.formats` (axml, bundle), `ios.load`, `ios.model`. One use is not a public readytoship
API: `load_ipa_without` below.
"""

from __future__ import annotations

import importlib
import zipfile
from collections.abc import Collection
from pathlib import Path

from readytoship.android.formats import axml, bundle
from readytoship.android.load import load as load_android
from readytoship.android.model import Manifest
from readytoship.core import LoadError, freeze, is_array
from readytoship.ios.load import load as load_ios
from readytoship.ios.model import CodeBundle, IosApp, PrivacyManifest

from sdklens.core import FILE_ERRORS

__all__ = [
    "CodeBundle",
    "IosApp",
    "LoadError",
    "Manifest",
    "PrivacyManifest",
    "axml",
    "bundle",
    "freeze",
    "is_array",
    "load_android",
    "load_ios",
    "load_ipa_without",
]


def load_ipa_without(path: Path, skipped: Collection[str]) -> IosApp | None:
    """readytoship's reading of the .ipa at `path`, as if the `skipped` entries were not in it.
    None when readytoship's internals are not as expected (the caller then refuses the app).

    readytoship has no public option to leave files out, so this uses its zip reader with a
    filtered listing (private names `_build`, `_Zip`, `_app_root` in `readytoship.ios.load`)."""
    rts_load = importlib.import_module("readytoship.ios.load")  # the module, not load()
    build, zip_source, app_root = (
        getattr(rts_load, "_build", None),
        getattr(rts_load, "_Zip", None),
        getattr(rts_load, "_app_root", None),
    )
    if build is None or zip_source is None or app_root is None:
        return None
    try:
        with zipfile.ZipFile(path) as zf:
            root: str = app_root(path, [n for n in zf.namelist() if n not in skipped])
            source = zip_source(zf, root)
            names = [n for n in source.names() if root + n not in skipped]
            source.names = lambda: names
            app: IosApp = build(path, source)
            return app
    except LoadError:
        raise
    except FILE_ERRORS as e:
        raise LoadError(f"unreadable archive: {e}") from e
