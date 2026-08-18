from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .models import EdgeEvent


@dataclass
class ProcessedEvent:
    edge_node: str
    event: EdgeEvent
    payload_hash: str
    edge_features: dict[str, Any]

    def as_record(self) -> dict[str, Any]:
        return {
            "edge_node": self.edge_node,
            "event": self.event.model_dump(mode="json"),
            "payload_hash": self.payload_hash,
            "edge_features": self.edge_features,
        }


class EdgeProcessor:
    """Simulates preprocessing that would happen on an edge device/gateway."""

    def __init__(self, node_id: str):
        self.node_id = node_id

    def process(self, event: EdgeEvent) -> ProcessedEvent:
        canonical = event.model_dump(mode="json")
        encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
        payload_hash = hashlib.sha256(encoded).hexdigest()

        numeric_values = [
            float(v)
            for v in event.measurements.values()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        ]
        edge_features = {
            "numeric_measurement_count": len(numeric_values),
            "measurement_mean": round(sum(numeric_values) / len(numeric_values), 4)
            if numeric_values
            else None,
            "entity_count": len(event.entities),
            "relation_count": len(event.relations),
        }
        return ProcessedEvent(
            edge_node=self.node_id,
            event=event,
            payload_hash=payload_hash,
            edge_features=edge_features,
        )
