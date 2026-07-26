"""EC2 instance cost enricher.

Combines two complementary AWS cost data sources, per the chosen cost model:

1. **AWS Cost Explorer** (`ce:GetCostAndUsageWithResources`) - actual billed
   spend for the specific resource ARN over the last `_LOOKBACK_DAYS` days.
   This is the ground truth when available, but only works if the account
   has opted into "resource-level data" (a manual billing console setting)
   and only covers roughly the last 14 days of history.
2. **AWS Price List API** (`pricing:GetProducts`) for on-demand instances,
   or **EC2 spot price history** (`ec2:DescribeSpotPriceHistory`) for spot
   instances - a rate-based estimate used only when Cost Explorer has no
   data for the resource. This is a list/market price, not the actual bill:
   it does not account for Savings Plans, Reserved Instances, or negotiated
   discounts.

Every lookup is isolated per resource: a failure or missing-data response
from any of these APIs leaves `Resource.cost` as `None` for that resource
rather than raising, since cost data being unavailable (e.g. resource-level
data not enabled, spot history empty, unmapped region) is an expected,
normal condition - not a collection failure.

Scope: EC2 instances only. VPC, subnets, and security groups have no direct
AWS charge. S3 buckets are billed by usage (storage/requests), not as a
fixed per-bucket rate, so neither data source here produces a meaningful
per-resource figure for them; see TODO.md.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from crd.core.models.resource import Cost, Resource
from crd.providers.aws.enrichers._regions import REGION_TO_PRICING_LOCATION
from crd.providers.aws.provider import AwsCollectionContext

_PRICING_API_REGION = "us-east-1"
"""The AWS Pricing API is only served from us-east-1 (and ap-south-1)."""

_COST_EXPLORER_REGION = "us-east-1"
"""Cost Explorer is a global service with a single, region-less endpoint."""

_LOOKBACK_DAYS = 1
"""How many days of actual spend to sum from Cost Explorer ("yesterday")."""

_EC2_INSTANCE = ("ec2", "instance")


class CostEnricher:
    """Adds `Resource.cost` to EC2 instances; passes every other resource through."""

    name = "aws.cost"

    def enrich(self, resources: list[Resource], context: AwsCollectionContext) -> list[Resource]:
        return [self._with_cost(resource, context) for resource in resources]

    def _with_cost(self, resource: Resource, context: AwsCollectionContext) -> Resource:
        if (resource.service, resource.resource_type) != _EC2_INSTANCE:
            return resource
        cost = self._ec2_instance_cost(resource, context)
        if cost is None:
            return resource
        return resource.model_copy(update={"cost": cost})

    def _ec2_instance_cost(
        self, resource: Resource, context: AwsCollectionContext
    ) -> Cost | None:
        pricing_model = resource.metadata.get("pricing_model", "on-demand")

        actual = self._actual_cost(resource, context)
        if actual is not None:
            amount, currency = actual
            return Cost(
                amount=amount,
                currency=currency,
                period=f"last_{_LOOKBACK_DAYS}d",
                source="aws-cost-explorer",
                confidence="high",
                metadata={"pricing_model": pricing_model, "lookback_days": _LOOKBACK_DAYS},
            )

        estimate = self._estimated_hourly_rate(resource, context, pricing_model)
        if estimate is None:
            return None
        amount, source = estimate
        return Cost(
            amount=amount,
            currency="USD",
            period="hourly",
            source=source,
            confidence="medium",
            metadata={"pricing_model": pricing_model},
        )

    @staticmethod
    def _actual_cost(
        resource: Resource, context: AwsCollectionContext
    ) -> tuple[float, str] | None:
        """Sum actual `UnblendedCost` for this resource's ARN over the lookback window."""
        try:
            client = context.session.client("ce", region_name=_COST_EXPLORER_REGION)
            end = date.today()
            start = end - timedelta(days=_LOOKBACK_DAYS)
            response = client.get_cost_and_usage_with_resources(
                TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
                Granularity="DAILY",
                Filter={"Dimensions": {"Key": "RESOURCE_ID", "Values": [resource.native_id]}},
                Metrics=["UnblendedCost"],
            )
        except Exception:  # noqa: BLE001 - cost data unavailability is expected
            return None

        total = 0.0
        currency = "USD"
        found = False
        for result in response.get("ResultsByTime", []):
            unblended = result.get("Total", {}).get("UnblendedCost")
            if not unblended:
                continue
            total += float(unblended.get("Amount", 0))
            currency = unblended.get("Unit", currency)
            found = True
        return (total, currency) if found else None

    @classmethod
    def _estimated_hourly_rate(
        cls, resource: Resource, context: AwsCollectionContext, pricing_model: str
    ) -> tuple[float, str] | None:
        if pricing_model == "spot":
            price = cls._spot_price(resource, context)
            return (price, "aws-ec2-spot-price-history") if price is not None else None
        price = cls._on_demand_price(resource, context)
        return (price, "aws-pricing-api") if price is not None else None

    @staticmethod
    def _spot_price(resource: Resource, context: AwsCollectionContext) -> float | None:
        instance_type = resource.metadata.get("instance_type")
        availability_zone = resource.metadata.get("availability_zone")
        if not instance_type or not availability_zone:
            return None
        try:
            client = context.session.client("ec2", region_name=context.region)
            response = client.describe_spot_price_history(
                InstanceTypes=[instance_type],
                AvailabilityZone=availability_zone,
                ProductDescriptions=["Linux/UNIX"],
                MaxResults=1,
            )
        except Exception:  # noqa: BLE001 - cost data unavailability is expected
            return None
        history = response.get("SpotPriceHistory") or []
        if not history:
            return None
        return float(history[0]["SpotPrice"])

    @staticmethod
    def _on_demand_price(resource: Resource, context: AwsCollectionContext) -> float | None:
        instance_type = resource.metadata.get("instance_type")
        location = REGION_TO_PRICING_LOCATION.get(context.region or "")
        if not instance_type or location is None:
            return None
        try:
            client = context.session.client("pricing", region_name=_PRICING_API_REGION)
            response = client.get_products(
                ServiceCode="AmazonEC2",
                Filters=[
                    {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_type},
                    {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                    # Assumes Linux, shared (non-dedicated) tenancy, no bundled
                    # software license - see TODO.md for this known limitation.
                    {"Type": "TERM_MATCH", "Field": "operatingSystem", "Value": "Linux"},
                    {"Type": "TERM_MATCH", "Field": "tenancy", "Value": "Shared"},
                    {"Type": "TERM_MATCH", "Field": "preInstalledSw", "Value": "NA"},
                    {"Type": "TERM_MATCH", "Field": "capacitystatus", "Value": "Used"},
                ],
                MaxResults=1,
            )
        except Exception:  # noqa: BLE001 - cost data unavailability is expected
            return None
        return _extract_on_demand_price(response.get("PriceList") or [])


def _extract_on_demand_price(price_list: list[str]) -> float | None:
    """Parse the first on-demand hourly rate out of a Pricing API `PriceList` entry.

    Each entry is a JSON string (not a dict) with deeply nested, dynamically
    keyed `terms.OnDemand.<offer>.priceDimensions.<dimension>` maps.
    """
    if not price_list:
        return None
    product: dict[str, Any] = json.loads(price_list[0])
    on_demand_terms = product.get("terms", {}).get("OnDemand", {})
    for term in on_demand_terms.values():
        for dimension in term.get("priceDimensions", {}).values():
            price_per_unit = dimension.get("pricePerUnit", {}).get("USD")
            if price_per_unit is not None:
                return float(price_per_unit)
    return None
