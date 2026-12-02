"""Privacy manifests: who each PrivacyInfo.xcprivacy speaks for."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sdklens.core.app import PrivacyManifest
from sdklens.core.data_reach import APP, BUNDLE_PREFIX
from sdklens.core.ios import bundle_owner

if TYPE_CHECKING:
    from sdklens.core.index import SignalIndex


def attribute(index: SignalIndex, manifest: PrivacyManifest) -> str:
    """APP for the app's own bundles; the SDK id whose bundle holds the manifest; else
    BUNDLE_PREFIX and the bundle path (a third-party bundle the registry does not know)."""
    if manifest.own:
        return APP
    return bundle_owner(index, manifest.bundle_name) or BUNDLE_PREFIX + manifest.bundle
