from __future__ import annotations

import json

import pytest
from pytest_mock import MockerFixture

from crd.providers.aws.control import (
    InvalidScheduleExpressionError,
    ScheduleNotFoundError,
    ScheduleState,
)
from crd.runtime_hosts.aws_api import handler


@pytest.fixture(autouse=True)
def control_plane_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # POWERTOOLS_METRICS_NAMESPACE is deliberately not set here - see
    # conftest.py for why a per-test monkeypatch is too late for it.
    monkeypatch.setenv("CRD_CONTROL_DISCOVERY_FUNCTION_NAME", "crd-dev-discovery")
    monkeypatch.setenv("CRD_CONTROL_SCHEDULE_RULE_NAME", "crd-dev-scheduled-discovery")
    monkeypatch.setenv("CRD_CONTROL_AUTH_SECRET_ID", "crd-dev-control-plane-key")


@pytest.fixture(autouse=True)
def mock_secret(mocker: MockerFixture) -> None:
    mocker.patch("crd.runtime_hosts.aws_api.handler.build_session")
    mocker.patch("crd.runtime_hosts.aws_api.handler.get_secret", return_value="the-shared-secret")


def _event(
    route_key: str, *, body: dict[str, object] | None = None, authorized: bool = True
) -> dict[str, object]:
    headers = {"authorization": "Bearer the-shared-secret"} if authorized else {}
    return {
        "routeKey": route_key,
        "headers": headers,
        "body": json.dumps(body) if body is not None else None,
    }


def test_missing_auth_header_is_rejected_without_reading_the_secret(
    mocker: MockerFixture,
) -> None:
    get_secret = mocker.patch(
        "crd.runtime_hosts.aws_api.handler.get_secret", return_value="the-shared-secret"
    )

    response = handler.lambda_handler(_event("GET /schedule", authorized=False), mocker.Mock())

    assert response["statusCode"] == 401
    get_secret.assert_not_called()


def test_wrong_token_is_rejected(mocker: MockerFixture) -> None:
    event = {"routeKey": "GET /schedule", "headers": {"authorization": "Bearer wrong-token"}}

    response = handler.lambda_handler(event, mocker.Mock())

    assert response["statusCode"] == 401


def test_missing_auth_secret_configuration_denies_everything(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.delenv("CRD_CONTROL_AUTH_SECRET_ID", raising=False)

    response = handler.lambda_handler(_event("GET /schedule"), mocker.Mock())

    assert response["statusCode"] == 401


def test_unknown_route_returns_404(mocker: MockerFixture) -> None:
    response = handler.lambda_handler(_event("DELETE /runs"), mocker.Mock())

    assert response["statusCode"] == 404


def test_post_runs_triggers_the_discovery_lambda_asynchronously(mocker: MockerFixture) -> None:
    trigger = mocker.patch("crd.runtime_hosts.aws_api.handler.trigger_discovery_run")

    response = handler.lambda_handler(
        _event("POST /runs", body={"collectors": ["aws.s3.bucket"]}), mocker.Mock()
    )

    assert response["statusCode"] == 202
    assert json.loads(response["body"]) == {"status": "accepted"}
    trigger.assert_called_once()
    assert trigger.call_args.kwargs["function_name"] == "crd-dev-discovery"
    assert trigger.call_args.kwargs["payload"] == {"collectors": ["aws.s3.bucket"]}


def test_post_runs_accepts_an_empty_body(mocker: MockerFixture) -> None:
    trigger = mocker.patch("crd.runtime_hosts.aws_api.handler.trigger_discovery_run")

    response = handler.lambda_handler(_event("POST /runs"), mocker.Mock())

    assert response["statusCode"] == 202
    assert trigger.call_args.kwargs["payload"] == {}


def test_get_schedule_returns_the_current_state(mocker: MockerFixture) -> None:
    mocker.patch(
        "crd.runtime_hosts.aws_api.handler.get_schedule",
        return_value=ScheduleState(enabled=True, expression="rate(1 day)"),
    )

    response = handler.lambda_handler(_event("GET /schedule"), mocker.Mock())

    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"enabled": True, "expression": "rate(1 day)"}


def test_get_schedule_returns_404_when_rule_missing(mocker: MockerFixture) -> None:
    mocker.patch(
        "crd.runtime_hosts.aws_api.handler.get_schedule",
        side_effect=ScheduleNotFoundError("crd-dev-scheduled-discovery"),
    )

    response = handler.lambda_handler(_event("GET /schedule"), mocker.Mock())

    assert response["statusCode"] == 404


def test_put_schedule_updates_expression_and_enabled(mocker: MockerFixture) -> None:
    update = mocker.patch(
        "crd.runtime_hosts.aws_api.handler.update_schedule",
        return_value=ScheduleState(enabled=False, expression="rate(7 days)"),
    )

    response = handler.lambda_handler(
        _event("PUT /schedule", body={"expression": "rate(7 days)", "enabled": False}),
        mocker.Mock(),
    )

    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"enabled": False, "expression": "rate(7 days)"}
    assert update.call_args.kwargs["expression"] == "rate(7 days)"
    assert update.call_args.kwargs["enabled"] is False


def test_put_schedule_returns_400_on_invalid_expression(mocker: MockerFixture) -> None:
    mocker.patch(
        "crd.runtime_hosts.aws_api.handler.update_schedule",
        side_effect=InvalidScheduleExpressionError("bogus", "rejected"),
    )

    response = handler.lambda_handler(
        _event("PUT /schedule", body={"expression": "bogus"}), mocker.Mock()
    )

    assert response["statusCode"] == 400


def test_malformed_json_body_returns_400(mocker: MockerFixture) -> None:
    event = {
        "routeKey": "POST /runs",
        "headers": {"authorization": "Bearer the-shared-secret"},
        "body": "{not valid json",
    }

    response = handler.lambda_handler(event, mocker.Mock())

    assert response["statusCode"] == 400


def test_unexpected_error_is_isolated_as_500(mocker: MockerFixture) -> None:
    mocker.patch(
        "crd.runtime_hosts.aws_api.handler.trigger_discovery_run",
        side_effect=RuntimeError("boom"),
    )

    response = handler.lambda_handler(_event("POST /runs"), mocker.Mock())

    assert response["statusCode"] == 500


def test_missing_discovery_function_configuration_returns_500(
    monkeypatch: pytest.MonkeyPatch, mocker: MockerFixture
) -> None:
    monkeypatch.delenv("CRD_CONTROL_DISCOVERY_FUNCTION_NAME", raising=False)

    response = handler.lambda_handler(_event("POST /runs"), mocker.Mock())

    assert response["statusCode"] == 500
