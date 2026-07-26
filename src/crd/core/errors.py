"""Domain error hierarchy. Provider adapters should wrap SDK exceptions in
these so the core and runtime hosts never need to catch cloud-SDK-specific
exception types.
"""

from __future__ import annotations


class CrdError(Exception):
    """Base class for all CRD domain errors."""


class CollectorError(CrdError):
    """A collector failed to complete its collection."""

    def __init__(self, collector: str, message: str) -> None:
        self.collector = collector
        super().__init__(f"collector '{collector}' failed: {message}")


class CollectorNotFoundError(CrdError):
    """A requested collector name is not registered."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(f"no collector registered with name '{name}'")


class DuplicateCollectorError(CrdError):
    """A collector name was registered more than once."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(f"a collector named '{name}' is already registered")


class ConfigurationError(CrdError):
    """The application was configured incorrectly."""
