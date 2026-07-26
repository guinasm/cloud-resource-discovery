"""Application service: the single entrypoint a runtime host calls.

A runtime host builds a `DiscoveryProvider` and a `DiscoveryEngine` at its
composition root, then calls `DiscoveryApplicationService.run` with the
request derived from the incoming platform event. This keeps hosts free of
discovery business logic.
"""

from __future__ import annotations

from crd.core.contracts.provider import DiscoveryProvider
from crd.core.models.run import DiscoveryRequest, RunResult
from crd.core.pipeline import DiscoveryEngine, new_run_id


class DiscoveryApplicationService:
    def __init__(self, provider: DiscoveryProvider, engine: DiscoveryEngine) -> None:
        self._provider = provider
        self._engine = engine

    def run(self, request: DiscoveryRequest) -> RunResult:
        region = request.regions[0] if request.regions else None
        context = self._provider.build_context(
            run_id=new_run_id(), region=region, account=request.account
        )
        return self._engine.run(request, context)
