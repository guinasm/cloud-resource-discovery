"""The unified resource model. See docs/ARCHITECTURE.md for the schema rationale.

Provider-specific attributes belong in `Resource.metadata`, not as new top-level
fields or per-service resource types.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CostConfidence = Literal["low", "medium", "high"]


class Relationship(BaseModel):
    """A typed, directed edge from a resource to another resource."""

    model_config = ConfigDict(frozen=True)

    type: str
    target_resource_id: str
    target_native_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Cost(BaseModel):
    """Optional cost data. Confidence must reflect allocation accuracy.

    A resource without reliable per-resource cost allocation should omit
    `Cost` entirely rather than report a misleading estimate. `metadata`
    records how the figure was derived (e.g. `pricing_model: "spot"`,
    `lookback_days: 1`) - it documents the cost model chosen alongside the
    amount itself, without inventing new top-level fields per source.
    """

    model_config = ConfigDict(frozen=True)

    amount: float
    currency: str
    period: str
    source: str
    confidence: CostConfidence
    metadata: dict[str, Any] = Field(default_factory=dict)


class Provenance(BaseModel):
    """Records how and when a resource was observed."""

    model_config = ConfigDict(frozen=True)

    collected_at: datetime
    collector: str
    collector_version: str
    source: str | None = None


class Resource(BaseModel):
    """The single, stable, provider-independent resource schema."""

    model_config = ConfigDict(frozen=True)

    provider: str
    service: str
    resource_type: str
    resource_id: str
    name: str | None = None
    native_id: str
    region: str | None = None
    account: str | None = None
    tags: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    relationships: list[Relationship] = Field(default_factory=list)
    cost: Cost | None = None
    provenance: Provenance | None = None
