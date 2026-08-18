# Trusted Semantic Edge Agent Prototype

A small, runnable research prototype combining:

1. **Edge computing** — distributed edge nodes validate, normalize, and summarize local observations.
2. **Blockchain-style provenance** — each processed source record is committed to a tamper-evident hash chain.
3. **Ontology + knowledge graph integration** — heterogeneous identifiers and schemas are mapped into a shared RDF/OWL model.
4. **Agentic AI** — an inspectable coordinator resolves entities, queries semantic relations, checks provenance, and composes an evidence-aware answer.

The prototype is intentionally lightweight. It demonstrates the architecture without requiring Ethereum/Hyperledger, Neo4j/GraphDB, or an external LLM.

## Architecture

```mermaid
flowchart LR
    S1[Local System A] --> E1[Edge Node A]
    S2[Local System B] --> E2[Edge Node B]
    S3[Sensor / Device] --> E3[Edge Node C]

    E1 --> API[FastAPI Integration Service]
    E2 --> API
    E3 --> API

    API --> MAP[Semantic Mapper + Entity Resolver]
    API --> BC[(Tamper-evident Ledger)]
    MAP --> KG[(RDF/OWL Knowledge Graph)]

    O[Shared Ontology] --> KG

    KG --> AG[Agentic Coordinator]
    BC --> AG
    AG --> U[User / Decision-support App]
```

## Why ontology/KG instead of a generic graph?

A property graph can connect nodes, but this prototype also represents the **meaning and hierarchy** of concepts. For example:

```text
ResponseTeam  rdfs:subClassOf  Organization
Organization  rdfs:subClassOf  Agent
Agent         rdfs:subClassOf  Entity

deployedTo   rdfs:subPropertyOf locatedIn
```

Different source systems can therefore describe the same real-world entity with different identifiers:

```text
team-alpha       ┐
TEAM_ALPHA       ├── entity resolution ──> res:entity-team-alpha
ALPHA            ┘

sector-north     ┐
North-1          ├── entity resolution ──> res:entity-sector-north
N01              ┘
```

The knowledge graph stores the canonical entity once while preserving the original aliases.

## Provenance model

The full source observation stays off-chain. The ledger commits its hash and source record, while the KG stores semantic assertions linked to the observation that supports them.

```text
res:entity-team-alpha
       |
       | tko:deployedTo
       v
res:entity-sector-north
       ^
       |
  relation assertion
       |
       +---- tko:supportedBy ----> res:event-evt-002
                                      |
                                      +-- payloadHash
                                      +-- blockHash
                                      +-- producedBy
```

The relation itself is represented directly for normal querying and also reified as an RDF statement so its evidence can be traced to a particular observation and ledger block.

## Project structure

```text
edge-blockchain-kg-agent/
├── app/
│   ├── agents/
│   │   └── coordinator.py       # agent plan/tool/verify/answer loop
│   ├── knowledge_graph/
│   │   ├── mapper.py            # source vocabulary -> ontology mapping
│   │   ├── resolver.py          # aliases -> canonical entity IDs
│   │   └── store.py             # RDFLib store, SPARQL, semantic queries
│   ├── blockchain.py            # persistent tamper-evident hash chain
│   ├── edge.py                  # simulated edge preprocessing
│   ├── main.py                  # FastAPI application
│   └── models.py                # shared API/data models
├── ontology/
│   ├── situational_awareness.ttl # compact RDF/OWL ontology
│   └── mappings.json             # schema + entity alignment mappings
├── sample_data/
│   └── events.json               # heterogeneous demo observations
├── examples/
│   └── queries.md                # SPARQL examples
├── scripts/
│   └── simulate_edges.py
├── tests/
│   └── test_core.py
├── .github/workflows/test.yml
├── Dockerfile
├── requirements.txt
├── pyproject.toml
└── README.md
```

## Technology choices

- **FastAPI** — small HTTP/API layer.
- **RDFLib** — RDF triples, Turtle serialization, namespaces, and local SPARQL 1.1 queries.
- **RDF/OWL/RDFS** — shared semantics and class/property hierarchies.
- **Local hash-chain ledger** — minimal stand-in for a permissioned blockchain.
- **Rule-based agent coordinator** — runs immediately with no API key; replaceable by an LLM planner later.

## Quick start

Python 3.10+ is recommended.

```bash
python -m venv .venv

# Linux/macOS
source .venv/bin/activate

# Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open:

- `http://127.0.0.1:8000/` — project landing page
- `http://127.0.0.1:8000/docs` — interactive API documentation

## Docker

```bash
docker build -t trusted-semantic-edge-agent .
docker run --rm -p 8000:8000 trusted-semantic-edge-agent
```

## 1. Load heterogeneous demo data

```bash
curl -X POST http://127.0.0.1:8000/demo/load
```

The demo deliberately contains identifiers from different source systems. For example, `team-alpha` and `TEAM_ALPHA` resolve to the same canonical KG entity, while `North-1`, `N01`, and `sector-north` resolve to one location.

You can alternatively simulate each edge node as a separate client:

```bash
python scripts/simulate_edges.py
```

## 2. Inspect the ontology

```bash
curl http://127.0.0.1:8000/ontology/summary
```

The ontology is intentionally small and readable. Open `ontology/situational_awareness.ttl` to modify the classes, properties, domains, ranges, and hierarchies.

## 3. Inspect the integrated knowledge graph

```bash
curl http://127.0.0.1:8000/kg/summary
```

Resolve an entity and inspect its semantic types, aliases, relations, and supporting observations:

```bash
curl http://127.0.0.1:8000/kg/entity/TEAM_ALPHA
```

