from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class LocalBlockchain:
    """A minimal persistent hash-chain ledger for provenance demonstrations.

    This is intentionally not a decentralized blockchain. It provides a stable
    interface for committing hashes and verifying tamper evidence, which can
    later be replaced by a permissioned ledger such as Hyperledger Fabric.
    """

    def __init__(self, path: str | Path = "data/blockchain.json"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.chain: list[dict[str, Any]] = self._load_or_create()

    @staticmethod
    def _hash_block(block_without_hash: dict[str, Any]) -> str:
        payload = json.dumps(
            block_without_hash, sort_keys=True, separators=(",", ":"), default=str
        ).encode()
        return hashlib.sha256(payload).hexdigest()

    @staticmethod
    def _hash_event_payload(event: dict[str, Any]) -> str:
        payload = json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(payload).hexdigest()

    def _genesis_block(self) -> dict[str, Any]:
        body = {
            "index": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "previous_hash": "0" * 64,
            "data": {"type": "genesis", "message": "prototype ledger initialized"},
        }
        return {**body, "hash": self._hash_block(body)}

    def _load_or_create(self) -> list[dict[str, Any]]:
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, list) and loaded:
                    return loaded
            except (json.JSONDecodeError, OSError):
                pass
        chain = [self._genesis_block()]
        self._save(chain)
        return chain

    def _save(self, chain: list[dict[str, Any]] | None = None) -> None:
        target = chain if chain is not None else self.chain
        self.path.write_text(json.dumps(target, indent=2), encoding="utf-8")

    def add_record(self, data: dict[str, Any]) -> dict[str, Any]:
        previous = self.chain[-1]
        body = {
            "index": len(self.chain),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "previous_hash": previous["hash"],
            "data": data,
        }
        block = {**body, "hash": self._hash_block(body)}
        self.chain.append(block)
        self._save()
        return block

    def verify_chain(self) -> tuple[bool, list[str]]:
        issues: list[str] = []
        for i, block in enumerate(self.chain):
            body = {k: v for k, v in block.items() if k != "hash"}
            expected = self._hash_block(body)
            if block.get("hash") != expected:
                issues.append(f"block {i}: hash mismatch")
            if i > 0 and block.get("previous_hash") != self.chain[i - 1].get("hash"):
                issues.append(f"block {i}: previous_hash mismatch")
        return not issues, issues

    def find_event(self, event_id: str) -> dict[str, Any] | None:
        for block in reversed(self.chain[1:]):
            if block.get("data", {}).get("event", {}).get("event_id") == event_id:
                return block
        return None

    def verify_event_record(self, event_id: str) -> dict[str, Any]:
        """Cross-check an event payload against the payload hash committed on-chain."""
        block = self.find_event(event_id)
        if block is None:
            return {"event_id": event_id, "found": False, "payload_hash_matches": False}

        data = block.get("data", {})
        event = data.get("event")
        stored_payload_hash = data.get("payload_hash")
        if not isinstance(event, dict) or not isinstance(stored_payload_hash, str):
            return {
                "event_id": event_id,
                "found": True,
                "block_index": block.get("index"),
                "block_hash": block.get("hash"),
                "payload_hash_matches": False,
                "reason": "missing event payload or committed payload hash",
            }

        calculated = self._hash_event_payload(event)
        return {
            "event_id": event_id,
            "found": True,
            "block_index": block.get("index"),
            "block_hash": block.get("hash"),
            "stored_payload_hash": stored_payload_hash,
            "calculated_payload_hash": calculated,
            "payload_hash_matches": calculated == stored_payload_hash,
        }

    def public_view(self) -> list[dict[str, Any]]:
        return self.chain
