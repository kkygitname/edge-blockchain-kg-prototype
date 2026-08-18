from __future__ import annotations

import re
from typing import Any

from ..blockchain import LocalBlockchain
from ..knowledge_graph.store import KnowledgeGraphStore


class AgenticCoordinator:
    """Inspectable agent loop: plan -> semantic tools -> provenance tools -> answer."""

    def __init__(self, kg: KnowledgeGraphStore, ledger: LocalBlockchain):
        self.kg = kg
        self.ledger = ledger

    def plan(self, question: str) -> list[str]:
        q = question.lower()
        steps = ["inspect knowledge graph summary"]
        if "recent" in q or "latest" in q or "event" in q:
            steps.append("query recent observations with SPARQL")
        if any(word in q for word in ("related", "connected", "entity", "team", "asset", "location")):
            steps.append("resolve entity and inspect semantic relations")
        if any(word in q for word in ("verify", "block", "provenance", "trust", "source")):
            steps.append("verify supporting ledger records")
        steps.append("cross-check semantic evidence and compose answer")
        return steps

    @staticmethod
    def _extract_entity(question: str) -> str | None:
        quoted = re.search(r"['\"]([^'\"]+)['\"]", question)
        if quoted:
            return quoted.group(1)
        token = re.search(
            r"(?:entity|asset|location|team|unit)\s+([A-Za-z0-9_-]+)",
            question,
            re.I,
        )
        return token.group(1) if token else None

    def run(self, question: str) -> dict[str, Any]:
        plan = self.plan(question)
        results: dict[str, Any] = {"kg_summary": self.kg.summary()}

        if "query recent observations with SPARQL" in plan:
            results["recent_observations"] = self.kg.recent_events(limit=5)

        entity_description: dict[str, Any] | None = None
        if "resolve entity and inspect semantic relations" in plan:
            entity = self._extract_entity(question)
            entity_description = (
                self.kg.describe_entity(entity)
                if entity
                else {"found": False, "reason": "No entity identifier detected."}
            )
            results["entity"] = entity_description

        chain_valid, issues = self.ledger.verify_chain()
        verification: dict[str, Any] = {
            "ledger_valid": chain_valid,
            "issues": issues,
            "blocks": len(self.ledger.chain),
            "supporting_records": [],
        }

        if entity_description and entity_description.get("found"):
            for event_id in entity_description.get("supporting_event_ids", []):
                verification["supporting_records"].append(
                    self.ledger.verify_event_record(event_id)
                )

        answer = self.compose_answer(results, verification)
        return {
            "answer": answer,
            "plan": plan,
            "tool_results": results,
            "verification": verification,
        }

    @staticmethod
    def compose_answer(results: dict[str, Any], verification: dict[str, Any]) -> str:
        summary = results["kg_summary"]
        parts = [
            "I inspected a semantic knowledge graph with "
            f"{summary['entities']} canonical entities, {summary['observations']} observations, "
            f"and {summary['data_triples']} instance triples."
        ]

        recent = results.get("recent_observations")
        if recent:
            labels = [f"{row['eventId']} ({row['eventType']})" for row in recent]
            parts.append("Recent observations: " + ", ".join(labels) + ".")

        entity = results.get("entity")
        if entity:
            if entity.get("found"):
                alias_text = ", ".join(entity.get("aliases", [])) or entity["canonical_id"]
                types = ", ".join(entity.get("semantic_types", []))
                parts.append(
                    f"The requested identifier resolves to canonical entity "
                    f"'{entity['canonical_id']}' (aliases: {alias_text})."
                )
                if types:
                    parts.append(f"Its ontology types include {types}.")
                connections = entity.get("connections", [])
                if connections:
                    rendered = [
                        f"{c['direction']}:{c['predicate']}:{c['other_entity']} "
                        f"[evidence {c['event_id']}]"
                        for c in connections[:8]
                    ]
                    parts.append("Semantic relations: " + ", ".join(rendered) + ".")
                else:
                    parts.append("No provenance-linked semantic relation was found for that entity.")
            else:
                parts.append("I could not resolve the requested entity in the knowledge graph.")

        record_checks = verification.get("supporting_records", [])
        if verification["ledger_valid"]:
            parts.append(
                f"The provenance ledger is internally consistent across {verification['blocks']} blocks."
            )
        else:
            parts.append("Ledger verification failed: " + "; ".join(verification["issues"]))

        if record_checks:
            valid_records = [
                check
                for check in record_checks
                if check.get("found") and check.get("payload_hash_matches")
            ]
            parts.append(
                f"{len(valid_records)}/{len(record_checks)} supporting event payloads match "
                "their committed ledger hashes."
            )

        parts.append(
            "This prototype keeps semantic assertions off-chain and uses the ledger to verify "
            "their source records; a production deployment would add identities, consensus, "
            "access control, and a persistent RDF store."
        )
        return " ".join(parts)
