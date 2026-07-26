"""Reference `Exporter` implementation for the core pipeline.

`InMemoryExporter` makes the pipeline testable end-to-end without a cloud
account. Provider-specific exporters (e.g. an AWS S3 snapshot exporter) live
in the provider package and are a Phase 1 item - see TODO.md.
"""

from __future__ import annotations

from crd.core.models.run import RunResult


class InMemoryExporter:
    """Collects `RunResult`s in memory. Useful for tests and local runs."""

    name = "in_memory"

    def __init__(self) -> None:
        self.results: list[RunResult] = []

    def export(self, result: RunResult) -> None:
        self.results.append(result)
