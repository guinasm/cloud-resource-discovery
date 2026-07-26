from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from crd.core.models.resource import Resource
from crd.providers.aws.enrichers.cost import CostEnricher
from crd.providers.aws.provider import AwsCollectionContext
from tests.conftest import make_resource


def _ec2_instance(**metadata_overrides: object) -> Resource:
    metadata: dict[str, object] = {
        "instance_type": "t3.micro",
        "availability_zone": "sa-east-1a",
        "pricing_model": "on-demand",
    }
    metadata.update(metadata_overrides)
    return make_resource(
        resource_id="i-1",
        service="ec2",
        resource_type="instance",
        native_id="arn:aws:ec2:sa-east-1:123456789012:instance/i-1",
        metadata=metadata,
    )


def _cost_explorer_response(amount: str, unit: str = "USD") -> dict[str, object]:
    return {"ResultsByTime": [{"Total": {"UnblendedCost": {"Amount": amount, "Unit": unit}}}]}


def _empty_cost_explorer_response() -> dict[str, object]:
    return {"ResultsByTime": []}


def _on_demand_price_list_response(price_per_hour: str) -> dict[str, object]:
    product = {
        "terms": {
            "OnDemand": {
                "OFFER1": {
                    "priceDimensions": {
                        "DIM1": {"pricePerUnit": {"USD": price_per_hour}},
                    }
                }
            }
        }
    }
    return {"PriceList": [json.dumps(product)]}


def _rds_instance(**metadata_overrides: object) -> Resource:
    metadata: dict[str, object] = {
        "instance_class": "db.t3.micro",
        "engine": "postgres",
        "multi_az": False,
    }
    metadata.update(metadata_overrides)
    return make_resource(
        resource_id="db-1",
        service="rds",
        resource_type="instance",
        native_id="arn:aws:rds:sa-east-1:123456789012:db:db-1",
        metadata=metadata,
    )


def _usage_based_resource(service: str, resource_type: str, resource_id: str) -> Resource:
    return make_resource(
        resource_id=resource_id,
        service=service,
        resource_type=resource_type,
        native_id=f"arn:aws:{service}:sa-east-1:123456789012:{resource_id}",
    )


