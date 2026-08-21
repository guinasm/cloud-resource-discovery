"""Thin Azure Functions adapter, mirroring `runtime_hosts/aws_lambda/handler.py`.

Two execution modes, matching the AWS host's original (pre-control-plane)
shape - this delivery mirrors AWS's Phase 1 discovery + cost model, not the
TransformIQ-specific control plane (ADR-005), which was never asked for on
the Azure side:

- scheduled: a Timer Trigger runs the full, unscoped discovery on the
  cadence set by the `CRD_SCHEDULE_CRON` app setting (NCRONTAB syntax).
- on-demand: an HTTP Trigger (`POST /api/runs`) accepts an optional JSON
  body to scope the run (`collectors`/`account`) and returns the completed
  `RunResult` synchronously - unlike AWS's later control-plane addition,
  there is no async dispatch here, since none was requested for Azure.

Logging uses the standard library `logging` module rather than a
Powertools-equivalent: the Azure Functions Python runtime forwards
`logging` calls to Application Insights automatically once
`APPLICATIONINSIGHTS_CONNECTION_STRING` is configured, with no wrapper
needed the way AWS Lambda Powertools' decorators are.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import azure.functions as func

from crd.core.config import Settings
from crd.core.contracts.exporter import Exporter
from crd.core.exporters import InMemoryExporter
from crd.core.models.run import DiscoveryRequest, RunResult
from crd.core.pipeline import DiscoveryEngine
from crd.core.registry import CollectorRegistry
from crd.core.services.discovery_service import DiscoveryApplicationService
from crd.providers.azure.bootstrap import build_azure_collectors, register_azure_collectors
from crd.providers.azure.enrichers.cost import AzureCostEnricher
from crd.providers.azure.provider import AzureDiscoveryProvider

logger = logging.getLogger("crd.azure_functions")

app = func.FunctionApp()


def _build_exporters() -> list[Exporter]:
    return [InMemoryExporter()]


def _build_service(settings: Settings) -> DiscoveryApplicationService:
    collectors = build_azure_collectors()
    registry = register_azure_collectors(CollectorRegistry(), collectors)
    provider = AzureDiscoveryProvider(collectors)
    engine = DiscoveryEngine(
        registry, enrichers=[AzureCostEnricher()], exporters=_build_exporters()
    )
    return DiscoveryApplicationService(provider, engine)


def _build_request(payload: dict[str, Any], settings: Settings) -> DiscoveryRequest:
    return DiscoveryRequest(
        provider=settings.provider,
        collectors=payload.get("collectors", settings.collectors),
        # `regions` has no effect on Azure collectors (see
        # providers/azure/provider.py) - accepted here only so the request
        # shape matches AWS's, not because Azure honors it.
        regions=payload.get("regions"),
        account=payload.get("account", settings.account),
    )


def _run_discovery(payload: dict[str, Any]) -> RunResult:
    settings = Settings()
    service = _build_service(settings)
    request = _build_request(payload, settings)

    result = service.run(request)

    error_count = sum(1 for outcome in result.outcomes if outcome.status == "error")
    logger.info(
        "discovery run completed",
        extra={
            "run_id": result.run_id,
            "resource_count": len(result.resources),
            "collector_count": len(result.outcomes),
            "error_count": error_count,
        },
    )
    return result


@app.timer_trigger(
    schedule="%CRD_SCHEDULE_CRON%", arg_name="timer", run_on_startup=False, use_monitor=True
)
def scheduled_discovery(timer: func.TimerRequest) -> None:
    """Runs on the cadence set by the `CRD_SCHEDULE_CRON` app setting."""
    _run_discovery({})


@app.route(route="runs", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def on_demand_discovery(req: func.HttpRequest) -> func.HttpResponse:
    """`POST /api/runs` - on-demand, optionally scoped discovery run.

    Runs synchronously and returns the completed `RunResult`. A large
    subscription with cost enrichment enabled can run well past what feels
    comfortable for a synchronous HTTP call; if that becomes a problem,
    revisit with the same async-trigger pattern ADR-005 used for AWS.
    """
    body = req.get_body()
    try:
        payload = json.loads(body) if body else {}
    except ValueError:
        return func.HttpResponse(
            json.dumps({"error": "request body must be valid JSON"}),
            status_code=400,
            mimetype="application/json",
        )

    result = _run_discovery(payload)
    return func.HttpResponse(
        result.model_dump_json(),
        status_code=200,
        mimetype="application/json",
    )
