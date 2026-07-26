"""boto3 session/client construction, isolated so no other module needs to
import boto3 directly.
"""

from __future__ import annotations

import boto3


def build_session(*, region: str | None = None) -> boto3.Session:
    return boto3.Session(region_name=region)
