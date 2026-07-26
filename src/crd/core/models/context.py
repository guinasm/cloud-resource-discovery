"""Execution context passed to collectors, resolvers, and enrichers.

Core defines only provider-agnostic fields. A provider extends this with its
own session/client objects (see `crd.providers.aws.provider.AwsCollectionContext`)
so the core never types against a cloud SDK.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class CollectionContext(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    run_id: str
    region: str | None = None
    account: str | None = None
