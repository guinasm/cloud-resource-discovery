from __future__ import annotations

import boto3
import pytest
from pytest_mock import MockerFixture

from crd.providers.aws.secrets import SecretNotFoundError, get_secret


def test_get_secret_returns_the_secret_string(mocker: MockerFixture) -> None:
    session = boto3.Session(region_name="us-east-1")
    client = mocker.patch.object(session, "client").return_value
    client.get_secret_value.return_value = {"SecretString": "the-api-key"}

    value = get_secret("crd-transformiq-api-key", session=session)

    assert value == "the-api-key"
    session.client.assert_called_once_with("secretsmanager")
    client.get_secret_value.assert_called_once_with(SecretId="crd-transformiq-api-key")


def test_get_secret_raises_when_the_secret_has_no_string_value(mocker: MockerFixture) -> None:
    session = boto3.Session(region_name="us-east-1")
    client = mocker.patch.object(session, "client").return_value
    client.get_secret_value.return_value = {}

    with pytest.raises(SecretNotFoundError):
        get_secret("crd-transformiq-api-key", session=session)


def test_get_secret_builds_its_own_session_when_none_is_given(mocker: MockerFixture) -> None:
    fake_session = boto3.Session(region_name="us-east-1")
    mocker.patch.object(fake_session, "client").return_value.get_secret_value.return_value = {
        "SecretString": "value"
    }
    mocker.patch("crd.providers.aws.secrets.boto3.Session", return_value=fake_session)

    value = get_secret("crd-transformiq-api-key")

    assert value == "value"
