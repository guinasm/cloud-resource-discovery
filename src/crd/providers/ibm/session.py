"""IBM Cloud authenticator construction, isolated so no other module needs
to import `ibm_cloud_sdk_core` directly - mirrors `providers/aws/session.py`
and `providers/azure/session.py`.

Unlike AWS (boto3's default credential chain) and Azure
(`DefaultAzureCredential`, which resolves to a Managed Identity in Azure or
falls back to `az login` locally), IBM Cloud has no ambient-credential
mechanism this codebase can rely on: an API key is the only supported
credential source for v1. `CRD_IBM_API_KEY` is therefore read at
authenticator-construction time, not lazily - the same "fail clearly, fail
early" instinct behind Azure's `require_subscription_id`, just triggered one
step earlier here since IBM has nothing to fall back to if the key is
missing.
"""

from __future__ import annotations

import os

from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

from crd.core.errors import ConfigurationError

_API_KEY_ENV_VAR = "CRD_IBM_API_KEY"


def build_authenticator() -> IAMAuthenticator:
    api_key = os.environ.get(_API_KEY_ENV_VAR)
    if not api_key:
        raise ConfigurationError(
            f"IBM Cloud discovery requires the {_API_KEY_ENV_VAR} environment variable to be set"
        )
    return IAMAuthenticator(apikey=api_key)
