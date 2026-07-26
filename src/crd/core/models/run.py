"""Request/result models for a discovery run."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from crd.core.models.resource import Resource

CollectorStatus = Literal["success", "partial", "error"]


class DiscoveryRequest(BaseModel):
    """Describes one discovery run: which provider, which collectors, what scope."""

    model_config = ConfigDict(frozen=True)

    provider: str
    collectors: list[str] | None = None
    """Collector names to run. `None` means run every registered collector."""
    regions: list[str] | None = None
    account: str | None = None


class CollectorOutcome(BaseModel):
    """The result of running a single collector, success or failure."""

    model_config = ConfigDict(frozen=True)

    collector: str
    status: CollectorStatus
    resource_count: int
    error: str | None = None
    duration_ms: float | None = None


class RunResult(BaseModel):
    """The full outcome of a discovery run: resources plus per-collector status."""

    model_config = ConfigDict(frozen=True)

    run_id: str
    provider: str
    started_at: datetime
    completed_at: datetime
    resources: list[Resource] = Field(default_factory=list)
    outcomes: list[CollectorOutcome] = Field(default_factory=list)
