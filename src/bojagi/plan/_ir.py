"""Plan IR: a typed, language-neutral, parameterized *table mapping*, not a program.

A Plan says: given an input table exposing these slots (typed holes), produce these output tables, whose
columns are closed-vocabulary expressions over slots, and which must satisfy these invariants. It holds no
column names of any particular file, so one Plan serves every dataset with the same structure. A Binding
(plan/_binding.py) supplies the file-specific column names and the dataset-specific meaning.

Why a mapping and not an operator DAG: column lineage, dictionary entries and examples are static facts
of the Plan, an LLM can emit it declaratively, and a second executor (Rust) implements a small expression set.
`Plan.model_json_schema()` is the exported schema (ADR-001 #5).
"""

from typing import Annotated, Literal

from pydantic import Field

from bojagi._types import ConceptId, Frozen, KindId, PlanHash, SlotName, TargetRef, digest

DType = Literal["text", "double", "bigint", "bool", "date", "timestamp"]
Scalar = str | int | float | bool | None


# ---- expressions: the only way a column gets its value -------------------------------------------------
class Col(Frozen):
    kind: Literal["col"] = "col"
    slot: SlotName


class Lit(Frozen):
    kind: Literal["lit"] = "lit"
    value: Scalar


class Sem(Frozen):
    """A field of the dataset's semantic binding for a slot, e.g. Sem(y, endpoint). Resolved at bind time."""

    kind: Literal["sem"] = "sem"
    slot: SlotName
    attr: Literal["endpoint", "target", "unit", "value_kind", "transform"]


class Ctx(Frozen):
    kind: Literal["ctx"] = "ctx"
    attr: Literal["source_id", "dataset_id", "resource_hash", "src_row"]


class Fn(Frozen):
    """Call into the Vocabulary (core + domain-pack functions). Names are checked by check_plan, not by the type."""

    kind: Literal["fn"] = "fn"
    name: str
    args: tuple["Expr", ...] = ()


Expr = Annotated[Col | Lit | Sem | Ctx | Fn, Field(discriminator="kind")]
Fn.model_rebuild()


# ---- invariants: data inside the plan, compiled to SQL by the executor ------------------------------------
class NotNull(Frozen):
    kind: Literal["not_null"] = "not_null"
    cols: tuple[str, ...]


class Unique(Frozen):
    kind: Literal["unique"] = "unique"
    cols: tuple[str, ...]


class InSet(Frozen):
    kind: Literal["in_set"] = "in_set"
    col: str
    values: tuple[str, ...]


class Range(Frozen):
    kind: Literal["range"] = "range"
    col: str
    lo: float | None = None
    hi: float | None = None


class RowCount(Frozen):
    kind: Literal["row_count"] = "row_count"
    rule: Literal[
        "preserved", "at_most_input"
    ]  # "preserved" is the default; filters must justify at_most_input


class LossFree(Frozen):
    """Every output value that came from a non-null input must be non-null: casts may not silently drop data."""

    kind: Literal["loss_free"] = "loss_free"
    cols: tuple[str, ...]


class RowsAccounted(Frozen):
    """Every physical input row is either in the output or counted as dropped by a filter or by distinct_on.
    The executor appends it to every output table; a plan cannot omit it."""

    kind: Literal["rows_accounted"] = "rows_accounted"


class LineageIntact(Frozen):
    """`_src_row` exists, is never null and is unique in the output, so every output row names its source row.
    The executor appends it to every output table; a plan cannot omit it."""

    kind: Literal["lineage_intact"] = "lineage_intact"


Invariant = Annotated[
    NotNull | Unique | InSet | Range | RowCount | LossFree | RowsAccounted | LineageIntact,
    Field(discriminator="kind"),
]


# ---- plan structure ---------------------------------------------------------------------------------------
class ColumnSlot(Frozen):
    name: SlotName
    kinds: tuple[KindId, ...]  # accepted column kinds, any-of ("numeric",) / ("chem.smiles",)
    names: tuple[str, ...] = ()  # lowercase aliases. Evidence for tie-breaks, unless name_required
    name_required: bool = False  # keyed schemas (ChEMBL JSON): the field name IS the structure
    optional: bool = False
    needs_semantics: bool = False  # a value column whose meaning is not in the data (TDC `Y`)


class ExampleQuery(Frozen):
    question: str
    sql: str  # executed at publish time against the staged tables: a stale example fails the build


class OutCol(Frozen):
    name: str
    expr: Expr
    dtype: DType
    nullable: bool = True
    concept: ConceptId | None = None
    unit: Lit | Sem | None = (
        None  # static unit of the column, if it has one; per-row units live in a column
    )
    description: str = ""
    evidence: bool = (
        False  # the value names the source assay/document: get_provenance returns it for citation
    )


class TableSpec(Frozen):
    name: str
    doc: str = ""
    conforms_to: TargetRef | None = None
    filters: tuple[Expr, ...] = ()  # AND-ed boolean expressions on the input
    distinct_on: tuple[str, ...] = ()  # keep first occurrence by source row; deterministic
    primary_key: tuple[str, ...] = ()
    merge: Literal["append", "dedupe"] = (
        "append"  # how the Catalog's conformed view combines this table across datasets
    )
    columns: tuple[OutCol, ...]
    invariants: tuple[Invariant, ...] = ()
    examples: tuple[ExampleQuery, ...] = ()
    caveats: tuple[str, ...] = ()  # shown verbatim to agents by describe_dataset


class PackRef(Frozen):
    name: str
    version: str


class Plan(Frozen):
    schema_version: int = 1
    pack: PackRef
    requires: tuple[ColumnSlot, ...]
    outputs: tuple[TableSpec, ...] = Field(min_length=1)

    @property
    def hash(self) -> PlanHash:
        return PlanHash(digest(self))


class Origin(Frozen):
    """How a plan came to exist. Stored beside the plan, never part of its hash."""

    planner: str  # "rule:tdc_admet", "llm:claude-sonnet-5-5", "generic"
    model: str | None = None
    prompt_hash: str | None = None
    created_at: str
