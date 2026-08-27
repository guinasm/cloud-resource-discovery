"""Shared fixtures for IBM Cloud provider/collector tests.

`ibm_context` carries a bare `Mock` as its authenticator - safe because
`IbmCollectionContext.authenticator` is typed `Any` (see
`providers/ibm/provider.py` for why), the same reasoning
`tests/providers/azure/conftest.py::azure_context` documents.
"""

from __future__ import annotations

import pytest
from pytest_mock import MockerFixture

from crd.providers.ibm.provider import IbmCollectionContext


@pytest.fixture
def ibm_context(mocker: MockerFixture) -> IbmCollectionContext:
    return IbmCollectionContext(
        run_id="test-run",
        region="us-south",
        account="00000000000000000000000000000000",
        authenticator=mocker.Mock(name="Authenticator"),
    )
