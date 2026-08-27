"""Resource cost enricher for IBM Cloud - mirrors the actual-spend half of
`providers/aws/enrichers/cost.py` / `providers/azure/enrichers/cost.py`.

**No rate-estimate fallback tier for v1**, unlike AWS (Price List API/EC2
spot price history) and Azure (Retail Prices API): IBM's Global Catalog
pricing API isn't as cleanly consumable as either of those - it returns
per-plan/per-metric pricing that would need real account plan data to turn
into a meaningful per-resource hourly rate, which isn't a speculative
solve-it-blind change to make without a real account to validate against.
This is a documented v1 gap (TODO.md), not a silently narrower
implementation.

**Source**: IBM Cloud Usage Reports (`UsageReportsV4.get_resource_usage_account`,
filtered to the resource's own `native_id`/CRN via `resource_instance_id`) -
the month-to-date actual cost for that one resource instance, summed across
every billing metric it accrued. `source="ibm-usage-reports"`,
`confidence="high"`, mirroring AWS Cost Explorer's and Azure Cost
Management's "actual spend, tried first" role, just without those two
providers' rate-estimate fallback.

Every lookup is isolated per resource: a failure or missing-data response
leaves `Resource.cost` as `None` for that resource rather than raising -
same isolation both other providers' enrichers use.

Out of scope entirely (no API calls made): VPCs, subnets, security groups,
and every IAM resource type (access groups, service IDs, policies) have no
direct IBM Cloud charge - matching AWS/Azure's own skip lists for their
network/IAM-equivalent resource types.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ibm_platform_services import UsageReportsV4

from crd.core.models.resource import Cost, Resource
from crd.providers.ibm.collectors._util import require_account_id
from crd.providers.ibm.provider import IbmCollectionContext

_COST_ENRICHED_TYPES = {
    ("vpc", "instance"),
    ("vpc", "load_balancer"),
    ("cos", "instance"),
    ("databases", "instance"),
    ("cloudant", "instance"),
    ("event_streams", "instance"),
}


class IbmCostEnricher:
    """Adds `Resource.cost` (actual spend only) for resource types IBM Cloud
    bills directly; passes the rest through untouched."""

    name = "ibm.cost"

    def enrich(self, resources: list[Resource], context: IbmCollectionContext) -> list[Resource]:
        return [self._with_cost(resource, context) for resource in resources]

    def _with_cost(self, resource: Resource, context: IbmCollectionContext) -> Resource:
        key = (resource.service, resource.resource_type)
        if key not in _COST_ENRICHED_TYPES:
            return resource

        cost = self._actual_cost(resource, context)
        if cost is None:
            return resource
        return resource.model_copy(update={"cost": cost})

    @staticmethod
    def _actual_cost(resource: Resource, context: IbmCollectionContext) -> Cost | None:
        """Sum this billing month's actual metered cost for this resource's CRN."""
        try:
            account_id = require_account_id(context)
            client = UsageReportsV4(authenticator=context.authenticator)
            billingmonth = datetime.now(UTC).strftime("%Y-%m")
            result: dict[str, Any] = client.get_resource_usage_account(
                account_id=account_id,
                billingmonth=billingmonth,
                resource_instance_id=resource.native_id,
                limit=1,
            ).get_result()
        except Exception:  # noqa: BLE001 - cost data unavailability is expected
            return None

        instances = result.get("resources") or []
        if not instances:
            return None
        instance = instances[0]

        total = sum(float(metric.get("cost", 0.0)) for metric in instance.get("usage") or [])
        return Cost(
            amount=total,
            currency=instance.get("currency_code", "USD"),
            period=f"month_to_date:{billingmonth}",
            source="ibm-usage-reports",
            confidence="high",
            metadata={"plan_id": instance.get("plan_id"), "billingmonth": billingmonth},
        )
