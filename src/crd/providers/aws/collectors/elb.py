"""Elastic Load Balancing collector: Application and Network Load Balancers.

Uses the `elbv2` API (`describe_load_balancers`). Classic Load Balancers
(the separate, legacy `elb` API) are deliberately not covered here - see
TODO.md.

`describe_tags` accepts at most 20 resource ARNs per call, so tags are
fetched in batches after every load balancer on a page is known, rather than
one call per load balancer like IAM/Lambda.

ELB billing combines a fixed hourly charge with usage-based Load Balancer
Capacity Units, so - like Lambda/DynamoDB/SQS/SNS - `CostEnricher` only
attempts actual spend via Cost Explorer for this resource type; no static
rate estimate is implemented.
"""

from __future__ import annotations

from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import provenance
from crd.providers.aws.provider import AwsCollectionContext

_DESCRIBE_TAGS_BATCH_SIZE = 20


class LoadBalancerCollector:
    """Collects ALBs/NLBs as `Resource`s with `resource_type="load_balancer"`."""

    name = "aws.elb.load_balancer"
    service = "elb"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every ALB/NLB visible to the session's credentials."""
        client = context.session.client("elbv2", region_name=context.region)
        load_balancers: list[dict[str, Any]] = []
        paginator = client.get_paginator("describe_load_balancers")
        for page in paginator.paginate():
            load_balancers.extend(page.get("LoadBalancers", []))

        tags_by_arn = self._tags_by_arn(client, [lb["LoadBalancerArn"] for lb in load_balancers])
        return [self._normalize(lb, tags_by_arn, context) for lb in load_balancers]

    def _tags_by_arn(self, client: Any, arns: list[str]) -> dict[str, dict[str, str]]:
        """Fetch tags for every ARN, batched to respect `describe_tags`'s 20-ARN limit."""
        tags_by_arn: dict[str, dict[str, str]] = {}
        for start in range(0, len(arns), _DESCRIBE_TAGS_BATCH_SIZE):
            batch = arns[start : start + _DESCRIBE_TAGS_BATCH_SIZE]
            response = client.describe_tags(ResourceArns=batch)
            for description in response.get("TagDescriptions", []):
                tags_by_arn[description["ResourceArn"]] = {
                    tag["Key"]: tag["Value"] for tag in description.get("Tags", [])
                }
        return tags_by_arn

    def _normalize(
        self,
        load_balancer: dict[str, Any],
        tags_by_arn: dict[str, dict[str, str]],
        context: AwsCollectionContext,
    ) -> Resource:
        """Map one raw `describe_load_balancers` entry into a `Resource`."""
        arn = load_balancer["LoadBalancerArn"]
        name = load_balancer["LoadBalancerName"]
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="load_balancer",
            resource_id=name,
            name=name,
            native_id=arn,
            region=context.region,
            account=context.account,
            tags=tags_by_arn.get(arn, {}),
            metadata={
                "type": load_balancer.get("Type"),
                "scheme": load_balancer.get("Scheme"),
                "state": load_balancer.get("State", {}).get("Code"),
                "vpc_id": load_balancer.get("VpcId"),
                "dns_name": load_balancer.get("DNSName"),
                "availability_zones": [
                    az.get("ZoneName") for az in load_balancer.get("AvailabilityZones", [])
                ],
            },
            provenance=provenance(self.name),
        )
