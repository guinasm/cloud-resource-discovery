"""Lambda function collector.

Named `lambda_function.py`, not `lambda.py`, since `lambda` is a Python
keyword. `list_functions` doesn't include tags; `list_tags` is one extra
call per function, keyed by ARN (not a paginated call).

Lambda billing is usage-based (requests + GB-seconds), not a fixed
per-function rate, so `CostEnricher` only attempts actual spend via Cost
Explorer for this resource type - there is no meaningful list-price
estimate to fall back to.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import provenance
from crd.providers.aws.provider import AwsCollectionContext


class LambdaFunctionCollector:
    """Collects Lambda functions as `Resource`s with `resource_type="function"`."""

    name = "aws.lambda.function"
    service = "lambda"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every Lambda function visible to the session's credentials."""
        client = context.session.client("lambda", region_name=context.region)
        resources: list[Resource] = []
        paginator = client.get_paginator("list_functions")
        for page in paginator.paginate():
            for function in page.get("Functions", []):
                resources.append(self._normalize(function, client, context))
        return resources

    def _normalize(
        self, function: Mapping[str, Any], client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Map one raw `list_functions` entry into a `Resource`, fetching its tags."""
        function_arn = function["FunctionArn"]
        function_name = function["FunctionName"]
        tags = client.list_tags(Resource=function_arn).get("Tags", {})
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="function",
            resource_id=function_name,
            name=function_name,
            native_id=function_arn,
            region=context.region,
            account=context.account,
            tags=tags,
            metadata={
                "runtime": function.get("Runtime"),
                "memory_size": function.get("MemorySize"),
                "timeout": function.get("Timeout"),
                "architectures": function.get("Architectures"),
                "package_type": function.get("PackageType"),
                "last_modified": function.get("LastModified"),
            },
            provenance=provenance(self.name),
        )
