"""Capacitor and Cordova: web apps in a native shell. Their plugin lists are plain files in
the app, so the npm plugin packages are read exactly. Uses core only."""

from sdklens.frameworks.hybrid.analyze import CapacitorAnalyzer, CordovaAnalyzer

__all__ = ["CapacitorAnalyzer", "CordovaAnalyzer"]
