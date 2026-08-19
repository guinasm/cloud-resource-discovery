from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from crd.core.models.resource import Resource
from crd.core.models.run import CollectorOutcome, RunResult
from crd.integrations.transformiq.exporter import TransformIQHttpExporter
from tests.conftest import make_resource


class FakeClient:
    """Records every call; can be told to raise at a given stage."""

    def __init__(self, *, fail_at: str | None = None) -> None:
        self.calls: list[tuple[str, Any]] = []
        self._fail_at = fail_at

    def begin_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("begin", payload))
        if self._fail_at == "begin":
            raise RuntimeError("begin failed")
        return {}

    def append_resources(self, run_id: str, resources: list[dict[str, Any]]) -> dict[str, Any]:
        self.calls.append(("append", resources))
        if self._fail_at == "append":
            raise RuntimeError("append failed")
        return {"accepted": len(resources)}

    def finalize_run(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("finalize", payload))
        if self._fail_at == "finalize":
            raise RuntimeError("finalize failed")
        return {}


def _result(
    resources: list[Resource] | None = None, outcomes: list[CollectorOutcome] | None = None
) -> RunResult:
    now = datetime(2026, 8, 12, 21, 0, 0, tzinfo=UTC)
    return RunResult(
        run_id="run-1",
        provider="aws",
        started_at=now,
        completed_at=now,
        resources=resources or [],
        outcomes=outcomes or [],
    )


def test_export_calls_begin_append_finalize_in_order() -> None:
    client = FakeClient()
    exporter = TransformIQHttpExporter(client, batch_size=1)  # type: ignore[arg-type]
    resources = [make_resource("r-1"), make_resource("r-2")]
    outcomes = [CollectorOutcome(collector="aws.ec2.instance", status="success", resource_count=2)]

    exporter.export(_result(resources, outcomes))

    assert [call[0] for call in client.calls] == ["begin", "append", "append", "finalize"]


def test_export_batches_resources_by_batch_size() -> None:
    client = FakeClient()
    exporter = TransformIQHttpExporter(client, batch_size=2)  # type: ignore[arg-type]
    resources = [make_resource(f"r-{i}") for i in range(5)]

    exporter.export(_result(resources))

    append_batches = [call[1] for call in client.calls if call[0] == "append"]
    assert [len(batch) for batch in append_batches] == [2, 2, 1]


def test_export_infers_account_and_sorted_regions_from_resources() -> None:
    client = FakeClient()
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]
    resources = [
        make_resource("r-1", region="us-east-1", account="123456789012"),
        make_resource("r-2", region="sa-east-1", account="123456789012"),
    ]

    exporter.export(_result(resources))

    begin_payload = client.calls[0][1]
    assert begin_payload["account"] == "123456789012"
    assert begin_payload["regions"] == ["sa-east-1", "us-east-1"]
    assert begin_payload["run_id"] == "run-1"
    assert begin_payload["provider"] == "aws"


def test_export_collects_collector_names_from_outcomes_for_begin_payload() -> None:
    client = FakeClient()
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]
    outcomes = [
        CollectorOutcome(collector="aws.ec2.instance", status="success", resource_count=1),
        CollectorOutcome(collector="aws.s3.bucket", status="error", resource_count=0, error="boom"),
    ]

    exporter.export(_result(outcomes=outcomes))

    begin_payload = client.calls[0][1]
    assert begin_payload["collectors"] == ["aws.ec2.instance", "aws.s3.bucket"]


def test_export_still_begins_and_finalizes_when_there_are_no_resources() -> None:
    client = FakeClient()
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]

    exporter.export(_result([]))

    assert [call[0] for call in client.calls] == ["begin", "finalize"]


def test_export_never_raises_when_begin_fails() -> None:
    client = FakeClient(fail_at="begin")
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]

    exporter.export(_result([make_resource("r-1")]))  # must not raise

    assert [call[0] for call in client.calls] == ["begin"]


def test_export_never_raises_when_append_fails() -> None:
    client = FakeClient(fail_at="append")
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]

    exporter.export(_result([make_resource("r-1")]))  # must not raise

    assert [call[0] for call in client.calls] == ["begin", "append"]


def test_export_never_raises_when_finalize_fails() -> None:
    client = FakeClient(fail_at="finalize")
    exporter = TransformIQHttpExporter(client)  # type: ignore[arg-type]

    exporter.export(_result([make_resource("r-1")]))  # must not raise

    assert [call[0] for call in client.calls] == ["begin", "append", "finalize"]


def test_batch_size_must_be_at_least_one() -> None:
    with pytest.raises(ValueError):
        TransformIQHttpExporter(FakeClient(), batch_size=0)  # type: ignore[arg-type]
