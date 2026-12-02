"""Finished app input (APK, split APKs, AAB, IPA, .app): detect the kind and run the extractor
registered for it."""

from sdklens.inputs.binary.detect import detect, scan_app

__all__ = ["detect", "scan_app"]
