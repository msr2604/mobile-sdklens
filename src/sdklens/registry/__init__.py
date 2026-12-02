"""The SDK registry: schema, loader and validator. The data ships in the package, in
sdklens/registry/data (see registry/README.md).

This package imports nothing else from sdklens.
"""

from sdklens.registry.loader import (
    RegistryError,
    RegistryNotFoundError,
    content_hash,
    default_root,
    load,
)
from sdklens.registry.schema import Registry, RegistryInfo
from sdklens.registry.validator import ValidationResult, validate

__all__ = [
    "Registry",
    "RegistryError",
    "RegistryInfo",
    "RegistryNotFoundError",
    "ValidationResult",
    "content_hash",
    "default_root",
    "load",
    "validate",
]
