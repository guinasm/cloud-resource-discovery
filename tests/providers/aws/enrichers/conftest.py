"""Fixtures for AWS enricher tests.

Unlike the collector tests, `CostEnricher` calls `session.client(...)` for
more than one AWS service (`ce`, `pricing`, `ec2`). `clients` routes each
service name to its own mock so a test can configure e.g. the `ce` client's
responses independently from the `pricing` client's.
"""

from __future__ import annotations

import pytest
from pytest_mock import MockerFixture

from crd.providers.aws.provider import AwsCollectionContext


@pytest.fixture
def clients(aws_context: AwsCollectionContext, mocker: MockerFixture) -> dict[str, object]:
    registry: dict[str, object] = {}

    def factory(service_name: str, **_kwargs: object) -> object:
        return registry.setdefault(service_name, mocker.MagicMock(name=service_name))

    aws_context.session.client.side_effect = factory
    return registry