def test_non_ec2_instance_resources_are_left_untouched(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    vpc = make_resource(resource_id="vpc-1", service="ec2", resource_type="vpc", native_id="vpc-1")

    [result] = CostEnricher().enrich([vpc], aws_context)

    assert result.cost is None
    assert clients == {}


def test_uses_cost_explorer_when_it_has_data(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance()
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _cost_explorer_response("1.234")

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is not None
    assert result.cost.amount == 1.234
    assert result.cost.currency == "USD"
    assert result.cost.source == "aws-cost-explorer"
    assert result.cost.confidence == "high"
    assert result.cost.metadata["pricing_model"] == "on-demand"
    assert "pricing" not in clients, "Price List should not be queried once Cost Explorer succeeds"


def test_falls_back_to_on_demand_price_when_cost_explorer_has_no_data(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance(pricing_model="on-demand")
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()
    clients["pricing"] = MagicMock()
    clients["pricing"].get_products.return_value = _on_demand_price_list_response("0.0104")

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is not None
    assert result.cost.amount == 0.0104
    assert result.cost.currency == "USD"
    assert result.cost.period == "hourly"
    assert result.cost.source == "aws-pricing-api"
    assert result.cost.confidence == "medium"


def test_falls_back_to_spot_price_history_when_pricing_model_is_spot(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance(pricing_model="spot")
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()
    clients["ec2"] = MagicMock()
    clients["ec2"].describe_spot_price_history.return_value = {
        "SpotPriceHistory": [{"SpotPrice": "0.0035"}]
    }

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is not None
    assert result.cost.amount == 0.0035
    assert result.cost.source == "aws-ec2-spot-price-history"
    assert result.cost.confidence == "medium"
    assert result.cost.metadata["pricing_model"] == "spot"
    assert "pricing" not in clients, "Price List is only used for on-demand instances"


def test_returns_none_when_no_cost_data_is_available_anywhere(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance()
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()
    clients["pricing"] = MagicMock()
    clients["pricing"].get_products.return_value = {"PriceList": []}

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is None


def test_unmapped_region_skips_the_pricing_api_call_entirely(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance()
    aws_context = aws_context.model_copy(update={"region": "unmapped-region-9"})
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is None
    assert "pricing" not in clients


def test_cost_explorer_errors_fall_back_instead_of_raising(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance()
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.side_effect = RuntimeError("throttled")
    clients["pricing"] = MagicMock()
    clients["pricing"].get_products.return_value = _on_demand_price_list_response("0.0104")

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is not None
    assert result.cost.source == "aws-pricing-api"


def test_all_lookups_failing_does_not_raise(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _ec2_instance()
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.side_effect = RuntimeError("throttled")
    clients["pricing"] = MagicMock()
    clients["pricing"].get_products.side_effect = RuntimeError("throttled")

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is None


def test_rds_uses_cost_explorer_when_it_has_data(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _rds_instance()
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _cost_explorer_response("2.5")

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is not None
    assert result.cost.amount == 2.5
    assert result.cost.source == "aws-cost-explorer"
    assert result.cost.metadata["pricing_model"] == "on-demand"
    assert "pricing" not in clients


def test_rds_falls_back_to_on_demand_price_when_cost_explorer_has_no_data(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _rds_instance(engine="postgres", multi_az=True)
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()
    clients["pricing"] = MagicMock()
    clients["pricing"].get_products.return_value = _on_demand_price_list_response("0.034")

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is not None
    assert result.cost.amount == 0.034
    assert result.cost.source == "aws-pricing-api"
    assert result.cost.confidence == "medium"

    filters = clients["pricing"].get_products.call_args.kwargs["Filters"]
    filter_values = {f["Field"]: f["Value"] for f in filters}
    assert filter_values["databaseEngine"] == "PostgreSQL"
    assert filter_values["deploymentOption"] == "Multi-AZ"
    assert filter_values["licenseModel"] == "No license required"


def test_rds_skips_pricing_lookup_for_unmapped_engine(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    instance = _rds_instance(engine="oracle-se2")
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()

    [result] = CostEnricher().enrich([instance], aws_context)

    assert result.cost is None
    assert "pricing" not in clients


@pytest.mark.parametrize(
    ("service", "resource_type"),
    [
        ("lambda", "function"),
        ("dynamodb", "table"),
        ("sqs", "queue"),
        ("sns", "topic"),
        ("elb", "load_balancer"),
    ],
)
def test_usage_based_resources_use_cost_explorer_only(
    aws_context: AwsCollectionContext,
    clients: dict[str, object],
    service: str,
    resource_type: str,
) -> None:
    resource = _usage_based_resource(service, resource_type, "res-1")
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _cost_explorer_response("0.42")

    [result] = CostEnricher().enrich([resource], aws_context)

    assert result.cost is not None
    assert result.cost.amount == 0.42
    assert result.cost.source == "aws-cost-explorer"
    assert result.cost.metadata["pricing_model"] == "usage-based"
    assert "pricing" not in clients


@pytest.mark.parametrize(
    ("service", "resource_type"),
    [
        ("lambda", "function"),
        ("dynamodb", "table"),
        ("sqs", "queue"),
        ("sns", "topic"),
        ("elb", "load_balancer"),
    ],
)
def test_usage_based_resources_stay_uncosted_without_cost_explorer_data(
    aws_context: AwsCollectionContext,
    clients: dict[str, object],
    service: str,
    resource_type: str,
) -> None:
    resource = _usage_based_resource(service, resource_type, "res-1")
    clients["ce"] = MagicMock()
    clients["ce"].get_cost_and_usage_with_resources.return_value = _empty_cost_explorer_response()

    [result] = CostEnricher().enrich([resource], aws_context)

    assert result.cost is None
    assert "pricing" not in clients, "usage-based resources never fall back to Price List"


def test_iam_role_is_left_untouched(
    aws_context: AwsCollectionContext, clients: dict[str, object]
) -> None:
    role = make_resource(
        resource_id="role-1",
        service="iam",
        resource_type="role",
        native_id="arn:aws:iam::123456789012:role/role-1",
    )

    [result] = CostEnricher().enrich([role], aws_context)

    assert result.cost is None
    assert clients == {}
