"""The `Exporter` contract.

An exporter delivers a completed `RunResult` somewhere: an in-memory list for
tests, a snapshot in cloud storage, or (in a later phase) an HTTP response.
The pipeline may invoke more than one exporter per run.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from crd.core.models.run import RunResult


@runtime_checkable
class Exporter(Protocol):
    name: str

    def export(self, result: RunResult) -> None: ...
