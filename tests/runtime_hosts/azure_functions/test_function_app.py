from __future__ import annotations

import json

from pytest_mock import MockerFixture

from crd.runtime_hosts.azure_functions import function_app


def test_on_demand_discovery_returns_the_run_result(mocker: MockerFixture) -> None:
    fake_result = mocker.Mock()
    fake_result.model_dump_json.return_value = '{"run_id": "abc"}'
    run_discovery = mocker.patch(
        "crd.runtime_hosts.azure_functions.function_app._run_discovery",
        return_value=fake_result,
    )
    request = mocker.Mock()
    request.get_body.return_value = json.dumps(
        {"collectors": ["azure.compute.virtual_machine"]}
    ).encode()

    response = function_app.on_demand_discovery(request)

    assert response.status_code == 200
    run_discovery.assert_called_once_with({"collectors": ["azure.compute.virtual_machine"]})


def test_on_demand_discovery_accepts_an_empty_body(mocker: MockerFixture) -> None:
    fake_result = mocker.Mock()
    fake_result.model_dump_json.return_value = "{}"
    run_discovery = mocker.patch(
        "crd.runtime_hosts.azure_functions.function_app._run_discovery",
        return_value=fake_result,
    )
    request = mocker.Mock()
    request.get_body.return_value = b""

    response = function_app.on_demand_discovery(request)

    assert response.status_code == 200
    run_discovery.assert_called_once_with({})


def test_on_demand_discovery_returns_400_on_malformed_json(mocker: MockerFixture) -> None:
    request = mocker.Mock()
    request.get_body.return_value = b"{not valid json"

    response = function_app.on_demand_discovery(request)

    assert response.status_code == 400


def test_scheduled_discovery_runs_with_an_empty_unscoped_payload(mocker: MockerFixture) -> None:
    run_discovery = mocker.patch("crd.runtime_hosts.azure_functions.function_app._run_discovery")

    function_app.scheduled_discovery(mocker.Mock())

    run_discovery.assert_called_once_with({})


def test_build_service_wires_the_azure_provider_and_cost_enricher() -> None:
    settings = function_app.Settings()

    service = function_app._build_service(settings)

    assert service is not None
