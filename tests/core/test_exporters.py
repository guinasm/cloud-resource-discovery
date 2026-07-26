from __future__ import annotations

from datetime import UTC, datetime

from crd.core.exporters import InMemoryExporter
from crd.core.models.run import RunResult


def _result(run_id: str) -> RunResult:
    now = datetime.now(UTC)
    return RunResult(run_id=run_id, provider="aws", started_at=now, completed_at=now)


def test_in_memory_exporter_collects_every_exported_result() -> None:
    exporter = InMemoryExporter()

    exporter.export(_result("run-1"))
    exporter.export(_result("run-2"))

    assert [r.run_id for r in exporter.results] == ["run-1", "run-2"]
