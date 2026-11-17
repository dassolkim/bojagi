"""What a domain contributes. The core knows nothing about chemistry, climate, or Korean public data; a pack
supplies: sources, column recognizers, vocabulary functions and units, conformed target schemas, recipes
(structure -> Plan), semantic resolvers (dataset -> meaning), and acceptance scenarios."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import Field

from bojagi._types import ConceptId, Frozen, SlotName, TargetRef, digest
from bojagi.plan import (
    ColumnSlot,
    DType,
    ExampleQuery,
    Expr,
    FnSpec,
    Invariant,
    Lit,
    OutCol,
    Plan,
    Sem,
    SemanticBinding,
    TableSpec,
    UnitTable,
    Vocabulary,
)
from bojagi.sources import DatasetCard, Source
from bojagi.structure import ColumnProfile, Recognizer, Structure


class Endpoint(Frozen):
    id: str
    label: str
    kind: str  # "continuous" | "binary" | "categorical"
    canonical_unit: str | None = None
    aliases: tuple[str, ...] = ()  # "hERG inhibition", "KCNH2 block": glossary text for search


class TargetColumn(Frozen):
    name: str
    dtype: DType
    nullable: bool
    concept: ConceptId | None = None
    unit: str | None = (
        None  # fixed unit of the column (value_nM -> nM); per-row units live in a column
    )
    description: str
    evidence: bool = False


class TargetSchema(Frozen):
    """A conformed table every source of this kind lands in. Cross-source questions are answered here."""

    ref: TargetRef
    table: str  # name inside an ADP and, unqualified, in the Catalog's conformed view
    doc: str
    columns: tuple[TargetColumn, ...]
    primary_key: tuple[str, ...]
    merge: Literal[
        "append", "dedupe"
    ]  # "append" (measurements) | "dedupe" (entities keyed by primary_key)
    invariants: tuple[Invariant, ...]
    caveats: tuple[str, ...] = ()
    examples: tuple[ExampleQuery, ...] = ()

    def spec(
        self,
        exprs: Mapping[str, Expr],
        *,
        filters: Sequence[Expr] = (),
        distinct_on: Sequence[str] = (),
        extra_invariants: Sequence[Invariant] = (),
        extra_examples: Sequence[ExampleQuery] = (),
        extra_caveats: Sequence[str] = (),
        units: Mapping[str, Lit | Sem] | None = None,
    ) -> TableSpec:
        """The only way a recipe (or LLM post-processor) builds a conformed TableSpec. It takes expressions
        only; dtype, concept, docs, invariants and caveats are copied from here, so the plan is self-contained
        yet cannot drift from the target. Missing or extra columns raise."""
        missing = {c.name for c in self.columns} - set(exprs)
        extra = set(exprs) - {c.name for c in self.columns}
        if missing or extra:
            raise ValueError(f"{self.ref}: missing={sorted(missing)} extra={sorted(extra)}")
        cols = tuple(
            OutCol(
                name=c.name,
                expr=exprs[c.name],
                dtype=c.dtype,
                nullable=c.nullable,
                concept=c.concept,
                unit=(units or {}).get(c.name) or (Lit(value=c.unit) if c.unit else None),
                description=c.description,
                evidence=c.evidence,
            )
            for c in self.columns
        )
        return TableSpec(
            name=self.table,
            doc=self.doc,
            conforms_to=self.ref,
            filters=tuple(filters),
            distinct_on=tuple(distinct_on),
            primary_key=self.primary_key,
            merge=self.merge,
            columns=cols,
            invariants=(*self.invariants, *extra_invariants),
            examples=(*self.examples, *extra_examples),
            caveats=(*self.caveats, *extra_caveats),
        )


class Recipe(Protocol):
    """Deterministic structure -> Plan knowledge. A rule-based planner is a list of these; an LLM planner is
    asked to produce the same Plan type when no recipe matches."""

    id: str

    def propose(self, card: DatasetCard, structure: Structure) -> Plan | None: ...


class SemanticRequest(Frozen):
    card: DatasetCard
    slots: tuple[ColumnSlot, ...]  # the needs_semantics slots of the chosen plan
    columns: dict[SlotName, str]  # their concrete column names in this dataset
    stats: dict[SlotName, ColumnProfile] = Field(
        default_factory=dict
    )  # D1 facts about those columns (range, nulls, frequent values)


class SemanticResolver(Protocol):
    id: str

    def resolve(self, req: SemanticRequest) -> dict[SlotName, SemanticBinding]:
        """Partial answers are fine; the next resolver in the chain gets the rest. Return nothing, never a guess."""
        ...


@dataclass(frozen=True)
class Scenario:
    """An agent acceptance task (research/10 §4). Feeds ARL L4 once an evaluation run attaches results."""

    id: str
    question: str
    expected_sql: str


@dataclass(frozen=True)
class DomainPack:
    name: str
    version: str
    sources: tuple[Source, ...]
    recognizers: tuple[Recognizer, ...]
    fns: tuple[FnSpec, ...]
    units: UnitTable
    endpoints: tuple[Endpoint, ...]
    targets: tuple[TargetSchema, ...]
    null_markers: tuple[str, ...]
    recipes: tuple[Recipe, ...]
    resolvers: tuple[SemanticResolver, ...]
    scenarios: tuple[Scenario, ...] = ()
    join_concepts: tuple[
        ConceptId, ...
    ] = ()  # concepts other sources join on: a partly NULL column goes to attention
    agent_guidance: str = (
        ""  # domain sentences for an agent reading the ADPs (served with the tool instructions)
    )
    target_glossary: dict[str, tuple[str, ...]] = field(
        default_factory=dict
    )  # target id -> the names it goes by, for planners and resolvers

    def source(self, source_id: str) -> Source:
        if (found := next((s for s in self.sources if s.id == source_id), None)) is None:
            raise LookupError(
                f"unknown source {source_id!r} in pack {self.name}; available: {sorted(s.id for s in self.sources)}"
            )
        return found

    def content_digest(self) -> str:
        """Hash of what execution and publishing read from the pack besides the recipes (which the plan cache
        re-derives): units, null markers, targets, endpoints, function names. A change here must come with a version
        bump, or a build id stays the same while its output would differ; tests/test_pack_version.py enforces it."""
        return digest(
            {
                "units": [
                    dict(self.units.aliases),
                    dict(self.units.base),
                    dict(self.units.neg_log),
                ],
                "null_markers": list(self.null_markers),
                "targets": [t.model_dump(mode="json") for t in self.targets],
                "endpoints": [e.model_dump(mode="json") for e in self.endpoints],
                "fns": sorted(f.name for f in self.fns),
                "join_concepts": list(self.join_concepts),
            }
        )[:16]

    def vocabulary(self) -> Vocabulary:
        return Vocabulary.build(self.name, self.version, self.fns, self.units)
