"""Resource cost enricher for Azure - mirrors `providers/aws/enrichers/cost.py`.

Combines two complementary Azure cost data sources, per the chosen cost model:

1. **Azure Cost Management** (`CostManagementClient.query.usage`, filtered
   to the resource's own ARM id) - actual billed spend over the last
   `_LOOKBACK_DAYS` days. Tried first for every cost-enriched resource
   type, for any resource type, the same as AWS's Cost Explorer step.
2. A rate-based **estimate** from the public **Azure Retail Prices API**
   (`https://prices.azure.com/api/retail/prices` - a plain REST endpoint,
   no auth and no SDK client, called with stdlib `urllib.request` the same
   way `TransformIQClient` avoids adding an HTTP dependency), used only
   when Cost Management has no data, and only implemented where a fixed
   hourly rate genuinely exists: Virtual Machines (pay-as-you-go or spot)
   and Azure SQL databases (pay-as-you-go only).

Function Apps (Consumption plan), Cosmos DB, Service Bus queues/topics,
Load Balancers, and Storage Accounts are billed by usage (executions,
RU/s, messages, data processed, GB stored) rather than a fixed
per-resource rate, so no rate estimate is implemented for them - only
actual Cost Management spend is attempted, mirroring AWS's
Lambda/DynamoDB/SQS/SNS/ELB treatment.

Every lookup is isolated per resource: a failure or missing-data response
leaves `Resource.cost` as `None` for that resource rather than raising.

Out of scope entirely (no API calls made): RBAC role definitions/
assignments, VNets, subnets, and NSGs have no direct Azure charge.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import date, timedelta
from typing import Any

from azure.mgmt.costmanagement import CostManagementClient

from crd.core.models.resource import Cost, Resource
from crd.providers.azure.collectors._util import require_subscription_id
from crd.providers.azure.provider import AzureCollectionContext

_LOOKBACK_DAYS = 1
"""How many days of actual spend to sum from Cost Management ("yesterday")."""

_RETAIL_PRICES_URL = "https://prices.azure.com/api/retail/prices"
_RETAIL_PRICES_TIMEOUT_SECONDS = 10

_VM = ("compute", "virtual_machine")
_SQL_DATABASE = ("sql", "database")
_USAGE_BASED_ONLY = {
    ("web", "function_app"),
    ("cosmosdb", "database_account"),
    ("servicebus", "queue"),
    ("servicebus", "topic"),
    ("network", "load_balancer"),
    ("storage", "storage_account"),
}


class AzureCostEnricher:
    """Adds `Resource.cost` where a cost model is implemented; passes the rest through."""

    name = "azure.cost"

    def enrich(self, resources: list[Resource], context: AzureCollectionContext) -> list[Resource]:
        return [self._with_cost(resource, context) for resource in resources]

    def _with_cost(self, resource: Resource, context: AzureCollectionContext) -> Resource:
        key = (resource.service, resource.resource_type)
        if key == _VM:
            pricing_model = resource.metadata.get("pricing_model", "pay-as-you-go")
            cost = self._cost_with_estimate_fallback(
                resource, context, pricing_model, self._estimated_vm_rate
            )
        elif key == _SQL_DATABASE:
            cost = self._cost_with_estimate_fallback(
                resource, context, "pay-as-you-go", self._estimated_sql_rate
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
        context: AzureCollectionContext,
        pricing_model: str,
        estimate_fn: Any,
    ) -> Cost | None:
        """Try actual Cost Management spend first, then a rate-based estimate."""
        actual = self._actual_cost(resource, context)
        if actual is not None:
            return self._actual_cost_result(actual, pricing_model)

        estimate = estimate_fn(resource)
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

    def _actual_cost_only(self, resource: Resource, context: AzureCollectionContext) -> Cost | None:
        """Usage-based resources: only actual Cost Management spend, no rate estimate."""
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
            source="azure-cost-management",
            confidence="high",
            metadata={"pricing_model": pricing_model, "lookback_days": _LOOKBACK_DAYS},
        )

    @staticmethod
    def _actual_cost(
        resource: Resource, context: AzureCollectionContext
    ) -> tuple[float, str] | None:
        """Sum actual cost for this resource's ARM id over the lookback window."""
        try:
            subscription_id = require_subscription_id(context)
            client = CostManagementClient(context.credential, subscription_id)
            end = date.today()
            start = end - timedelta(days=_LOOKBACK_DAYS)
            scope = f"/subscriptions/{subscription_id}"
            # azure-mgmt-costmanagement's stubs only declare a typed
            # `QueryDefinition` model for `parameters`, but the SDK's
            # serialization layer accepts an equivalent plain dict at
            # runtime (a well-established azure-mgmt convention) - building
            # the nested model classes instead isn't verifiable without a
            # live account, so this is a documented, deliberate ignore
            # rather than an untested "fix."
            parameters = {
                "type": "ActualCost",
                "timeframe": "Custom",
                "time_period": {"from_property": start.isoformat(), "to": end.isoformat()},
                "dataset": {
                    "granularity": "Daily",
                    "aggregation": {"totalCost": {"name": "Cost", "function": "Sum"}},
                    "filter": {
                        "dimensions": {
                            "name": "ResourceId",
                            "operator": "In",
                            "values": [resource.native_id],
                        }
                    },
                },
            }
            result = client.query.usage(scope, parameters)  # type: ignore[call-overload]
        except Exception:  # noqa: BLE001 - cost data unavailability is expected
            return None

        columns = [c.name for c in (result.columns or [])]
        try:
            cost_index = columns.index("Cost")
            currency_index = columns.index("Currency")
        except ValueError:
            return None

        total = 0.0
        currency = "USD"
        found = False
        for row in result.rows or []:
            total += float(row[cost_index])
            currency = row[currency_index]
            found = True
        return (total, currency) if found else None

    @classmethod
    def _estimated_vm_rate(cls, resource: Resource) -> tuple[float, str] | None:
        # Spot VMs have no estimate here: the Retail Prices API's spot rate
        # needs a different filter this hasn't been mapped for, and
        # returning the pay-as-you-go rate under a "spot" label would be
        # actively misleading rather than merely approximate - see
        # TODO.md. Cost Management, tried first, still reports the real
        # figure once a spot VM has run long enough to bill.
        if resource.metadata.get("pricing_model") == "spot":
            return None
        vm_size = resource.metadata.get("vm_size")
        region = resource.region
        if not vm_size or not region:
            return None
        filter_expr = (
            f"serviceName eq 'Virtual Machines' and armRegionName eq '{region}' "
            f"and armSkuName eq '{vm_size}' and priceType eq 'Consumption'"
        )
        # Assumes Linux pricing - a Windows VM's licensing surcharge is a
        # separate meter and is not accounted for here; see TODO.md.
        for item in cls._retail_price_items(filter_expr):
            if "windows" not in str(item.get("productName", "")).lower():
                return (float(item["retailPrice"]), "azure-retail-prices-api")
        return None

    @classmethod
    def _estimated_sql_rate(cls, resource: Resource) -> tuple[float, str] | None:
        sku = resource.metadata.get("sku")
        region = resource.region
        if not sku or not region:
            return None
        filter_expr = (
            f"serviceName eq 'SQL Database' and armRegionName eq '{region}' "
            f"and skuName eq '{sku}' and priceType eq 'Consumption'"
        )
        # skuName matching against the Retail Prices API is best-effort and
        # not validated against real billing data - see TODO.md.
        items = cls._retail_price_items(filter_expr)
        if not items:
            return None
        return (float(items[0]["retailPrice"]), "azure-retail-prices-api")

    @staticmethod
    def _retail_price_items(filter_expr: str) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"$filter": filter_expr})
        url = f"{_RETAIL_PRICES_URL}?{query}"
        try:
            with urllib.request.urlopen(url, timeout=_RETAIL_PRICES_TIMEOUT_SECONDS) as response:
                data = json.loads(response.read())
        except Exception:  # noqa: BLE001 - cost data unavailability is expected
            return []
        items = data.get("Items")
        return items if isinstance(items, list) else []
