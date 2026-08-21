"""Azure credential construction, isolated so no other module needs to
import `azure-identity` directly - mirrors `providers/aws/session.py`.

`DefaultAzureCredential` resolves to the Function App's system-assigned
Managed Identity when running in Azure, and falls back through environment
variables / `az login` for local development. No long-lived secret is
stored anywhere for this provider, unlike AWS's access keys.
"""

from __future__ import annotations

from azure.core.credentials import TokenCredential
from azure.identity import DefaultAzureCredential


def build_credential() -> TokenCredential:
    return DefaultAzureCredential()
