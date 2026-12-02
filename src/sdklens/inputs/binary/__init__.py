"""Finished app input (APK, split APKs, AAB; later IPA and .app): detect the kind and run the
extractor registered for it."""

from sdklens.inputs.binary.detect import detect, scan, scan_app

__all__ = ["detect", "scan", "scan_app"]
