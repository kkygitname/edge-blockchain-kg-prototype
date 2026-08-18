from __future__ import annotations

import re
from typing import Any


def slugify(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9_-]+", "-", value)
    value = re.sub(r"-+", "-", value).strip("-")
    return value or "unknown"


class EntityResolver:
    """Maps heterogeneous local identifiers to canonical KG identifiers."""

    def __init__(self, mappings: dict[str, Any]):
        aliases = mappings.get("entity_aliases", {})
        self.aliases = {str(k): str(v) for k, v in aliases.items()}
        self.aliases_casefold = {str(k).casefold(): str(v) for k, v in aliases.items()}

    def resolve(self, local_id: str) -> str:
        if local_id in self.aliases:
            return slugify(self.aliases[local_id])
        folded = local_id.casefold()
        if folded in self.aliases_casefold:
            return slugify(self.aliases_casefold[folded])
        return slugify(local_id)
