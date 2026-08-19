"""AWS Secrets Manager access, isolated so no other module needs to import
boto3 directly to read a secret - mirrors `providers/aws/session.py`'s
isolation of `boto3.Session` construction.

CRD's first real secret is the TransformIQ API key
(`docs/ADR-004-transformiq-http-exporter.md`); this module stays generic
rather than TransformIQ-specific in case a future integration needs it too.
"""

from __future__ import annotations

import boto3

from crd.core.errors import CrdError


class SecretNotFoundError(CrdError):
    """The requested secret does not exist or has no current value."""

    def __init__(self, secret_id: str) -> None:
        self.secret_id = secret_id
        super().__init__(f"secret '{secret_id}' was not found or has no string value")


def get_secret(secret_id: str, *, session: boto3.Session | None = None) -> str:
    """Return the current string value of a Secrets Manager secret.

    Never logs `secret_id`'s resolved value (CODING-STANDARDS.md: "Never log
    credentials, secrets, raw authorization headers, or full sensitive
    payloads") - callers must take the same care with the return value.
    """
    client = (session or boto3.Session()).client("secretsmanager")
    response = client.get_secret_value(SecretId=secret_id)
    value = response.get("SecretString")
    if not value:
        raise SecretNotFoundError(secret_id)
    return str(value)
