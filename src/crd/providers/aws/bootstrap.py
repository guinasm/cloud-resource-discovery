"""The AWS composition root: explicit collector registration (ADR-002).

No filesystem scanning. New collectors are added to `_COLLECTOR_FACTORIES`
by hand. Registration order is execution order. All ten Phase 1 collectors
from docs/ROADMAP.md are registered here.
"""

from __future__ import annotations

from collections.abc import Callable

from crd.core.contracts.collector import ResourceCollector
from crd.core.registry import CollectorRegistry
from crd.providers.aws.collectors.dynamodb import DynamoDbTableCollector
from crd.providers.aws.collectors.ec2 import Ec2InstanceCollector
from crd.providers.aws.collectors.elb import LoadBalancerCollector
from crd.providers.aws.collectors.iam import (
    IamPolicyCollector,
    IamRoleCollector,
    IamUserCollector,
)
from crd.providers.aws.collectors.lambda_function import LambdaFunctionCollector
from crd.providers.aws.collectors.network import (
    SecurityGroupCollector,
    SubnetCollector,
    VpcCollector,
)
from crd.providers.aws.collectors.rds import RdsInstanceCollector
from crd.providers.aws.collectors.s3 import S3BucketCollector
from crd.providers.aws.collectors.sns import SnsTopicCollector
from crd.providers.aws.collectors.sqs import SqsQueueCollector

_COLLECTOR_FACTORIES: list[Callable[[], ResourceCollector]] = [
    Ec2InstanceCollector,
    VpcCollector,
    SubnetCollector,
    SecurityGroupCollector,
    S3BucketCollector,
    IamRoleCollector,
    IamUserCollector,
    IamPolicyCollector,
    LambdaFunctionCollector,
    RdsInstanceCollector,
    LoadBalancerCollector,
    DynamoDbTableCollector,
    SqsQueueCollector,
    SnsTopicCollector,
]


def build_aws_collectors() -> list[ResourceCollector]:
    """Instantiate every registered AWS collector, in a deterministic order."""
    return [factory() for factory in _COLLECTOR_FACTORIES]


def register_aws_collectors(
    registry: CollectorRegistry, collectors: list[ResourceCollector] | None = None
) -> CollectorRegistry:
    """Register AWS collectors into `registry`.

    Pass `collectors` explicitly when the same instances must also be handed
    to `AwsDiscoveryProvider`; otherwise this builds them itself.
    """
    for collector in collectors if collectors is not None else build_aws_collectors():
        registry.register(collector)
    return registry
