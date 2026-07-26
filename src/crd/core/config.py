"""Application settings, loaded from environment variables.

Only non-secret configuration lives here. Secrets, when actually needed, are
resolved by the provider adapter (e.g. from AWS Secrets Manager), never read
directly into `Settings`.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRD_")

    provider: str = "aws"
    region: str | None = None
    account: str | None = None
    collectors: list[str] | None = None
    log_level: str = "INFO"
    metrics_namespace: str = "CRD"
    service_name: str = Field(default="crd")
