"""iOS: reads .ipa files and .app folders and extracts SDK signals for the core.

Frameworks and their Info.plists, privacy manifests, Objective-C class names, linked
libraries, entitlements, and the encryption check. readytoship opens the app; macho.py reads the
load commands and sections readytoship does not.
"""

from sdklens.platforms.ios.extract import IosExtractor

__all__ = ["IosExtractor"]
