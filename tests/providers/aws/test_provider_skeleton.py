from __future__ import annotations

import boto3
from pytest_mock import MockerFixture

from crd.core.registry import CollectorRegistry
from crd.providers.aws.bootstrap import build_aws_collectors, register_aws_collectors
from crd.providers.aws.provider import AwsCollectionContext, AwsDiscoveryProvider


def test_build_aws_collectors_returns_the_registered_phase_1_collectors() -> None:
    names = {collector.name for collector in build_aws_collectors()}

    assert names == {
        "aws.ec2.instance",
        "aws.ec2.vpc",
        "aws.ec2.subnet",
        "aws.ec2.security_group",
        "aws.s3.bucket",
        "aws.iam.role",
        "aws.iam.user",
        "aws.iam.policy",
        "aws.lambda.function",
        "aws.rds.instance",
        "aws.elb.load_balancer",
        "aws.dynamodb.table",
        "aws.sqs.queue",
        "aws.sns.topic",
    }


def test_register_aws_collectors_populates_the_registry_with_phase_1_collectors() -> None:
    registry = register_aws_collectors(CollectorRegistry())

    assert len(registry) == 14


def test_provider_build_context_uses_a_mocked_session(mocker: MockerFixture) -> None:
    fake_session = boto3.Session(region_name="sa-east-1")
    mocker.patch("crd.providers.aws.provider.build_session", return_value=fake_session)
    provider = AwsDiscoveryProvider(collectors=[])

    context = provider.build_context(run_id="run-1", region="sa-east-1", account="123456789012")

    assert isinstance(context, AwsCollectionContext)
    assert context.run_id == "run-1"
    assert context.region == "sa-east-1"
    assert context.session is fake_session


def test_provider_name_is_stable() -> None:
    assert AwsDiscoveryProvider(collectors=[]).name == "aws"


def test_build_collectors_returns_what_was_injected() -> None:
    class FakeCollector:
        name = "aws.fake"
        service = "fake"

        def collect(self, context: object) -> list[object]:
            return []

    collector = FakeCollector()
    provider = AwsDiscoveryProvider(collectors=[collector])

    assert provider.build_collectors() == [collector]
