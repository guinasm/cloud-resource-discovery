"""Shared fixtures for Azure provider/collector tests.

`azure_context` carries a bare `Mock` as its credential - safe because
`AzureCollectionContext.credential` is typed `Any` (see
`providers/azure/provider.py` for why), unlike AWS's context, which needed
a real `boto3.Session`.
"""

from __future__ import annotations

import pytest
from pytest_mock import MockerFixture

from crd.providers.azure.provider import AzureCollectionContext


@pytest.fixture
def azure_context(mocker: MockerFixture) -> AzureCollectionContext:
    return AzureCollectionContext(
        run_id="test-run",
        region=None,
        account="00000000-0000-0000-0000-000000000000",
        credential=mocker.Mock(name="TokenCredential"),
    )
