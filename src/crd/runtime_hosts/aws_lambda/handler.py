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
from crd.core.contracts.exporter import Exporter
from crd.core.exporters import InMemoryExporter
from crd.core.models.run import DiscoveryRequest, RunResult
from crd.core.pipeline import DiscoveryEngine
from crd.core.registry import CollectorRegistry
from crd.core.services.discovery_service import DiscoveryApplicationService
from crd.integrations.transformiq.client import TransformIQClient
from crd.integrations.transformiq.config import TransformIQSettings
from crd.integrations.transformiq.exporter import TransformIQHttpExporter
from crd.providers.aws.bootstrap import build_aws_collectors, register_aws_collectors
from crd.providers.aws.enrichers.cost import CostEnricher
from crd.providers.aws.provider import AwsDiscoveryProvider
from crd.providers.aws.secrets import get_secret
from crd.providers.aws.session import build_session
from crd.providers.aws.spreadsheet_exporter import S3SpreadsheetExporter, S3SpreadsheetSettings

logger = Logger()
tracer = Tracer()
metrics = Metrics()

_SCHEDULED_EVENT_SOURCE = "aws.events"


def _build_exporters() -> list[Exporter]:
    """`InMemoryExporter` always runs. `S3SpreadsheetExporter` and
    `TransformIQHttpExporter` are each independently deploy-time opt-in/out,
    giving three possible durable-output shapes: spreadsheet only, API only,
    or both - see docs/ADR-007-spreadsheet-export-default.md's Consequences
    addendum and docs/ADR-004-transformiq-http-exporter.md. A fourth shape
    is also possible and valid, not an oversight: both disabled, leaving
    `InMemoryExporter` as the only exporter and no durable output at all -
    a deliberate deploy-time choice (`spreadsheet_export_enabled = false`
    and `transformiq_enabled` left unset), not a state this function
    guards against.

    `TransformIQHttpExporter` is added only when
    `CRD_TRANSFORMIQ_API_URL`/`CRD_TRANSFORMIQ_API_KEY_SECRET_ID` are
    configured. A missing or unreadable secret disables the TransformIQ
    export for this invocation rather than failing discovery - see
    docs/ADR-004-transformiq-http-exporter.md.

    `S3SpreadsheetSettings()` is constructed unconditionally, not wrapped in
    a try/except: when `enabled` is true (the default), `CRD_SPREADSHEET_BUCKET`
    is required, and letting a missing value fail loud here (Lambda cold
    start) is deliberate - silently producing nothing durable at a
    passively-deployed client site that still expects the spreadsheet
    export could go unnoticed for weeks. When `enabled` is false (an
    explicit per-client opt-out, `var.spreadsheet_export_enabled = false`),
    the bucket requirement is skipped and no `S3SpreadsheetExporter` is
    appended. See docs/ADR-007-spreadsheet-export-default.md.
    """
    exporters: list[Exporter] = [InMemoryExporter()]

    # `bucket` defaults to `None` (mypy sees this as a fully optional
    # construction); the fail-loud check when `enabled=True` and `bucket`
    # is unset happens inside `S3SpreadsheetSettings`'s `model_validator`,
    # not at this call site - see this function's docstring above.
    spreadsheet_settings = S3SpreadsheetSettings()
    if spreadsheet_settings.enabled:
        exporters.append(S3SpreadsheetExporter(spreadsheet_settings, session=build_session()))
    else:
        logger.info("spreadsheet export disabled: CRD_SPREADSHEET_ENABLED is false")

    transformiq_settings = TransformIQSettings()
    api_url, api_key_secret_id = (
        transformiq_settings.api_url,
        transformiq_settings.api_key_secret_id,
    )
    if not transformiq_settings.enabled or api_url is None or api_key_secret_id is None:
        logger.info(
            "transformiq export disabled: "
            "CRD_TRANSFORMIQ_API_URL or CRD_TRANSFORMIQ_API_KEY_SECRET_ID not set"
        )
        return exporters

    try:
        api_key = get_secret(api_key_secret_id, session=build_session())
    except Exception as exc:  # noqa: BLE001 - isolate: a secret-read failure must not crash discovery
        logger.warning("transformiq export disabled: failed to read API key secret", error=str(exc))
        return exporters

    client = TransformIQClient(
        base_url=api_url,
        api_key=api_key,
        timeout_seconds=transformiq_settings.timeout_seconds,
        max_retries=transformiq_settings.max_retries,
    )
    exporters.append(TransformIQHttpExporter(client, batch_size=transformiq_settings.batch_size))
    return exporters


def _build_service(settings: Settings) -> DiscoveryApplicationService:
    collectors = build_aws_collectors()
    registry = register_aws_collectors(CollectorRegistry(), collectors)
    provider = AwsDiscoveryProvider(collectors)
    engine = DiscoveryEngine(registry, enrichers=[CostEnricher()], exporters=_build_exporters())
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
