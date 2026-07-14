"""Structured, typed errors for the schema layer.

Per the project's error-handling philosophy: fail loud and structured,
never silent. A profile that won't load is a distinct, typed error,
not a swallowed exception or a half-built object.
"""

from __future__ import annotations


class CatalogDiffError(Exception):
    """Base class for all CatalogDiff-raised errors."""


class ProfileLoadError(CatalogDiffError):
    """Raised when a raw profile cannot be parsed or mapped to canonical form."""

    def __init__(self, message: str, *, source: str | None = None, field: str | None = None):
        self.source = source
        self.field = field
        parts = [message]
        if field:
            parts.append(f"field={field}")
        if source:
            parts.append(f"source={source}")
        super().__init__(" | ".join(parts))


class SchemaVersionError(CatalogDiffError):
    """Raised when a profile declares a schema version this build cannot read.

    This must fail loudly rather than silently coercing an old/new profile
    into the current schema, which could hide real semantic differences.
    """

    def __init__(self, found_version: str, supported_version: str, *, source: str | None = None):
        self.found_version = found_version
        self.supported_version = supported_version
        self.source = source
        msg = (
            f"profile declares schema_version={found_version!r} but this build "
            f"only supports schema_version={supported_version!r}"
        )
        if source:
            msg += f" (source={source})"
        super().__init__(msg)
