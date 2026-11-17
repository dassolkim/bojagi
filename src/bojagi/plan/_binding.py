"""Binding: the per-dataset half of a runnable plan. Structure -> columns (T0, deterministic), dataset ->
meaning (SemanticResolver chain). A BoundPlan can only be built here, and only if both halves are complete."""

from enum import StrEnum
from typing import Literal

from pydantic import Field

from bojagi._types import ConceptId, Frozen, SlotName, digest
from bojagi.plan._ir import ColumnSlot, Plan
from bojagi.structure import ColumnProfile, Structure


class Trust(StrEnum):
    CURATED = "curated"  # human or pack registry
    INFERRED = (
        "inferred"  # LLM or heuristic from catalog text. Never counts as curated in readiness
    )


class SemanticBinding(Frozen):
    """What a column MEANS. TDC's `Y` is an hERG blocker label in one file and a logS value in another; no
    amount of structure analysis can tell, so this is a first-class object with provenance, not a comment."""

    concept: ConceptId
    endpoint: str  # key into the pack's endpoint registry
    target: str | None = (
        None  # biological target id (CHEMBL240), if the endpoint is target-specific
    )
    unit: str | None = None
    value_kind: Literal["continuous", "binary", "categorical"] = "continuous"
    transform: Literal["none", "log10", "neglog10"] = "none"
    trust: Trust
    evidence: tuple[str, ...] = ()  # "tdc.registry:herg", "catalog:description"


class Mismatch(Frozen):
    slot: SlotName
    reason: str


class SlotAssignment(Frozen):
    columns: dict[SlotName, str]  # slot -> concrete column name in this table


class Binding(Frozen):
    columns: dict[SlotName, str]
    semantics: dict[SlotName, SemanticBinding] = Field(default_factory=dict)


class UnboundSlots(Exception):
    def __init__(self, slots: list[SlotName]) -> None:
        super().__init__(f"semantics missing for slots: {slots}")
        self.slots = slots


class BoundPlan(Frozen):
    """The only thing the executor accepts. `hash` keys idempotent builds."""

    plan: Plan
    binding: Binding

    @property
    def hash(self) -> str:
        return digest({"plan": self.plan.hash, "binding": self.binding.model_dump(mode="json")})


def _score(slot: ColumnSlot, col: ColumnProfile, ordered: bool) -> float | None:
    """None = impossible. Higher = better. Names are evidence, never identity (except name_required)."""
    if col.kind not in slot.kinds and col.storage not in slot.kinds:
        return None
    named = col.name.lower() in slot.names
    if slot.name_required and not named:
        return None
    # a more specific kind match beats a generic storage match; a name hit breaks ties only
    return (2.0 if col.kind in slot.kinds else 1.0) + (0.5 if named else 0.0)


def match_slots(plan: Plan, structure: Structure) -> SlotAssignment | Mismatch:
    """Deterministic and never guesses. Slots are filled most-specific-kind first; names are evidence that
    raises a candidate's score. A tie for a slot is a Mismatch, not a coin flip: that refusal is what makes
    cache hits safe, because a wrong-but-plausible binding turns into a cache miss and a planner call."""
    taken: set[int] = set()
    out: dict[SlotName, str] = {}
    for slot in sorted(
        plan.requires, key=lambda s: (s.optional, s.kinds == ("numeric",), s.kinds == ("text",))
    ):
        scored = [
            (sc, c)
            for c in structure.columns
            if c.position not in taken
            if (sc := _score(slot, c, structure.ordered)) is not None
        ]
        if not scored:
            if slot.optional:
                continue
            return Mismatch(slot=slot.name, reason=f"no column of kind {slot.kinds}")
        best = max(sc for sc, _ in scored)
        tied = [c for sc, c in scored if sc == best]
        if len(tied) > 1:
            return Mismatch(slot=slot.name, reason=f"ambiguous: {[c.name for c in tied]}")
        taken.add(tied[0].position)
        out[slot.name] = tied[0].name
    return SlotAssignment(columns=out)


def bind(
    plan: Plan, assignment: SlotAssignment, semantics: dict[SlotName, SemanticBinding]
) -> BoundPlan:
    missing = [
        s.name
        for s in plan.requires
        if s.needs_semantics and s.name in assignment.columns and s.name not in semantics
    ]
    if missing:
        raise UnboundSlots(missing)
    return BoundPlan(plan=plan, binding=Binding(columns=assignment.columns, semantics=semantics))
