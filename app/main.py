from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse

from .agents import AgenticCoordinator
from .blockchain import LocalBlockchain
from .edge import EdgeProcessor, ProcessedEvent
from .knowledge_graph import KnowledgeGraphStore
from .models import AgentQuery, AgentResponse, EdgeEvent, IngestReceipt, SparqlQuery

BASE_DIR = Path(__file__).resolve().parent.parent
LEDGER_PATH = Path(os.getenv("LEDGER_PATH", BASE_DIR / "data" / "blockchain.json"))
KG_PATH = Path(os.getenv("KG_PATH", BASE_DIR / "data" / "knowledge_graph.ttl"))
ONTOLOGY_PATH = Path(os.getenv("ONTOLOGY_PATH", BASE_DIR / "ontology" / "situational_awareness.ttl"))
MAPPINGS_PATH = Path(os.getenv("MAPPINGS_PATH", BASE_DIR / "ontology" / "mappings.json"))

app = FastAPI(
    title="Trusted Semantic Edge Agent Prototype",
    version="0.2.0",
    description=(
        "Edge computing + blockchain-style provenance + RDF/OWL knowledge graph "
        "+ inspectable agentic AI."
    ),
)

ledger = LocalBlockchain(LEDGER_PATH)
kg = KnowledgeGraphStore(ONTOLOGY_PATH, MAPPINGS_PATH, KG_PATH)


def rebuild_kg_from_ledger() -> None:
    """Replay committed source records to rebuild the off-chain semantic KG."""
    kg.reset()
    for block in ledger.chain[1:]:
        data = block.get("data", {})
        event_data = data.get("event")
        if not event_data:
            continue
        try:
            event = EdgeEvent.model_validate(event_data)
            processed = ProcessedEvent(
                edge_node=data.get("edge_node", "unknown-edge"),
                event=event,
                payload_hash=data.get("payload_hash", ""),
                edge_features=data.get("edge_features", {}),
            )
            kg.integrate(processed, block.get("hash", ""))
        except Exception:
            # Invalid/tampered records remain visible through ledger verification,
            # but are not trusted enough to rebuild into the semantic layer.
            continue


rebuild_kg_from_ledger()
agent = AgenticCoordinator(kg, ledger)


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return """
    <!doctype html>
    <html>
      <head><title>Trusted Semantic Edge Agent</title></head>
      <body style="font-family: sans-serif; max-width: 920px; margin: 40px auto; line-height: 1.5">
        <h1>Edge + Blockchain + Ontology/KG + Agentic AI</h1>
        <p>A compact research prototype for semantic integration with verifiable provenance.</p>
        <ol>
          <li>Load sample data: <code>POST /demo/load</code></li>
          <li>Inspect KG: <code>GET /kg/summary</code></li>
          <li>Inspect ontology: <code>GET /ontology/summary</code></li>
          <li>Run SPARQL: <code>POST /kg/sparql</code></li>
          <li>Verify ledger: <code>GET /ledger/verify</code></li>
          <li>Ask agent: <code>POST /agent/query</code></li>
        </ol>
        <p>Open <a href="/docs">/docs</a> for the interactive FastAPI API.</p>
      </body>
    </html>
    """


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "knowledge_graph": kg.summary(),
        "ledger_blocks": len(ledger.chain),
    }


@app.post("/edge/{node_id}/ingest", response_model=IngestReceipt)
def ingest(node_id: str, event: EdgeEvent) -> IngestReceipt:
    if ledger.find_event(event.event_id):
        raise HTTPException(status_code=409, detail="event_id already exists in ledger")

    processed = EdgeProcessor(node_id).process(event)
    block = ledger.add_record(processed.as_record())
    stats = kg.integrate(processed, block["hash"])
    return IngestReceipt(
        status="accepted",
        edge_node=node_id,
        event_id=event.event_id,
        payload_hash=processed.payload_hash,
        block_index=block["index"],
        block_hash=block["hash"],
        kg_triples=stats["triples"],
        kg_entities=stats["entities"],
        kg_observations=stats["observations"],
    )


@app.get("/ledger")
def get_ledger() -> list[dict]:
    return ledger.public_view()


@app.get("/ledger/verify")
def verify_ledger() -> dict:
    valid, issues = ledger.verify_chain()
    return {"valid": valid, "issues": issues, "blocks": len(ledger.chain)}


@app.get("/ledger/event/{event_id}/verify")
def verify_event(event_id: str) -> dict:
    result = ledger.verify_event_record(event_id)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail="event not found")
    return result


@app.get("/ontology/summary")
def ontology_summary() -> dict:
    return kg.ontology_summary()


@app.get("/kg/summary")
def kg_summary() -> dict:
    return kg.summary()


@app.get("/kg/entity/{entity_id}")
def kg_entity(entity_id: str) -> dict:
    result = kg.describe_entity(entity_id)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail=result)
    return result


@app.get("/kg/turtle", response_class=PlainTextResponse)
def kg_turtle(include_ontology: bool = True) -> PlainTextResponse:
    return PlainTextResponse(
        kg.serialize_turtle(include_ontology=include_ontology),
        media_type="text/turtle",
    )


@app.post("/kg/sparql")
def kg_sparql(payload: SparqlQuery) -> dict:
    try:
        return kg.sparql(payload.query)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/agent/query", response_model=AgentResponse)
def query_agent(query: AgentQuery) -> AgentResponse:
    return AgentResponse(**agent.run(query.question))


@app.post("/demo/load")
def load_demo() -> dict:
    sample_file = BASE_DIR / "sample_data" / "events.json"
    events = json.loads(sample_file.read_text(encoding="utf-8"))
    loaded = []
    skipped = []
    for item in events:
        event = EdgeEvent.model_validate(item["event"])
        if ledger.find_event(event.event_id):
            skipped.append(event.event_id)
            continue
        processed = EdgeProcessor(item["edge_node"]).process(event)
        block = ledger.add_record(processed.as_record())
        kg.integrate(processed, block["hash"])
        loaded.append(event.event_id)
    return {
        "loaded": loaded,
        "skipped_existing": skipped,
        "knowledge_graph": kg.summary(),
        "ledger_blocks": len(ledger.chain),
    }
