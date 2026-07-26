from __future__ import annotations

import pytest
from pydantic import ValidationError

from crd.core.models.resource import Relationship, Resource
from tests.conftest import make_resource


def test_resource_requires_core_identity_fields() -> None:
    with pytest.raises(ValidationError):
        Resource()  # type: ignore[call-arg]


def test_resource_defaults_are_empty_not_none() -> None:
    resource = make_resource()

    assert resource.tags == {}
    assert resource.metadata == {}
    assert resource.relationships == []
    assert resource.cost is None


def test_resource_is_immutable() -> None:
    resource = make_resource()

    with pytest.raises(ValidationError):
        resource.name = "changed"  # type: ignore[misc]


def test_resource_accepts_relationships() -> None:
    relationship = Relationship(type="attached_to", target_resource_id="sg-1")
    resource = make_resource(relationships=[relationship])

    assert resource.relationships == [relationship]


def test_resource_provider_and_service_are_free_text_but_required() -> None:
    resource = make_resource(provider="aws", service="s3", resource_type="bucket")

    assert resource.provider == "aws"
    assert resource.service == "s3"
