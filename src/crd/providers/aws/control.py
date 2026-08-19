"""Control-plane AWS operations: triggering an on-demand run and managing
the scheduled-discovery rule's cadence, isolated the same way
`providers/aws/secrets.py` isolates Secrets Manager access.

Used only by `runtime_hosts/aws_api/handler.py` - see
docs/ADR-005-control-plane-for-transformiq.md. `update_schedule` is the
project's first AWS write call anywhere; every other provider module only
reads.
"""

from __future__ import annotations

import json
from typing import Any

import boto3
from botocore.exceptions import ClientError
from pydantic import BaseModel, ConfigDict

from crd.core.errors import CrdError


class ScheduleNotFoundError(CrdError):
    """The scheduled-discovery EventBridge rule does not exist."""

    def __init__(self, rule_name: str) -> None:
        self.rule_name = rule_name
        super().__init__(f"EventBridge rule '{rule_name}' was not found")


class InvalidScheduleExpressionError(CrdError):
    """EventBridge rejected the given schedule expression."""

    def __init__(self, expression: str, reason: str) -> None:
        self.expression = expression
        self.reason = reason
        super().__init__(f"invalid schedule expression '{expression}': {reason}")


class ScheduleState(BaseModel):
    """The scheduled-discovery rule's current cadence and on/off state."""

    model_config = ConfigDict(frozen=True)

    enabled: bool
    expression: str


def trigger_discovery_run(
    session: boto3.Session, *, function_name: str, payload: dict[str, Any]
) -> None:
    """Asynchronously invoke the discovery Lambda with an on-demand event payload.

    `InvocationType="Event"` returns as soon as the invoke is accepted - it
    does not wait for (or return) the discovery run's result. `payload` is
    the same on-demand event shape `handler._build_request` already parses
    (`collectors`/`regions`/`account`), passed through unchanged.
    """
    client = session.client("lambda")
    client.invoke(
        FunctionName=function_name,
        InvocationType="Event",
        Payload=json.dumps(payload).encode("utf-8"),
    )


def get_schedule(session: boto3.Session, *, rule_name: str) -> ScheduleState:
    """Return the scheduled-discovery rule's current cadence and on/off state."""
    client = session.client("events")
    try:
        response = client.describe_rule(Name=rule_name)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
            raise ScheduleNotFoundError(rule_name) from exc
        raise
    return ScheduleState(
        enabled=response.get("State") == "ENABLED",
        expression=response.get("ScheduleExpression", ""),
    )


def update_schedule(
    session: boto3.Session,
    *,
    rule_name: str,
    expression: str | None = None,
    enabled: bool | None = None,
) -> ScheduleState:
    """Update the scheduled-discovery rule's cadence and/or on/off state.

    `PutRule` requires the rule's full definition, so any field not
    explicitly overridden here is read back from the current rule first -
    changing only `enabled` must not silently reset `expression`, and
    vice versa.
    """
    client = session.client("events")
    current = get_schedule(session, rule_name=rule_name)
    new_expression = expression if expression is not None else current.expression
    new_enabled = enabled if enabled is not None else current.enabled

    try:
        client.put_rule(
            Name=rule_name,
            ScheduleExpression=new_expression,
            State="ENABLED" if new_enabled else "DISABLED",
        )
    except ClientError as exc:
        error = exc.response.get("Error", {})
        if error.get("Code") in {"ValidationException", "InvalidParameterValueException"}:
            raise InvalidScheduleExpressionError(
                new_expression, error.get("Message", "rejected by EventBridge")
            ) from exc
        raise

    return ScheduleState(enabled=new_enabled, expression=new_expression)
