from __future__ import annotations

from typing import Any

from rdflib import Namespace, URIRef


class SemanticMapper:
    """Maps source vocabulary into the shared ontology vocabulary."""

    def __init__(self, mappings: dict[str, Any], ontology_ns: Namespace):
        self.ontology_ns = ontology_ns
        self.entity_types = {
            str(k).casefold(): str(v) for k, v in mappings.get("entity_types", {}).items()
        }
        self.relation_types = {
            str(k).upper(): str(v) for k, v in mappings.get("relation_types", {}).items()
        }

    def entity_class(self, source_type: str) -> URIRef:
        local = self.entity_types.get(source_type.casefold(), "Entity")
        return self.ontology_ns[local]

    def relation_property(self, source_relation: str) -> URIRef:
        local = self.relation_types.get(source_relation.upper(), "relatedTo")
        return self.ontology_ns[local]
