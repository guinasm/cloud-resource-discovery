"""AWS implementation of the `DiscoveryProvider` contract.

`AwsCollectionContext` extends the core `CollectionContext` with the boto3
session, so AWS collectors receive a ready-to-use session without any
collector needing to build its own.
"""

from __future__ import annotations

import boto3

from crd.core.contracts.collector import ResourceCollector
from crd.core.models.context import CollectionContext
from crd.providers.aws.session import build_session


class AwsCollectionContext(CollectionContext):
    session: boto3.Session


class AwsDiscoveryProvider:
    name = "aws"

    def __init__(self, collectors: list[ResourceCollector]) -> None:
        self._collectors = collectors

    def build_context(
        self, *, run_id: str, region: str | None, account: str | None
    ) -> AwsCollectionContext:
        return AwsCollectionContext(
            run_id=run_id,
            region=region,
            account=account,
            session=build_session(region=region),
        )

    def build_collectors(self) -> list[ResourceCollector]:
        return list(self._collectors)
