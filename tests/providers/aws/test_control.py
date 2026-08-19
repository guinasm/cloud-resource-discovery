from __future__ import annotations

import json

import boto3
import pytest
from botocore.exceptions import ClientError
from pytest_mock import MockerFixture

from crd.providers.aws.control import (
    InvalidScheduleExpressionError,
    ScheduleNotFoundError,
    get_schedule,
    trigger_discovery_run,
    update_schedule,
)


@pytest.fixture
def session(mocker: MockerFixture) -> boto3.Session:
    s = boto3.Session(region_name="sa-east-1")
    mocker.patch.object(s, "client")
    return s


def test_trigger_discovery_run_invokes_asynchronously(session: boto3.Session) -> None:
    client = session.client.return_value

    trigger_discovery_run(
        session, function_name="crd-dev-discovery", payload={"collectors": ["aws.s3.bucket"]}
    )

    session.client.assert_called_once_with("lambda")
    client.invoke.assert_called_once()
    call = client.invoke.call_args.kwargs
    assert call["FunctionName"] == "crd-dev-discovery"
    assert call["InvocationType"] == "Event"
    assert json.loads(call["Payload"]) == {"collectors": ["aws.s3.bucket"]}


def test_get_schedule_reports_enabled_and_expression(session: boto3.Session) -> None:
    client = session.client.return_value
    client.describe_rule.return_value = {"State": "ENABLED", "ScheduleExpression": "rate(1 day)"}

    state = get_schedule(session, rule_name="crd-dev-scheduled-discovery")

    assert state.enabled is True
    assert state.expression == "rate(1 day)"


def test_get_schedule_reports_disabled(session: boto3.Session) -> None:
    client = session.client.return_value
    client.describe_rule.return_value = {"State": "DISABLED", "ScheduleExpression": "rate(7 days)"}

    state = get_schedule(session, rule_name="crd-dev-scheduled-discovery")

    assert state.enabled is False


def test_get_schedule_raises_domain_error_when_rule_missing(session: boto3.Session) -> None:
    client = session.client.return_value
    client.describe_rule.side_effect = ClientError(
        {"Error": {"Code": "ResourceNotFoundException", "Message": "not found"}}, "DescribeRule"
    )

    with pytest.raises(ScheduleNotFoundError):
        get_schedule(session, rule_name="missing-rule")


def test_update_schedule_changes_only_expression_preserves_enabled(
    session: boto3.Session,
) -> None:
    client = session.client.return_value
    client.describe_rule.return_value = {"State": "ENABLED", "ScheduleExpression": "rate(1 day)"}

    state = update_schedule(session, rule_name="rule", expression="rate(7 days)")

    assert state.expression == "rate(7 days)"
    assert state.enabled is True
    client.put_rule.assert_called_once_with(
        Name="rule", ScheduleExpression="rate(7 days)", State="ENABLED"
    )


def test_update_schedule_changes_only_enabled_preserves_expression(
    session: boto3.Session,
) -> None:
    client = session.client.return_value
    client.describe_rule.return_value = {"State": "ENABLED", "ScheduleExpression": "rate(1 day)"}

    state = update_schedule(session, rule_name="rule", enabled=False)

    assert state.expression == "rate(1 day)"
    assert state.enabled is False
    client.put_rule.assert_called_once_with(
        Name="rule", ScheduleExpression="rate(1 day)", State="DISABLED"
    )


def test_update_schedule_raises_domain_error_on_invalid_expression(
    session: boto3.Session,
) -> None:
    client = session.client.return_value
    client.describe_rule.return_value = {"State": "ENABLED", "ScheduleExpression": "rate(1 day)"}
    client.put_rule.side_effect = ClientError(
        {"Error": {"Code": "ValidationException", "Message": "bad expression"}}, "PutRule"
    )

    with pytest.raises(InvalidScheduleExpressionError):
        update_schedule(session, rule_name="rule", expression="not-a-real-expression")
