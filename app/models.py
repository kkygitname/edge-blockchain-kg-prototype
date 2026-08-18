from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Entity(BaseModel):
    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    attributes: dict[str, Any] = Field(default_factory=dict)


class Relation(BaseModel):
    source: str = Field(min_length=1)
    target: str = Field(min_length=1)
    type: str = Field(min_length=1)
    attributes: dict[str, Any] = Field(default_factory=dict)


class EdgeEvent(BaseModel):
    event_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    source: str = Field(min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    entities: list[Entity] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    measurements: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class IngestReceipt(BaseModel):
    status: str
    edge_node: str
    event_id: str
    payload_hash: str
    block_index: int
    block_hash: str
    kg_triples: int
    kg_entities: int
    kg_observations: int


class AgentQuery(BaseModel):
    question: str = Field(min_length=2)


class AgentResponse(BaseModel):
    answer: str
    plan: list[str]
    tool_results: dict[str, Any]
    verification: dict[str, Any]


class SparqlQuery(BaseModel):
    query: str = Field(min_length=5)
