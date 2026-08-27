from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_mock import MockerFixture

from crd.core.models.resource import Resource
from crd.providers.ibm.enrichers.cost import IbmCostEnricher
from crd.providers.ibm.provider import IbmCollectionContext
from tests.conftest import make_resource


def _instance_resource(**overrides: object) -> Resource:
    defaults: dict[str, object] = dict(
        provider="ibm",
        resource_id="0717_1234",
        service="vpc",
        resource_type="instance",
        native_id="crn:v1:bluemix:public:is:us-south:a/account::instance:0717_1234",
        region="us-south",
    )
    defaults.update(overrides)
    return make_resource(**defaults)


def _usage_result(cost_entries: list[dict[str, object]]) -> dict[str, object]:
    if not cost_entries:
        return {"resources": []}
    return {
        "resources": [
            {
                "resource_instance_id": (
                    "crn:v1:bluemix:public:is:us-south:a/account::instance:0717_1234"
                ),
                "plan_id": "plan-standard",
                "currency_code": "USD",
                "usage": cost_entries,
            }
        ]
    }


@pytest.fixture
def usage_reports_client(mocker: MockerFixture) -> SimpleNamespace:
    client_cls = mocker.patch("crd.providers.ibm.enrichers.cost.UsageReportsV4")
    return client_cls.return_value


def test_non_cost_enriched_resources_are_left_untouched(
    ibm_context: IbmCollectionContext, usage_reports_client: SimpleNamespace
) -> None:
    vpc = make_resource(
        provider="ibm",
        resource_id="vpc-1",
        service="vpc",
        resource_type="vpc",
        native_id="crn:v1:bluemix:public:is:us-south:a/account::vpc:vpc-1",
    )

    [result] = IbmCostEnricher().enrich([vpc], ibm_context)

    assert result.cost is None
    usage_reports_client.get_resource_usage_account.assert_not_called()


def test_iam_resources_are_left_untouched(
    ibm_context: IbmCollectionContext, usage_reports_client: SimpleNamespace
) -> None:
    access_group = make_resource(
        provider="ibm",
        resource_id="ag-1",
        service="iam",
        resource_type="access_group",
        native_id="https://iam.cloud.ibm.com/v2/groups/ag-1",
    )

    [result] = IbmCostEnricher().enrich([access_group], ibm_context)

    assert result.cost is None


def test_instance_gets_actual_cost_from_usage_reports(
    ibm_context: IbmCollectionContext, usage_reports_client: SimpleNamespace
) -> None:
    usage_reports_client.get_resource_usage_account.return_value.get_result.return_value = (
        _usage_result(
            [{"metric": "INSTANCE_HOURS", "cost": 1.5}, {"metric": "STORAGE", "cost": 0.25}]
        )
    )

    [result] = IbmCostEnricher().enrich([_instance_resource()], ibm_context)

    assert result.cost is not None
    assert result.cost.amount == pytest.approx(1.75)
    assert result.cost.currency == "USD"
    assert result.cost.source == "ibm-usage-reports"
    assert result.cost.confidence == "high"
    assert result.cost.metadata["plan_id"] == "plan-standard"


def test_instance_stays_uncosted_without_usage_data(
    ibm_context: IbmCollectionContext, usage_reports_client: SimpleNamespace
) -> None:
    usage_reports_client.get_resource_usage_account.return_value.get_result.return_value = (
        _usage_result([])
    )

    [result] = IbmCostEnricher().enrich([_instance_resource()], ibm_context)

    assert result.cost is None


def test_usage_reports_errors_do_not_raise(
    ibm_context: IbmCollectionContext, usage_reports_client: SimpleNamespace
) -> None:
    usage_reports_client.get_resource_usage_account.side_effect = RuntimeError("throttled")

    [result] = IbmCostEnricher().enrich([_instance_resource()], ibm_context)

    assert result.cost is None


@pytest.mark.parametrize(
    ("service", "resource_type"),
    [
        ("cos", "instance"),
        ("databases", "instance"),
        ("cloudant", "instance"),
        ("event_streams", "instance"),
        ("vpc", "load_balancer"),
    ],
)
def test_every_documented_cost_enriched_type_calls_usage_reports(
    ibm_context: IbmCollectionContext,
    usage_reports_client: SimpleNamespace,
    service: str,
    resource_type: str,
) -> None:
    usage_reports_client.get_resource_usage_account.return_value.get_result.return_value = (
        _usage_result([{"metric": "INSTANCE_HOURS", "cost": 2.0}])
    )
    resource = make_resource(
        provider="ibm",
        resource_id="res-1",
        service=service,
        resource_type=resource_type,
        native_id=f"crn:v1:bluemix:public:{service}:us-south:a/account:res-1::",
    )

    [result] = IbmCostEnricher().enrich([resource], ibm_context)

    assert result.cost is not None
    assert result.cost.amount == pytest.approx(2.0)
