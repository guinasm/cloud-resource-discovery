"""Shared helpers for AWS collectors.

Internal to the AWS provider package (leading underscore): not part of any
public contract, just normalization logic duplicated across collectors that
share the same `[{"Key": ..., "Value": ...}]` tag shape (EC2, RDS, IAM) and
provenance stamping.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from crd.core.models.resource import Provenance

COLLECTOR_VERSION = "0.1.0"
"""Bumped when a collector's normalization logic changes shape, not on every edit."""


def key_value_tags(tags: list[dict[str, str]] | None) -> dict[str, str]:
    """Normalize a `[{"Key": ..., "Value": ...}]` tag list into a dict.

    Used by every collector whose service returns tags in this shape
    (EC2, RDS, IAM); services with a different tag API (S3, Lambda,
    DynamoDB, SQS, SNS) normalize inline where they're collected.
    """
    return {tag["Key"]: tag["Value"] for tag in tags or []}


def isoformat(value: Any) -> str | None:
    """Format a `datetime`-like value for `Resource.metadata`, passing `None` through."""
    return value.isoformat() if value is not None else None


def provenance(collector_name: str) -> Provenance:
    """Build a `Provenance` stamped with the current collection time."""
    return Provenance(
        collected_at=datetime.now(UTC),
        collector=collector_name,
        collector_version=COLLECTOR_VERSION,
    )