Export the combined ontology + instance graph as Turtle:

```bash
curl http://127.0.0.1:8000/kg/turtle
```

Use `?include_ontology=false` to export instance data only.

## 4. Run SPARQL

```bash
curl -X POST http://127.0.0.1:8000/kg/sparql \
  -H "Content-Type: application/json" \
  -d '{
    "query": "PREFIX tko: <https://example.org/trusted-kg/ontology#> SELECT ?id WHERE { ?e tko:canonicalId ?id . FILTER(?id = \\"team-alpha\\") }"
  }'
```

More examples are in `examples/queries.md`.

## 5. Verify provenance

Verify the entire ledger:

```bash
curl http://127.0.0.1:8000/ledger/verify
```

Verify that a specific observation still matches the payload hash committed in its block:

```bash
curl http://127.0.0.1:8000/ledger/event/evt-002/verify
```

If a committed event is altered in `data/blockchain.json`, chain verification or payload verification will fail.

## 6. Ask the agent

```bash
curl -X POST http://127.0.0.1:8000/agent/query \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is related to entity TEAM_ALPHA and can I trust the provenance?"
  }'
```

The response exposes four parts rather than hiding the reasoning workflow:

```text
question
   |
   v
plan
   |
   +--> KG summary / SPARQL-style semantic lookup
   +--> entity resolution
   +--> relation + supporting-observation lookup
   +--> ledger and payload-hash verification
   |
   v
answer + tool results + verification report
```

The default agent is deliberately **LLM-independent**. This keeps the repository runnable without keys and makes the tool/provenance architecture easy to inspect. A later version can replace `plan()` and `compose_answer()` with an LLM while keeping the same KG and blockchain tools.

## 7. Send your own edge event

```bash
curl -X POST http://127.0.0.1:8000/edge/edge-west-01/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "event_id": "evt-005",
    "event_type": "resource_status",
    "source": "warehouse-west",
    "entities": [
      {"id": "warehouse-west", "type": "Facility", "attributes": {"status": "open"}},
      {"id": "sector-west", "type": "Location", "attributes": {"name": "West Sector"}}
    ],
    "relations": [
      {"source": "warehouse-west", "target": "sector-west", "type": "LOCATED_IN"}
    ],
    "measurements": {"water_units": 240, "food_units": 180}
  }'
```

To add a new source vocabulary, edit `ontology/mappings.json`. To add new domain concepts or semantic constraints, edit the Turtle ontology.

## Data flow

For every incoming event:

1. **Edge processing** canonicalizes the JSON payload, computes its SHA-256 hash, and derives lightweight local features.
2. **Ledger commit** stores the processed source record in a hash-linked block.
3. **Entity resolution** maps source-specific identifiers to canonical IDs.
4. **Semantic mapping** maps source entity/relation types to ontology classes/properties.
5. **KG integration** creates RDF triples plus provenance-linked relation assertions.
6. **Lightweight RDFS reasoning** exposes superclass types and materializes super-property relations defined in the ontology.
7. **Agent tools** query the KG and verify supporting source records against the ledger.

## Prototype vs. production

| Prototype | Production direction |
|---|---|
| Python `EdgeProcessor` | IoT gateway, containerized edge service, on-device model |
| Local JSON hash chain | Hyperledger Fabric / Besu / permissioned DLT |
| RDFLib in-process graph | GraphDB, Apache Jena/Fuseki, Stardog, Neptune, RDF4J |
| JSON alias mapping | learned/entity-alignment service + curated identity registry |
| Small custom ontology | domain ontology + information-exchange model + governance |
| Lightweight RDFS traversal | standards-compliant reasoner / SHACL validation as needed |
| Rule-based coordinator | LLM/tool-calling agent with policy constraints |
| Single FastAPI service | authenticated microservices + event streaming |

## Research extensions

Possible next experiments include:

- **Ontology-aware entity alignment** using textual, hierarchical, and datatype similarity.
- **Schema mapping at the edge** so sensitive raw data never leaves the local node.
- **SHACL validation** to reject semantically invalid observations before KG insertion.
- **Permissioned blockchain identities** to distinguish trusted organizations and sign claims.
- **Temporal knowledge graphs** for changing operational state.
- **LLM + SPARQL agent** that generates/executes constrained semantic queries.
- **Role-aware decision support** in which the same KG evidence is ranked differently by mission or user role.
- **Provenance-aware evaluation** comparing agents that verify sources with agents that use KG facts without verification.

## Tests

```bash
pytest -q
```

The test suite covers:

- edge -> ledger -> RDF KG integration;
- RDFS superclass inference;
- cross-system entity resolution (`TEAM_ALPHA` -> `team-alpha`);
- SPARQL querying;
- relation-level provenance;
- ledger payload-hash verification;
- the agent's KG + provenance workflow.

## Scope and limitations

This is an educational/research prototype, not a production security system.

The ledger is **tamper-evident**, not decentralized: it has no peer-to-peer consensus, validator identities, mining, or Byzantine fault tolerance. The RDF graph runs in memory and is serialized locally. Entity mappings are configured manually. The reasoning layer implements only the small RDFS behaviors needed for the demo, not full OWL DL reasoning.

## Put it on GitHub

Create an empty GitHub repository, then run from this directory:

```bash
git init
git add .
git commit -m "Initial trusted semantic edge agent prototype"
git branch -M main
git remote add origin YOUR_GITHUB_REPOSITORY_URL
git push -u origin main
```

The included GitHub Actions workflow runs `pytest` on pushes and pull requests.

## License

MIT. See `LICENSE`.
