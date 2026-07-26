"""Shared helpers for AWS collectors.

Internal to the AWS provider package (leading underscore): not part of any
public contract, just normalization logic duplicated across collectors that
share EC2-style tag lists and provenance stamping.
"""

from __future__ import annotations

from datetime import UTC, datetime

from crd.core.models.resource import Provenance

COLLECTOR_VERSION = "0.1.0"
"""Bumped when a collector's normalization logic changes shape, not on every edit."""


def ec2_style_tags(tags: list[dict[str, str]] | None) -> dict[str, str]:
    """Normalize an EC2-style tag list (`[{"Key": ..., "Value": ...}]`) into a dict."""
    return {tag["Key"]: tag["Value"] for tag in tags or []}


def provenance(collector_name: str) -> Provenance:
    """Build a `Provenance` stamped with the current collection time."""
    return Provenance(
        collected_at=datetime.now(UTC),
        collector=collector_name,
        collector_version=COLLECTOR_VERSION,
    )
