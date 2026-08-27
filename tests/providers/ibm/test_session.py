from __future__ import annotations

import pytest
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from pytest_mock import MockerFixture

from crd.core.errors import ConfigurationError
from crd.providers.ibm.session import build_authenticator


def test_build_authenticator_raises_when_api_key_unset(mocker: MockerFixture) -> None:
    mocker.patch.dict("os.environ", {}, clear=True)

    with pytest.raises(ConfigurationError):
        build_authenticator()


def test_build_authenticator_returns_an_iam_authenticator_using_the_env_var(
    mocker: MockerFixture,
) -> None:
    mocker.patch.dict("os.environ", {"CRD_IBM_API_KEY": "test-key"}, clear=True)

    authenticator = build_authenticator()

    assert isinstance(authenticator, IAMAuthenticator)
