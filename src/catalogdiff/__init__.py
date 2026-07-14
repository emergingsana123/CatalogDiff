"""CatalogDiff: compares two model-catalog profiles and reports whether
they would make the same model behave differently in production."""

__version__ = "0.1.0"

from catalogdiff.api import run  # noqa: E402

__all__ = ["run", "__version__"]
