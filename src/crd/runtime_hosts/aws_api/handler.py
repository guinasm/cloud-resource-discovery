"""API Gateway HTTP API adapter for the control plane: triggering an
on-demand discovery run and reading/updating the scheduled-discovery
cadence. See docs/ADR-005-control-plane-for-transformiq.md.

A thin adapter, like `runtime_hosts/aws_lambda/handler.py`: it validates the
inbound shared-secret header, parses the API Gateway v2 (HTTP API) proxy
event, and calls straight into `providers/aws/control.py` - no discovery or
scheduling logic of its own. This function's IAM role is deliberately
narrow (invoke the discovery Lambda, read/write one EventBridge rule, read
its own auth secret) - it never gets the discovery Lambda's broad
read-only AWS permissions, since it is the one function in this project
reachable from the public internet.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import Callable
from typing import Any

from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext
from pydantic_settings import BaseSettings, SettingsConfigDict

from crd.providers.aws.control import (
    InvalidScheduleExpressionError,
    ScheduleNotFoundError,
    get_schedule,
    trigger_discovery_run,
    update_schedule,
)
from crd.providers.aws.secrets import get_secret
from crd.providers.aws.session import build_session

logger = Logger()
tracer = Tracer()
metrics = Metrics()


class ControlPlaneSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRD_CONTROL_")

    discovery_function_name: str | None = None
    """Name of the discovery Lambda `POST /runs` invokes asynchronously."""

    schedule_rule_name: str | None = None
    """Name of the EventBridge rule `GET`/`PUT /schedule` reads and writes."""

    auth_secret_id: str | None = None
    """Secrets Manager secret holding the shared bearer token callers must present."""


def _response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _is_authorized(event: dict[str, Any], settings: ControlPlaneSettings) -> bool:
    """Check the `Authorization: Bearer <token>` header against the configured secret.

    Bails out before touching Secrets Manager when no bearer header is even
    present, so unauthenticated noise (bots, health checks) costs nothing.
    """
    if not settings.auth_secret_id:
        logger.warning("control plane auth secret not configured; rejecting all requests")
        return False
    headers = event.get("headers") or {}
    presented = headers.get("authorization", "")  # API Gateway v2 lower-cases header names.
    if not presented.startswith("Bearer "):
        return False
    expected = f"Bearer {get_secret(settings.auth_secret_id, session=build_session())}"
    return hmac.compare_digest(presented, expected)


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body")
    if not raw:
        return {}
    return json.loads(raw)  # type: ignore[no-any-return]


def _handle_trigger_run(event: dict[str, Any], settings: ControlPlaneSettings) -> dict[str, Any]:
    """`POST /runs` - fire-and-forget an on-demand discovery run.

    Returns as soon as the async invoke is accepted; the run's own
    `TransformIQHttpExporter` (if configured) reports completion separately
    via `begin_run`/`finalize_run` - see ADR-005's "Consequences".
    """
    if not settings.discovery_function_name:
        return _response(500, {"error": "discovery function is not configured"})
    payload = _parse_body(event)
    trigger_discovery_run(
        build_session(), function_name=settings.discovery_function_name, payload=payload
    )
    metrics.add_metric(name="ControlPlaneRunsTriggered", unit=MetricUnit.Count, value=1)
    logger.info("discovery run triggered", payload=payload)
    return _response(202, {"status": "accepted"})


def _handle_get_schedule(event: dict[str, Any], settings: ControlPlaneSettings) -> dict[str, Any]:
    """`GET /schedule` - report the scheduled-discovery rule's current cadence."""
    if not settings.schedule_rule_name:
        return _response(500, {"error": "schedule rule is not configured"})
    state = get_schedule(build_session(), rule_name=settings.schedule_rule_name)
    return _response(200, state.model_dump())


def _handle_update_schedule(
    event: dict[str, Any], settings: ControlPlaneSettings
) -> dict[str, Any]:
    """`PUT /schedule` - change the cadence and/or on/off state, effective immediately."""
    if not settings.schedule_rule_name:
        return _response(500, {"error": "schedule rule is not configured"})
    body = _parse_body(event)
    state = update_schedule(
        build_session(),
        rule_name=settings.schedule_rule_name,
        expression=body.get("expression"),
        enabled=body.get("enabled"),
    )
    logger.info("schedule updated", expression=state.expression, enabled=state.enabled)
    return _response(200, state.model_dump())


_ROUTES: dict[str, Callable[[dict[str, Any], ControlPlaneSettings], dict[str, Any]]] = {
    "POST /runs": _handle_trigger_run,
    "GET /schedule": _handle_get_schedule,
    "PUT /schedule": _handle_update_schedule,
}


@logger.inject_lambda_context(log_event=True)
@tracer.capture_lambda_handler
@metrics.log_metrics
def lambda_handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    settings = ControlPlaneSettings()

    if not _is_authorized(event, settings):
        return _response(401, {"error": "unauthorized"})

    route_key = event.get("routeKey", "")
    route = _ROUTES.get(route_key)
    if route is None:
        return _response(404, {"error": f"no such route: {route_key}"})

    try:
        return route(event, settings)
    except ScheduleNotFoundError as exc:
        return _response(404, {"error": str(exc)})
    except InvalidScheduleExpressionError as exc:
        return _response(400, {"error": str(exc)})
    except json.JSONDecodeError:
        return _response(400, {"error": "request body must be valid JSON"})
    except Exception:  # noqa: BLE001 - never leak an unhandled error past this boundary
        logger.exception("control plane request failed")
        metrics.add_metric(name="ControlPlaneErrors", unit=MetricUnit.Count, value=1)
        return _response(500, {"error": "internal error"})
