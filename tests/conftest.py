from __future__ import annotations

import pytest

from crd.core.models.context import CollectionContext
from crd.core.models.resource import Provenance, Resource


@pytest.fixture
def context() -> CollectionContext:
    return CollectionContext(run_id="test-run", region="sa-east-1", account="123456789012")


def make_resource(resource_id: str = "res-1", **overrides: object) -> Resource:
    defaults: dict[str, object] = {
        "provider": "aws",
        "service": "ec2",
        "resource_type": "instance",
        "resource_id": resource_id,
        "native_id": f"arn:aws:ec2:sa-east-1:123456789012:instance/{resource_id}",
        "region": "sa-east-1",
        "account": "123456789012",
        "provenance": Provenance(
            collected_at="2026-07-26T00:00:00Z",
            collector="fake",
            collector_version="0.1.0",
        ),
    }
    defaults.update(overrides)
    return Resource(**defaults)  # type: ignore[arg-type]
