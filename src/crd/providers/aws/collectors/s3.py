"""S3 bucket collector.

S3 is a global service: `list_buckets` has no pagination token in botocore
and bucket counts are small relative to EC2/RDS inventories, so no paginator
is used here. Region and tags require one extra call per bucket
(`get_bucket_location`, `get_bucket_tagging`). A bucket with no tag set
raises `NoSuchTagSet`, which is an expected, normal condition normalized to
empty tags rather than treated as a collection failure.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from botocore.exceptions import ClientError

from crd.core.models.resource import Resource
from crd.providers.aws.collectors._util import provenance
from crd.providers.aws.provider import AwsCollectionContext


class S3BucketCollector:
    """Collects S3 buckets as `Resource`s with `resource_type="bucket"`."""

    name = "aws.s3.bucket"
    service = "s3"

    def collect(self, context: AwsCollectionContext) -> list[Resource]:
        """Return every bucket visible to the session's credentials."""
        client = context.session.client("s3")
        response = client.list_buckets()
        return [self._normalize(bucket, client, context) for bucket in response.get("Buckets", [])]

    def _normalize(
        self, bucket: Mapping[str, Any], client: Any, context: AwsCollectionContext
    ) -> Resource:
        """Map one raw `list_buckets` entry, enriched with location and tags, into a `Resource`."""
        name = bucket["Name"]
        creation_date = bucket.get("CreationDate")
        return Resource(
            provider="aws",
            service=self.service,
            resource_type="bucket",
            resource_id=name,
            name=name,
            native_id=f"arn:aws:s3:::{name}",
            region=self._bucket_region(client, name),
            account=context.account,
            tags=self._bucket_tags(client, name),
            metadata={
                "creation_date": creation_date.isoformat() if creation_date else None,
            },
            provenance=provenance(self.name),
        )

    @staticmethod
    def _bucket_region(client: Any, name: str) -> str:
        """`get_bucket_location` returns `None`/empty for us-east-1; normalize it explicitly."""
        location = client.get_bucket_location(Bucket=name).get("LocationConstraint")
        return location or "us-east-1"

    @staticmethod
    def _bucket_tags(client: Any, name: str) -> dict[str, str]:
        """Return the bucket's tags, or an empty dict if it has none."""
        try:
            tag_set = client.get_bucket_tagging(Bucket=name).get("TagSet", [])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "NoSuchTagSet":
                return {}
            raise
        return {tag["Key"]: tag["Value"] for tag in tag_set}
