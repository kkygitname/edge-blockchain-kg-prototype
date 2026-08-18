from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

from ..edge import ProcessedEvent
from .mapper import SemanticMapper
from .resolver import EntityResolver, slugify

ONTOLOGY_NS = Namespace("https://example.org/trusted-kg/ontology#")
RESOURCE_NS = Namespace("https://example.org/trusted-kg/resource/")


class KnowledgeGraphStore:
    """RDF/OWL knowledge graph with semantic mapping and provenance links."""

    def __init__(
        self,
        ontology_path: str | Path,
        mappings_path: str | Path,
        output_path: str | Path | None = None,
    ):
        self.ontology_path = Path(ontology_path)
        self.mappings_path = Path(mappings_path)
        self.output_path = Path(output_path) if output_path else None

        self.ontology = Graph()
        self.ontology.parse(self.ontology_path, format="turtle")

        mappings = json.loads(self.mappings_path.read_text(encoding="utf-8"))
        self.resolver = EntityResolver(mappings)
        self.mapper = SemanticMapper(mappings, ONTOLOGY_NS)

        self.data = Graph()
        self._bind(self.data)
        self._bind(self.ontology)

    @staticmethod
    def _bind(graph: Graph) -> None:
        graph.bind("tko", ONTOLOGY_NS)
        graph.bind("res", RESOURCE_NS)
        graph.bind("rdf", RDF)
        graph.bind("rdfs", RDFS)
        graph.bind("owl", OWL)
        graph.bind("xsd", XSD)

    def reset(self) -> None:
        self.data = Graph()
        self._bind(self.data)
        self._persist()

    def _persist(self) -> None:
        if self.output_path is None:
            return
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.data.serialize(destination=self.output_path, format="turtle")

    @staticmethod
    def _literal(value: Any) -> Literal:
        if isinstance(value, bool):
            return Literal(value, datatype=XSD.boolean)
        if isinstance(value, int):
            return Literal(value, datatype=XSD.integer)
        if isinstance(value, float):
            return Literal(value, datatype=XSD.double)
        if value is None:
            return Literal("null")
        if isinstance(value, (dict, list)):
            return Literal(json.dumps(value, sort_keys=True))
        return Literal(str(value))

    @staticmethod
    def _local_name(uri: URIRef) -> str:
        text = str(uri)
        if "#" in text:
            return text.rsplit("#", 1)[1]
        return text.rstrip("/").rsplit("/", 1)[-1]

    def entity_uri(self, local_or_canonical_id: str) -> URIRef:
        canonical = self.resolver.resolve(local_or_canonical_id)
        return RESOURCE_NS[f"entity-{canonical}"]

    def event_uri(self, event_id: str) -> URIRef:
        return RESOURCE_NS[f"event-{slugify(event_id)}"]

    def _combined(self) -> Graph:
        combined = Graph()
        self._bind(combined)
        for triple in self.ontology:
            combined.add(triple)
        for triple in self.data:
            combined.add(triple)
        return combined

    def _superclasses(self, class_uri: URIRef) -> set[URIRef]:
        result: set[URIRef] = set()
        frontier = [class_uri]
        while frontier:
            current = frontier.pop()
            for parent in self.ontology.objects(current, RDFS.subClassOf):
                if isinstance(parent, URIRef) and parent not in result:
                    result.add(parent)
                    frontier.append(parent)
        return result

    def inferred_types(self, entity_uri: URIRef) -> list[str]:
        explicit = {
            obj
            for obj in self.data.objects(entity_uri, RDF.type)
            if isinstance(obj, URIRef)
        }
        all_types = set(explicit)
        for class_uri in explicit:
            all_types.update(self._superclasses(class_uri))
        return sorted(self._local_name(uri) for uri in all_types)

    def _superproperties(self, predicate: URIRef) -> set[URIRef]:
        result: set[URIRef] = set()
        frontier = [predicate]
        while frontier:
            current = frontier.pop()
            for parent in self.ontology.objects(current, RDFS.subPropertyOf):
                if isinstance(parent, URIRef) and parent not in result:
                    result.add(parent)
                    frontier.append(parent)
        return result

    def integrate(self, processed: ProcessedEvent, block_hash: str) -> dict[str, int]:
        event = processed.event
        event_uri = self.event_uri(event.event_id)
        source_uri = RESOURCE_NS[f"source-{slugify(event.source)}"]
        edge_uri = RESOURCE_NS[f"edge-{slugify(processed.edge_node)}"]

        self.data.add((event_uri, RDF.type, ONTOLOGY_NS.Observation))
        self.data.add((event_uri, ONTOLOGY_NS.eventId, Literal(event.event_id)))
        self.data.add((event_uri, ONTOLOGY_NS.eventType, Literal(event.event_type)))
        self.data.add(
            (
                event_uri,
                ONTOLOGY_NS.observedAt,
                Literal(event.timestamp.isoformat(), datatype=XSD.dateTime),
            )
        )
        self.data.add((event_uri, ONTOLOGY_NS.payloadHash, Literal(processed.payload_hash)))
        self.data.add((event_uri, ONTOLOGY_NS.blockHash, Literal(block_hash)))

        self.data.add((source_uri, RDF.type, ONTOLOGY_NS.SourceSystem))
        self.data.add((source_uri, ONTOLOGY_NS.canonicalId, Literal(slugify(event.source))))
        self.data.add((edge_uri, RDF.type, ONTOLOGY_NS.EdgeNode))
        self.data.add((edge_uri, ONTOLOGY_NS.canonicalId, Literal(slugify(processed.edge_node))))
        self.data.add((event_uri, ONTOLOGY_NS.producedBy, source_uri))
        self.data.add((event_uri, ONTOLOGY_NS.ingestedBy, edge_uri))

        for entity in event.entities:
            canonical_id = self.resolver.resolve(entity.id)
            entity_uri = RESOURCE_NS[f"entity-{canonical_id}"]
            self.data.add((entity_uri, RDF.type, self.mapper.entity_class(entity.type)))
            self.data.add((entity_uri, ONTOLOGY_NS.canonicalId, Literal(canonical_id)))
            self.data.add((entity_uri, ONTOLOGY_NS.alias, Literal(entity.id)))
            self.data.add((event_uri, ONTOLOGY_NS.mentions, entity_uri))

            for index, (name, value) in enumerate(sorted(entity.attributes.items())):
                attr_uri = RESOURCE_NS[
                    f"attribute-{slugify(event.event_id)}-{canonical_id}-{index}"
                ]
                self.data.add((attr_uri, RDF.type, ONTOLOGY_NS.Attribute))
                self.data.add((attr_uri, ONTOLOGY_NS.attributeName, Literal(name)))
                self.data.add((attr_uri, ONTOLOGY_NS.attributeValue, self._literal(value)))
                self.data.add((entity_uri, ONTOLOGY_NS.hasAttribute, attr_uri))

        for index, relation in enumerate(event.relations):
            source = self.entity_uri(relation.source)
            target = self.entity_uri(relation.target)
            predicate = self.mapper.relation_property(relation.type)

            # Direct semantic triple.
            self.data.add((source, predicate, target))
            # Materialize lightweight RDFS sub-property implications.
            for superproperty in self._superproperties(predicate):
                self.data.add((source, superproperty, target))

            # RDF reification keeps relation-level evidence/provenance explicit.
            assertion_uri = RESOURCE_NS[
                f"assertion-{slugify(event.event_id)}-{index}"
            ]
            self.data.add((assertion_uri, RDF.type, RDF.Statement))
            self.data.add((assertion_uri, RDF.type, ONTOLOGY_NS.RelationAssertion))
            self.data.add((assertion_uri, RDF.subject, source))
            self.data.add((assertion_uri, RDF.predicate, predicate))
            self.data.add((assertion_uri, RDF.object, target))
            self.data.add((assertion_uri, ONTOLOGY_NS.supportedBy, event_uri))

        for index, (name, value) in enumerate(sorted(event.measurements.items())):
            measurement_uri = RESOURCE_NS[f"measurement-{slugify(event.event_id)}-{index}"]
            self.data.add((measurement_uri, RDF.type, ONTOLOGY_NS.Measurement))
            self.data.add((measurement_uri, ONTOLOGY_NS.measurementName, Literal(name)))
            self.data.add((measurement_uri, ONTOLOGY_NS.measurementValue, self._literal(value)))
            self.data.add((event_uri, ONTOLOGY_NS.hasMeasurement, measurement_uri))

        for name, value in sorted(processed.edge_features.items()):
            feature_uri = RESOURCE_NS[
                f"edge-feature-{slugify(event.event_id)}-{slugify(name)}"
            ]
            self.data.add((feature_uri, RDF.type, ONTOLOGY_NS.Measurement))
            self.data.add((feature_uri, ONTOLOGY_NS.edgeFeatureName, Literal(name)))
            self.data.add((feature_uri, ONTOLOGY_NS.edgeFeatureValue, self._literal(value)))
            self.data.add((event_uri, ONTOLOGY_NS.hasMeasurement, feature_uri))

        self._persist()
        summary = self.summary()
        return {
            "triples": summary["data_triples"],
            "entities": summary["entities"],
            "observations": summary["observations"],
        }

    def summary(self) -> dict[str, Any]:
        entities = {
            subject
            for subject, _, _ in self.data.triples((None, ONTOLOGY_NS.canonicalId, None))
            if str(subject).startswith(str(RESOURCE_NS) + "entity-")
        }
        observations = set(self.data.subjects(RDF.type, ONTOLOGY_NS.Observation))
        assertions = set(self.data.subjects(RDF.type, ONTOLOGY_NS.RelationAssertion))
        sources = set(self.data.subjects(RDF.type, ONTOLOGY_NS.SourceSystem))
        edges = set(self.data.subjects(RDF.type, ONTOLOGY_NS.EdgeNode))
        return {
            "data_triples": len(self.data),
            "ontology_triples": len(self.ontology),
            "entities": len(entities),
            "observations": len(observations),
            "relation_assertions": len(assertions),
            "source_systems": len(sources),
            "edge_nodes": len(edges),
        }

    def ontology_summary(self) -> dict[str, Any]:
        classes = sorted(
            self._local_name(subject)
            for subject in self.ontology.subjects(RDF.type, OWL.Class)
            if isinstance(subject, URIRef)
        )
        object_properties = sorted(
            self._local_name(subject)
            for subject in self.ontology.subjects(RDF.type, OWL.ObjectProperty)
            if isinstance(subject, URIRef)
        )
        datatype_properties = sorted(
            self._local_name(subject)
            for subject in self.ontology.subjects(RDF.type, OWL.DatatypeProperty)
            if isinstance(subject, URIRef)
        )
        return {
            "classes": classes,
            "object_properties": object_properties,
            "datatype_properties": datatype_properties,
            "triples": len(self.ontology),
        }

    def recent_events(self, limit: int = 5) -> list[dict[str, Any]]:
        query = """
        PREFIX tko: <https://example.org/trusted-kg/ontology#>
        SELECT ?event ?eventId ?eventType ?time ?source ?blockHash
        WHERE {
          ?event a tko:Observation ;
                 tko:eventId ?eventId ;
                 tko:eventType ?eventType ;
                 tko:observedAt ?time ;
                 tko:producedBy ?source ;
                 tko:blockHash ?blockHash .
        }
        ORDER BY DESC(?time)
        LIMIT %d
        """ % int(limit)
        return self._select(query)

    def describe_entity(self, entity_id: str) -> dict[str, Any]:
        canonical_id = self.resolver.resolve(entity_id)
        entity_uri = self.entity_uri(entity_id)
        if (entity_uri, ONTOLOGY_NS.canonicalId, None) not in self.data:
            return {
                "found": False,
                "requested_id": entity_id,
                "canonical_id": canonical_id,
            }

        aliases = sorted(str(value) for value in self.data.objects(entity_uri, ONTOLOGY_NS.alias))
        types = self.inferred_types(entity_uri)

        query = """
        PREFIX tko: <https://example.org/trusted-kg/ontology#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        SELECT ?direction ?predicate ?other ?eventId ?event ?source
        WHERE {
          {
            ?assertion a tko:RelationAssertion ;
                       rdf:subject ?entity ;
                       rdf:predicate ?predicate ;
                       rdf:object ?other ;
                       tko:supportedBy ?event .
            BIND("out" AS ?direction)
          }
          UNION
          {
            ?assertion a tko:RelationAssertion ;
                       rdf:subject ?other ;
                       rdf:predicate ?predicate ;
                       rdf:object ?entity ;
                       tko:supportedBy ?event .
            BIND("in" AS ?direction)
          }
          ?event tko:eventId ?eventId ; tko:producedBy ?source .
        }
        """
        rows = self._select(query, init_bindings={"entity": entity_uri})
        connections = []
        supporting_event_ids: set[str] = set()
        for row in rows:
            other_uri = URIRef(row["other"])
            other_id = next(
                (str(v) for v in self.data.objects(other_uri, ONTOLOGY_NS.canonicalId)),
                self._local_name(other_uri),
            )
            event_id = row["eventId"]
            supporting_event_ids.add(event_id)
            connections.append(
                {
                    "direction": row["direction"],
                    "predicate": self._local_name(URIRef(row["predicate"])),
                    "other_entity": other_id,
                    "event_id": event_id,
                    "source": self._local_name(URIRef(row["source"])),
                }
            )

        return {
            "found": True,
            "requested_id": entity_id,
            "canonical_id": canonical_id,
            "uri": str(entity_uri),
            "aliases": aliases,
            "semantic_types": types,
            "connections": connections,
            "supporting_event_ids": sorted(supporting_event_ids),
        }

    def _select(
        self,
        query: str,
        init_bindings: dict[str, URIRef] | None = None,
    ) -> list[dict[str, str]]:
        result = self._combined().query(query, initBindings=init_bindings or {})
        rows: list[dict[str, str]] = []
        for row in result:
            item: dict[str, str] = {}
            for variable, value in row.asdict().items():
                item[str(variable)] = str(value)
            rows.append(item)
        return rows

    def sparql(self, query: str) -> dict[str, Any]:
        normalized = query.lstrip().upper()
        if not (normalized.startswith("SELECT") or normalized.startswith("ASK") or normalized.startswith("PREFIX")):
            raise ValueError("Prototype SPARQL endpoint supports read-only SELECT/ASK queries.")
        result = self._combined().query(query)
        if str(result.type).upper() == "ASK":
            return {"type": "ASK", "boolean": bool(result.askAnswer)}
        rows = []
        for row in result:
            rows.append({str(k): str(v) for k, v in row.asdict().items()})
        return {
            "type": "SELECT",
            "variables": [str(v) for v in result.vars],
            "rows": rows,
        }

    def serialize_turtle(self, include_ontology: bool = True) -> str:
        graph = self._combined() if include_ontology else self.data
        serialized = graph.serialize(format="turtle")
        return serialized.decode("utf-8") if isinstance(serialized, bytes) else serialized
