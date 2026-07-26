"""Thin AWS Lambda adapter. Builds the composition root, translates the
platform event into a `DiscoveryRequest`, and serializes the `RunResult`.

Two execution modes, per docs/ARCHITECTURE.md:
- scheduled: EventBridge invokes with `source == "aws.events"`, no scope
  restriction; discovers everything configured.
- on-demand: a direct invocation payload may scope the run to specific
  collectors/regions/account. This is the same adapter boundary a future
  API Gateway integration will call into; no HTTP endpoint exists yet.
"""

from __future__ import annotations

from typing import Any

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from crd.core.config import Settings
from crd.core.exporters import InMemoryExporter
from crd.core.models.run import DiscoveryRequest, RunResult
from crd.core.pipeline import DiscoveryEngine
from crd.core.registry import CollectorRegistry
from crd.core.services.discovery_service import DiscoveryApplicationService
from crd.providers.aws.bootstrap import build_aws_collectors, register_aws_collectors
from crd.providers.aws.enrichers.cost import CostEnricher
from crd.providers.aws.provider import AwsDiscoveryProvider

logger = Logger()
tracer = Tracer()
metrics = Metrics()

_SCHEDULED_EVENT_SOURCE = "aws.events"


def _build_service(settings: Settings) -> DiscoveryApplicationService:
    collectors = build_aws_collectors()
    registry = register_aws_collectors(CollectorRegistry(), collectors)
    provider = AwsDiscoveryProvider(collectors)
    engine = DiscoveryEngine(
        registry, enrichers=[CostEnricher()], exporters=[InMemoryExporter()]
    )
    return DiscoveryApplicationService(provider, engine)


def _build_request(event: dict[str, Any], settings: Settings) -> DiscoveryRequest:
    is_scheduled = event.get("source") == _SCHEDULED_EVENT_SOURCE
    payload = {} if is_scheduled else event
    return DiscoveryRequest(
        provider=settings.provider,
        collectors=payload.get("collectors", settings.collectors),
        regions=payload.get("regions", [settings.region] if settings.region else None),
        account=payload.get("account", settings.account),
    )


@logger.inject_lambda_context(log_event=True)
@tracer.capture_lambda_handler
@metrics.log_metrics
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    settings = Settings()
    service = _build_service(settings)
    request = _build_request(event, settings)

    result = service.run(request)

    metrics.add_metric(
        name="ResourcesDiscovered", unit=MetricUnit.Count, value=len(result.resources)
    )
    error_count = sum(1 for outcome in result.outcomes if outcome.status == "error")
    metrics.add_metric(name="CollectorErrors", unit=MetricUnit.Count, value=error_count)
    logger.info(
        "discovery run completed",
        run_id=result.run_id,
        resource_count=len(result.resources),
        collector_count=len(result.outcomes),
        error_count=error_count,
    )

    return _serialize(result)


def _serialize(result: RunResult) -> dict[str, Any]:
    return result.model_dump(mode="json")
