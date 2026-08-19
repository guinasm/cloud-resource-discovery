from __future__ import annotations

from crd.integrations.transformiq.config import TransformIQSettings


def test_enabled_is_false_when_unconfigured() -> None:
    settings = TransformIQSettings(api_url=None, api_key_secret_id=None)
    assert settings.enabled is False


def test_enabled_is_false_when_only_the_url_is_set() -> None:
    settings = TransformIQSettings(api_url="https://transformiq.example", api_key_secret_id=None)
    assert settings.enabled is False


def test_enabled_is_false_when_only_the_secret_id_is_set() -> None:
    settings = TransformIQSettings(api_url=None, api_key_secret_id="arn:aws:secretsmanager:x")
    assert settings.enabled is False


def test_enabled_is_true_when_both_are_set() -> None:
    settings = TransformIQSettings(
        api_url="https://transformiq.example", api_key_secret_id="arn:aws:secretsmanager:x"
    )
    assert settings.enabled is True


def test_defaults_match_the_documented_starting_point() -> None:
    settings = TransformIQSettings(api_url=None, api_key_secret_id=None)
    assert settings.batch_size == 250
    assert settings.max_retries == 3
