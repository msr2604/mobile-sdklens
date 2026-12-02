"""The SDK registry: schema, loader and validator. The data lives in the repo's registry/ folder.

This package imports nothing else from sdklens.
"""

from sdklens.registry.loader import RegistryError, default_root, load
from sdklens.registry.schema import Registry
from sdklens.registry.validator import ValidationResult, validate

__all__ = ["Registry", "RegistryError", "ValidationResult", "default_root", "load", "validate"]
