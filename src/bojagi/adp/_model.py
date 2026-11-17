"""The Agent-ready Data Product: one immutable directory = manifest.json + tables/*.parquet.

Everything in the manifest is DERIVED in `publish` from the bound plan, the executor's report and the output
statistics. Nothing is typed in by hand, and the manifest is the only thing the serve side reads.
"""

from enum import IntEnum, StrEnum

from bojagi._types import BuildId, ConceptId, DatasetId, Frozen, PlanHash, SlotName, TargetRef
from bojagi.formats import TableRef
from bojagi.plan import (
    Binding,
    ExampleQuery,
    InvariantReport,
    Origin,
    Plan,
    SemanticBinding,
    Unconverted,
    ValueChange,
)
from bojagi.sources import AccessClass, AiUse, License
from bojagi.structure import Finding


class ARL(IntEnum):
    """AI-Ready Level (PLAN §4). Cumulative: level N means no gate up to N failed and each level up to N has a gate that passed."""

    L0_READABLE = 0
    L1_TYPED = 1  # typed parquet + dictionary + provenance
    L2_CONFORMED = 2  # invariants pass, bound to a conformed target, all value columns have concept + unit/kind
    L3_TRUSTED = 3  # semantics curated, license + access class known, example queries execute
    L4_VALIDATED = (
        4  # agent acceptance scenarios passed (attached by an eval run, never by publish)
    )


class Lineage(Frozen):
    source_slot: SlotName
    source_column: str  # concrete column in the source table, from the binding


class ColumnEntry(Frozen):
    name: str
    dtype: str
    nullable: bool
    concept: ConceptId | None = None
    unit: str | None = None
    description: str = ""
    evidence: bool = False
    null_rate: float
    n_distinct: int
    min: float | None = None
    max: float | None = None
    top_values: tuple[
        tuple[str, int], ...
    ] = ()  # lets an agent link words to values without scanning
    lineage: tuple[Lineage, ...] = ()
    changed: ValueChange | None = (
        None  # value accounting of the rule that made this column (None: no change)
    )


class TableEntry(Frozen):
    name: str
    path: str
    rows: int
    rows_in: int
    dropped_by_filter: int = 0  # input rows removed by the plan's filters (counted, never silent)
    dropped_by_dedupe: int = 0
    filter_drops: tuple[
        tuple[str, int], ...
    ] = ()  # (filter rule, rows failing it); overlaps are possible
    sha256: str
    conforms_to: TargetRef | None
    primary_key: tuple[str, ...]
    merge: str = "append"
    doc: str = ""
    caveats: tuple[str, ...] = ()
    columns: tuple[ColumnEntry, ...]
    examples: tuple[ExampleQuery, ...] = ()
    examples_verified: bool = (
        False  # publish ran every example on the staged tables; a failure aborts the build
    )


class GateStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_APPLICABLE = "not_applicable"  # nothing to check (no value columns, no examples): never evidence for a level


class GateResult(Frozen):
    level: ARL
    name: str
    status: GateStatus
    detail: str = ""


class Readiness(Frozen):
    level: ARL
    gates: tuple[GateResult, ...]
    open_items: tuple[str, ...]  # what to do to reach the next level; shown to agents and operators


class Evaluation(Frozen):
    """An agent evaluation attached to one build after publish (the L4 evidence). Written by the eval harness as
    `evaluation.json` beside the manifest; `open_adp` reads it when its build_id matches, so a rebuild starts
    again without it. `questions` are the scenario questions that concern this dataset, `runs` their repeats."""

    build_id: BuildId
    dataset_id: DatasetId
    model: str
    condition: str
    ran_at: str
    run_file: str
    questions: int
    runs: int
    passed: int

    @property
    def pass_rate(self) -> float:
        return self.passed / self.runs if self.runs else 0.0


class ResourceRef(Frozen):
    """One source file (or one table inside it) and how it was read. `rows` are physical rows, in the order the
    resources were concatenated, so a global `_src_row` maps to exactly one (resource, local row)."""

    ref: TableRef
    rows: int


class Provenance(Frozen):
    resources: tuple[ResourceRef, ...]
    plan_hash: PlanHash
    plan: Plan  # the whole template: the manifest is self-contained, so serve never needs plans/
    plan_origin: Origin
    binding: Binding
    engine: str
    verification: InvariantReport
    unconverted: tuple[
        Unconverted, ...
    ] = ()  # value/unit pairs the engine could not convert, with counts
    built_at: str  # the only non-deterministic field; excluded from BuildId


class AccessPolicy(Frozen):
    access_class: AccessClass
    license: License
    contains_pii: bool = False

    @property
    def training_export_allowed(self) -> bool:
        return self.license.ai_use is AiUse.ALLOWED


class Adp(Frozen):
    build_id: BuildId
    dataset_id: DatasetId
    title: str
    description: str = ""
    keywords: tuple[str, ...] = ()
    identifiers: tuple[
        str, ...
    ] = ()  # DOI and other persistent ids: what an agent cites for the dataset
    landing_page: str | None = None
    source_id: str
    tables: tuple[TableEntry, ...]
    semantics: dict[SlotName, SemanticBinding]
    access: AccessPolicy
    provenance: Provenance
    findings: tuple[
        Finding, ...
    ] = ()  # suspect source values found before the merge (structure.scan)
    readiness: Readiness  # == assess(self minus readiness); Catalog re-derives on load and refuses a mismatch
    evaluation: Evaluation | None = (
        None  # attached after publish from evaluation.json, never in manifest.json
    )
