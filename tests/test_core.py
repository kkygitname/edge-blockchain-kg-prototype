from pathlib import Path

from app.agents import AgenticCoordinator
from app.blockchain import LocalBlockchain
from app.edge import EdgeProcessor
from app.knowledge_graph import KnowledgeGraphStore
from app.models import EdgeEvent, Entity, Relation

ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY = ROOT / "ontology" / "situational_awareness.ttl"
MAPPINGS = ROOT / "ontology" / "mappings.json"


def make_kg(tmp_path: Path) -> KnowledgeGraphStore:
    return KnowledgeGraphStore(ONTOLOGY, MAPPINGS, tmp_path / "kg.ttl")


def sample_event(event_id: str = "test-001") -> EdgeEvent:
    return EdgeEvent(
        event_id=event_id,
        event_type="status",
        source="sensor-x",
        entities=[
            Entity(id="asset-1", type="Asset", attributes={"status": "ready"}),
            Entity(id="zone-1", type="Location"),
        ],
        relations=[Relation(source="asset-1", target="zone-1", type="LOCATED_IN")],
        measurements={"value": 10},
    )


def commit(ledger: LocalBlockchain, kg: KnowledgeGraphStore, node: str, event: EdgeEvent):
    processed = EdgeProcessor(node).process(event)
    block = ledger.add_record(processed.as_record())
    stats = kg.integrate(processed, block["hash"])
    return block, stats


def test_end_to_end_semantic_integration(tmp_path: Path):
    ledger = LocalBlockchain(tmp_path / "chain.json")
    kg = make_kg(tmp_path)
    block, stats = commit(ledger, kg, "edge-test", sample_event())

    valid, issues = ledger.verify_chain()
    assert valid is True
    assert issues == []
    assert stats["entities"] == 2
    assert stats["observations"] == 1
    assert stats["triples"] > 20

    entity = kg.describe_entity("asset-1")
    assert entity["found"] is True
    assert "Asset" in entity["semantic_types"]
    assert "Entity" in entity["semantic_types"]  # inferred through rdfs:subClassOf
    assert entity["connections"][0]["predicate"] == "locatedIn"
    assert entity["connections"][0]["event_id"] == "test-001"

    record = ledger.verify_event_record("test-001")
    assert record["block_hash"] == block["hash"]
    assert record["payload_hash_matches"] is True


def test_entity_resolution_merges_cross_system_identifiers(tmp_path: Path):
    ledger = LocalBlockchain(tmp_path / "chain.json")
    kg = make_kg(tmp_path)

    first = EdgeEvent(
        event_id="evt-a",
        event_type="unit_status",
        source="ops-system",
        entities=[
            Entity(id="team-alpha", type="ResponseTeam"),
            Entity(id="sector-north", type="Location"),
        ],
        relations=[Relation(source="team-alpha", target="sector-north", type="DEPLOYED_TO")],
    )
    second = EdgeEvent(
        event_id="evt-b",
        event_type="external_unit_report",
        source="logistics-system",
        entities=[
            Entity(id="TEAM_ALPHA", type="OperationalUnit"),
            Entity(id="N01", type="Location"),
        ],
        relations=[Relation(source="TEAM_ALPHA", target="N01", type="LOCATED_IN")],
    )

    commit(ledger, kg, "edge-a", first)
    commit(ledger, kg, "edge-b", second)

    assert kg.summary()["entities"] == 2
    entity = kg.describe_entity("TEAM_ALPHA")
    assert entity["canonical_id"] == "team-alpha"
    assert set(entity["aliases"]) == {"TEAM_ALPHA", "team-alpha"}
    assert set(entity["supporting_event_ids"]) == {"evt-a", "evt-b"}
    assert "ResponseTeam" in entity["semantic_types"]
    assert "Organization" in entity["semantic_types"]


def test_sparql_and_agent_provenance(tmp_path: Path):
    ledger = LocalBlockchain(tmp_path / "chain.json")
    kg = make_kg(tmp_path)

    event = EdgeEvent(
        event_id="evt-agent",
        event_type="unit_status",
        source="ops-system",
        entities=[
            Entity(id="TEAM_ALPHA", type="OperationalUnit"),
            Entity(id="N01", type="Location"),
        ],
        relations=[Relation(source="TEAM_ALPHA", target="N01", type="LOCATED_IN")],
    )
    commit(ledger, kg, "edge-agent", event)

    sparql = kg.sparql(
        """
        PREFIX tko: <https://example.org/trusted-kg/ontology#>
        SELECT ?id WHERE {
          ?entity tko:canonicalId ?id .
          FILTER(?id = "team-alpha")
        }
        """
    )
    assert sparql["type"] == "SELECT"
    assert {row["id"] for row in sparql["rows"]} == {"team-alpha"}

    response = AgenticCoordinator(kg, ledger).run(
        "What is related to entity TEAM_ALPHA and can I trust the provenance?"
    )
    assert "team-alpha" in response["answer"]
    assert response["verification"]["ledger_valid"] is True
    assert response["verification"]["supporting_records"][0]["payload_hash_matches"] is True
