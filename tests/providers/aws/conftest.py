"""Shared fixtures for AWS provider/collector tests.

`aws_context` carries a real `boto3.Session` (required because
`AwsCollectionContext.session` is validated by pydantic as an actual
`boto3.Session` instance) with its `.client(...)` method replaced by a mock,
so no test ever calls AWS.
"""

from __future__ import annotations

import boto3
import pytest
from pytest_mock import MockerFixture

from crd.providers.aws.provider import AwsCollectionContext


@pytest.fixture
def aws_context(mocker: MockerFixture) -> AwsCollectionContext:
    session = boto3.Session(region_name="sa-east-1")
    mocker.patch.object(session, "client")
    return AwsCollectionContext(
        run_id="test-run",
        region="sa-east-1",
        account="123456789012",
        session=session,
    )
