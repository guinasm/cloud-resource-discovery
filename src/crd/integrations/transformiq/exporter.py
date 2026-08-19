"""`TransformIQHttpExporter`: publishes a completed `RunResult` to
TransformIQ's Cloud Collector API as a new evidence channel, converging on
the same canonical resource identity TransformIQ's existing cost-report
channel already uses.

Isolated like every other pipeline stage (docs/ARCHITECTURE.md): a network
or TransformIQ-side failure is logged and metered, never allowed to fail the
discovery run. `DiscoveryEngine.run` (core/pipeline.py) does not wrap
exporter calls in a try/except - that isolation is this exporter's own
responsibility, per docs/ADR-004-transformiq-http-exporter.md.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools.metrics import MetricUnit

from crd.core.models.run import RunResult
from crd.integrations.transformiq.client import TransformIQClient

logger = Logger()
metrics = Metrics()

_DEFAULT_BATCH_SIZE = 250


class TransformIQHttpExporter:
    """Drives begin -> append x N -> finalize against a `TransformIQClient`."""

    name = "transformiq.http"

    def __init__(self, client: TransformIQClient, *, batch_size: int = _DEFAULT_BATCH_SIZE) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be at least 1")
        self._client = client
        self._batch_size = batch_size

    def export(self, result: RunResult) -> None:
        try:
            self._export(result)
        except Exception as exc:  # noqa: BLE001 - isolate: never fail the discovery run
            logger.warning("transformiq export failed", run_id=result.run_id, error=str(exc))
            metrics.add_metric(name="TransformIQExportErrors", unit=MetricUnit.Count, value=1)

    def _export(self, result: RunResult) -> None:
        # A single dump, sliced into the three payloads below - no separate
        # translation layer, per docs/ADR-004-transformiq-http-exporter.md.
        dumped = result.model_dump(mode="json")

        self._client.begin_run(self._begin_payload(dumped))

        exported = 0
        for batch in _batched(dumped["resources"], self._batch_size):
            self._client.append_resources(result.run_id, batch)
            exported += len(batch)

        self._client.finalize_run(result.run_id, self._finalize_payload(dumped))

        metrics.add_metric(
            name="TransformIQResourcesExported", unit=MetricUnit.Count, value=exported
        )
        logger.info("transformiq export completed", run_id=result.run_id, resource_count=exported)

    @staticmethod
    def _begin_payload(dumped: dict[str, Any]) -> dict[str, Any]:
        resources: list[dict[str, Any]] = dumped["resources"]
        return {
            "run_id": dumped["run_id"],
            "provider": dumped["provider"],
            "account": _infer_account(resources),
            "regions": _infer_regions(resources),
            "collectors": [outcome["collector"] for outcome in dumped["outcomes"]],
            "started_at": dumped["started_at"],
        }

    @staticmethod
    def _finalize_payload(dumped: dict[str, Any]) -> dict[str, Any]:
        return {"completed_at": dumped["completed_at"], "outcomes": dumped["outcomes"]}


def _infer_account(resources: list[dict[str, Any]]) -> str | None:
    """`RunResult` carries no top-level account/region scope (it's the
    outcome of a run, not the `DiscoveryRequest` that started it) - read the
    account back off the collected evidence instead of widening the
    `Exporter` contract for one caller."""
    for resource in resources:
        account = resource.get("account")
        if account:
            return str(account)
    return None


def _infer_regions(resources: list[dict[str, Any]]) -> list[str]:
    return sorted({resource["region"] for resource in resources if resource.get("region")})


def _batched(resources: list[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
    for start in range(0, len(resources), size):
        yield resources[start : start + size]
