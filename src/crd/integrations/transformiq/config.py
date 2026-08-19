"""Non-secret TransformIQ integration settings.

Kept out of `crd.core.config.Settings` deliberately: core must not know
TransformIQ exists (docs/ADR-004-transformiq-http-exporter.md). The API key
itself is never modeled here - only `api_key_secret_id`, a pointer telling
the AWS provider adapter (`crd.providers.aws.secrets`) which Secrets Manager
secret to read at composition-root time.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class TransformIQSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CRD_TRANSFORMIQ_")

    api_url: str | None = None
    """Base URL of the TransformIQ Cloud Collector API, e.g.
    `https://app.transformiq.example` - endpoint paths are appended by
    `TransformIQClient`. Not itself a secret."""

    api_key_secret_id: str | None = None
    """AWS Secrets Manager secret name or ARN holding the API key. The value
    is never read into this class; see `crd.providers.aws.secrets.get_secret`."""

    batch_size: int = 250
    """Resources per `append` call. See docs/CRD-TransformIQ Implementation
    Context section 5 for tuning guidance (started at 200-500)."""

    timeout_seconds: float = 10.0
    max_retries: int = 3

    @property
    def enabled(self) -> bool:
        """Both a URL and a secret pointer must be configured to export."""
        return bool(self.api_url and self.api_key_secret_id)
