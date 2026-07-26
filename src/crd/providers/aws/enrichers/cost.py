"""Resource cost enricher.

Combines two complementary AWS cost data sources, per the chosen cost model:

1. **AWS Cost Explorer** (`ce:GetCostAndUsageWithResources`) - actual billed
   spend for the specific resource ARN over the last `_LOOKBACK_DAYS` days.
   This is the ground truth when available, for any resource type, but only
   works if the account has opted into "resource-level data" (a manual
   billing console setting) and only covers roughly the last 14 days of
   history. Tried first for every resource type this enricher handles.
2. A rate-based **estimate**, used only when Cost Explorer has no data for
   the resource, and only implemented for resource types billed at a fixed
   hourly rate:
   - EC2 instances: AWS Price List API (on-demand) or EC2 spot price
     history (spot).
   - RDS instances: AWS Price List API (on-demand only; Reserved Instance
     pricing is not matched - see TODO.md).
   These are list/market prices, not the actual bill: they do not account
   for Savings Plans, Reserved Instances, or negotiated discounts.

Lambda, DynamoDB, SQS, SNS, and ELB are billed by usage (requests,
GB-seconds, capacity units, RCU/WCU-hours) rather than a fixed per-resource
rate, so no rate estimate is implemented for them - only actual Cost
Explorer spend is attempted.

Every lookup is isolated per resource: a failure or missing-data response
from any of these APIs leaves `Resource.cost` as `None` for that resource
rather than raising, since cost data being unavailable (e.g. resource-level
data not enabled, spot history empty, unmapped region/engine) is an
expected, normal condition - not a collection failure.

Out of scope entirely (no API calls made): IAM roles/users/policies, VPCs,
subnets, and security groups have no direct AWS charge. S3 buckets are
billed by usage and don't resolve to a Cost Explorer resource ARN the way
EC2/RDS do; see TODO.md.
"""

from __future__ import annotations

import json
from collections.abc import Callable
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
_RDS_INSTANCE = ("rds", "instance")
_USAGE_BASED_ONLY = {
    ("lambda", "function"),
    ("dynamodb", "table"),
    ("sqs", "queue"),
    ("sns", "topic"),
    ("elb", "load_balancer"),
}

_RDS_ENGINE_TO_PRICING_ENGINE = {
    "mysql": "MySQL",
    "postgres": "PostgreSQL",
    "mariadb": "MariaDB",
    "aurora-mysql": "Aurora MySQL",
    "aurora-postgresql": "Aurora PostgreSQL",
}
"""Oracle and SQL Server engines are deliberately excluded: their Pricing API
licenseModel filter (License Included vs. Bring Your Own License) depends on
the specific edition, which `describe_db_instances` doesn't expose
unambiguously - an incorrect guess would silently misstate the estimate.
"""


class CostEnricher:
    """Adds `Resource.cost` where a cost model is implemented; passes the rest through."""

    name = "aws.cost"

    def enrich(self, resources: list[Resource], context: AwsCollectionContext) -> list[Resource]:
        return [self._with_cost(resource, context) for resource in resources]

    def _with_cost(self, resource: Resource, context: AwsCollectionContext) -> Resource:
        key = (resource.service, resource.resource_type)
        if key == _EC2_INSTANCE:
            pricing_model = resource.metadata.get("pricing_model", "on-demand")
            cost = self._cost_with_estimate_fallback(
                resource, context, pricing_model, self._estimated_ec2_rate
            )
        elif key == _RDS_INSTANCE:
            cost = self._cost_with_estimate_fallback(
                resource, context, "on-demand", self._estimated_rds_rate
            )
        elif key in _USAGE_BASED_ONLY:
            cost = self._actual_cost_only(resource, context)
        else:
            return resource

        if cost is None:
            return resource
        return resource.model_copy(update={"cost": cost})

    def _cost_with_estimate_fallback(
        self,
        resource: Resource,
        context: AwsCollectionContext,
        pricing_model: str,
        estimate_fn: Callable[[Resource, AwsCollectionContext], tuple[float, str] | None],
    ) -> Cost | None:
        """Try actual Cost Explorer spend first, then a rate-based estimate."""
        actual = self._actual_cost(resource, context)
        if actual is not None:
            return self._actual_cost_result(actual, pricing_model)

        estimate = estimate_fn(resource, context)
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

    def _actual_cost_only(self, resource: Resource, context: AwsCollectionContext) -> Cost | None:
        """Usage-based services: only actual Cost Explorer spend, no rate estimate."""
        actual = self._actual_cost(resource, context)
        if actual is None:
            return None
        return self._actual_cost_result(actual, "usage-based")

    @staticmethod
    def _actual_cost_result(actual: tuple[float, str], pricing_model: str) -> Cost:
        amount, currency = actual
        return Cost(
            amount=amount,
            currency=currency,
            period=f"last_{_LOOKBACK_DAYS}d",
            source="aws-cost-explorer",
            confidence="high",
            metadata={"pricing_model": pricing_model, "lookback_days": _LOOKBACK_DAYS},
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
    def _estimated_ec2_rate(
        cls, resource: Resource, context: AwsCollectionContext
    ) -> tuple[float, str] | None:
        pricing_model = resource.metadata.get("pricing_model", "on-demand")
        if pricing_model == "spot":
            price = cls._spot_price(resource, context)
            return (price, "aws-ec2-spot-price-history") if price is not None else None
        price = cls._ec2_on_demand_price(resource, context)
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
    def _ec2_on_demand_price(resource: Resource, context: AwsCollectionContext) -> float | None:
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

    @classmethod
    def _estimated_rds_rate(
        cls, resource: Resource, context: AwsCollectionContext
    ) -> tuple[float, str] | None:
        price = cls._rds_on_demand_price(resource, context)
        return (price, "aws-pricing-api") if price is not None else None

    @staticmethod
    def _rds_on_demand_price(resource: Resource, context: AwsCollectionContext) -> float | None:
        instance_class = resource.metadata.get("instance_class")
        pricing_engine = _RDS_ENGINE_TO_PRICING_ENGINE.get(resource.metadata.get("engine") or "")
        location = REGION_TO_PRICING_LOCATION.get(context.region or "")
        if not instance_class or pricing_engine is None or location is None:
            return None
        deployment_option = "Multi-AZ" if resource.metadata.get("multi_az") else "Single-AZ"
        try:
            client = context.session.client("pricing", region_name=_PRICING_API_REGION)
            response = client.get_products(
                ServiceCode="AmazonRDS",
                Filters=[
                    {"Type": "TERM_MATCH", "Field": "instanceType", "Value": instance_class},
                    {"Type": "TERM_MATCH", "Field": "location", "Value": location},
                    {"Type": "TERM_MATCH", "Field": "databaseEngine", "Value": pricing_engine},
                    {
                        "Type": "TERM_MATCH",
                        "Field": "deploymentOption",
                        "Value": deployment_option,
                    },
                    {
                        "Type": "TERM_MATCH",
                        "Field": "licenseModel",
                        "Value": "No license required",
                    },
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
