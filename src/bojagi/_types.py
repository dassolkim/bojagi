"""Branded identifiers and the one canonical hash. Every content address in bojagi goes through `digest`."""

import hashlib
import json
from typing import NewType

from pydantic import BaseModel, ConfigDict

ContentHash = NewType("ContentHash", str)  # sha256 hex of raw bytes
StructureKey = NewType("StructureKey", str)  # coarse bucket of a table's shape (plan-cache index)
PlanHash = NewType("PlanHash", str)  # identity of a Plan template (excludes origin/provenance)
BuildId = NewType("BuildId", str)  # H(resource content, bound plan, engine); the idempotency key
DatasetId = NewType("DatasetId", str)  # "<source>/<slug>", stable across rebuilds
SlotName = NewType("SlotName", str)
KindId = NewType("KindId", str)  # "numeric", "text", "chem.smiles", ... (open set, recognizers add)
ConceptId = NewType("ConceptId", str)  # domain vocabulary id, e.g. "bio.endpoint"
TargetRef = NewType("TargetRef", str)  # conformed schema + version, e.g. "bio.measurement@1"


class Frozen(BaseModel):
    """Immutable, closed-world base. Unknown fields are errors, so LLM-authored JSON cannot smuggle keys."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def digest(obj: BaseModel | dict | list | str) -> str:
    """sha256 of canonical JSON. The only hashing recipe in the codebase."""
    payload = obj.model_dump(mode="json") if isinstance(obj, BaseModel) else obj
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
