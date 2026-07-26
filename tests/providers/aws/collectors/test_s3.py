from __future__ import annotations

from datetime import UTC, datetime

import pytest
from botocore.exceptions import ClientError

from crd.providers.aws.collectors.s3 import S3BucketCollector
from crd.providers.aws.provider import AwsCollectionContext


def test_collect_returns_empty_list_when_no_buckets(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.list_buckets.return_value = {"Buckets": []}

    resources = S3BucketCollector().collect(aws_context)

    assert resources == []


def test_collect_normalizes_bucket_with_tags(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.list_buckets.return_value = {
        "Buckets": [{"Name": "my-bucket", "CreationDate": datetime(2026, 1, 1, tzinfo=UTC)}]
    }
    client.get_bucket_location.return_value = {"LocationConstraint": "sa-east-1"}
    client.get_bucket_tagging.return_value = {"TagSet": [{"Key": "env", "Value": "prod"}]}

    [resource] = S3BucketCollector().collect(aws_context)

    assert resource.provider == "aws"
    assert resource.service == "s3"
    assert resource.resource_type == "bucket"
    assert resource.resource_id == "my-bucket"
    assert resource.native_id == "arn:aws:s3:::my-bucket"
    assert resource.region == "sa-east-1"
    assert resource.tags == {"env": "prod"}
    assert resource.metadata["creation_date"] == "2026-01-01T00:00:00+00:00"
    assert resource.provenance is not None
    assert resource.provenance.collector == "aws.s3.bucket"


def test_collect_normalizes_us_east_1_location_constraint(
    aws_context: AwsCollectionContext,
) -> None:
    client = aws_context.session.client.return_value
    client.list_buckets.return_value = {"Buckets": [{"Name": "legacy-bucket"}]}
    client.get_bucket_location.return_value = {"LocationConstraint": None}
    client.get_bucket_tagging.return_value = {"TagSet": []}

    [resource] = S3BucketCollector().collect(aws_context)

    assert resource.region == "us-east-1"


def test_collect_treats_missing_tag_set_as_no_tags(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.list_buckets.return_value = {"Buckets": [{"Name": "untagged-bucket"}]}
    client.get_bucket_location.return_value = {"LocationConstraint": "sa-east-1"}
    client.get_bucket_tagging.side_effect = ClientError(
        {"Error": {"Code": "NoSuchTagSet", "Message": "The TagSet does not exist"}},
        "GetBucketTagging",
    )

    [resource] = S3BucketCollector().collect(aws_context)

    assert resource.tags == {}


def test_collect_propagates_unexpected_tagging_errors(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.list_buckets.return_value = {"Buckets": [{"Name": "denied-bucket"}]}
    client.get_bucket_location.return_value = {"LocationConstraint": "sa-east-1"}
    client.get_bucket_tagging.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "denied"}}, "GetBucketTagging"
    )

    with pytest.raises(ClientError):
        S3BucketCollector().collect(aws_context)


def test_collect_aggregates_multiple_buckets(aws_context: AwsCollectionContext) -> None:
    client = aws_context.session.client.return_value
    client.list_buckets.return_value = {
        "Buckets": [{"Name": "bucket-a"}, {"Name": "bucket-b"}]
    }
    client.get_bucket_location.return_value = {"LocationConstraint": "sa-east-1"}
    client.get_bucket_tagging.return_value = {"TagSet": []}

    resources = S3BucketCollector().collect(aws_context)

    assert {r.resource_id for r in resources} == {"bucket-a", "bucket-b"}
