"""The function vocabulary a Plan may call. Core functions here; domain packs add theirs (bio.inchikey).
Passed explicitly (no global registry) so a Plan's executable meaning is visible at every call site."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from bojagi.plan._ir import (
    Col,
    Ctx,
    DType,
    Expr,
    Fn,
    InSet,
    Lit,
    LossFree,
    NotNull,
    Plan,
    Range,
    Sem,
    Unique,
)

RESERVED_COLUMNS = ("_src_row", "_row_id")  # system columns the executor adds to every output table


@dataclass(frozen=True)
class FnSpec:
    name: str
    arity: int | None  # None = variadic
    returns: DType
    sql: Callable[[Sequence[str]], str]  # args are already-rendered SQL fragments
    requires: tuple[
        str, ...
    ] = ()  # python modules needed at execution ("rdkit"); checked before the build
    udf: Callable[..., Any] | None = (
        None  # registered on the DuckDB connection as `name` with "." -> "_"
    )
    normalizes: bool = (
        False  # meant to keep the value (spelling, type, missing marker): a rewrite is reported
    )
    doc: str = (
        ""  # one line for a planner (human or LLM): what it does, what it returns on bad input
    )

    @property
    def sql_name(self) -> str:
        return self.name.replace(".", "_")


@dataclass(frozen=True)
class UnitTable:
    """Spelling -> canonical symbol, and symbol -> (dimension, factor to the dimension's base unit)."""

    aliases: Mapping[str, str] = field(default_factory=dict)  # "uM"/"μM"/"µM" -> "uM"
    base: Mapping[str, tuple[str, float]] = field(
        default_factory=dict
    )  # "uM" -> ("concentration", 1e-6)
    neg_log: Mapping[str, tuple[str, float]] = field(
        default_factory=dict
    )  # p-scale: "-log10(M)" -> ("concentration", 1.0) means value v is 10**-v M (pIC50 6 = 1 uM)


def sql_literal(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


_RELATIONS = {
    "=": "=",
    "==": "=",
    "<": "<",
    "<=": "<=",
    "≤": "<=",
    "=<": "<=",
    ">": ">",
    ">=": ">=",
    "≥": ">=",
    "=>": ">=",
    "~": "~",
    "≈": "~",
    "\uff1d": "=",  # fullwidth forms exported by Korean spreadsheet tools
    "\uff1c": "<",
    "\uff1e": ">",
    "\uff1c\uff1d": "<=",
    "\uff1e\uff1d": ">=",
    "≦": "<=",
    "≧": ">=",
}


def _normalize_relation_sql(a: Sequence[str]) -> str:
    cleaned = f"trim(replace(replace(replace({a[0]}, '''', ''), '\"', ''), ' ', ''))"
    whens = " ".join(f"WHEN {sql_literal(k)} THEN {sql_literal(v)}" for k, v in _RELATIONS.items())
    return f"(CASE {cleaned} {whens} ELSE NULL END)"


def _parse_number_sql(a: Sequence[str]) -> str:
    t = f"regexp_replace(CAST({a[0]} AS VARCHAR), '^\\s+|\\s+$', '', 'g')"
    thousands = "[-+]?[0-9]{1,3}(,[0-9]{3})+(\\.[0-9]+)?([eE][-+]?[0-9]+)?"
    v = (
        f"(CASE WHEN regexp_full_match({t}, '{thousands}') "
        f"THEN TRY_CAST(replace({t}, ',', '') AS DOUBLE) ELSE TRY_CAST({t} AS DOUBLE) END)"
    )
    return f"(CASE WHEN isfinite({v}) THEN {v} END)"


def _null_if_sql(a: Sequence[str]) -> str:
    if len(a) == 1:
        return f"nullif(trim({a[0]}), '')"
    return f"(CASE WHEN trim({a[0]}) IN ({', '.join(a[1:])}) THEN NULL ELSE trim({a[0]}) END)"


_CORE: tuple[FnSpec, ...] = (
    FnSpec("trim", 1, "text", lambda a: f"trim({a[0]})", normalizes=True),
    FnSpec("lower", 1, "text", lambda a: f"lower({a[0]})", normalizes=True),
    FnSpec("to_text", 1, "text", lambda a: f"CAST({a[0]} AS VARCHAR)", normalizes=True),
    FnSpec("cast_double", 1, "double", lambda a: f"TRY_CAST({a[0]} AS DOUBLE)", normalizes=True),
    FnSpec("concat", None, "text", lambda a: "concat(" + ", ".join(a) + ")"),
    FnSpec("coalesce", None, "text", lambda a: "coalesce(" + ", ".join(a) + ")", normalizes=True),
    # null_if(x, m1, m2, ...): "해당 없음", "보고되지 않음", "N/A" -> NULL. Markers are literals in the plan, so
    # a reviewer sees exactly which strings were treated as missing.
    FnSpec("null_if", None, "text", _null_if_sql, normalizes=True),
    # normalize_relation(x): "=", "<", "<=", ">", ">=", "~" from the spellings sources use ("'='", "≤", "=>").
    # NULL stays NULL (the source stated no relation; a plan that reads a blank as exact says so with coalesce),
    # and an unrecognised symbol also becomes NULL.
    FnSpec("normalize_relation", 1, "text", _normalize_relation_sql, normalizes=True),
    # "<10" / ">= 5" / "~3" -> relation symbol and numeric remainder (K-BDS KCODE, ChEMBL text values)
    FnSpec(
        "relation_of",
        1,
        "text",
        lambda a: f"coalesce(nullif(regexp_extract({a[0]}, '^\\s*(<=|>=|<|>|~|=)', 1), ''), '=')",
    ),
    FnSpec(
        "number_of",
        1,
        "double",
        lambda a: (
            f"TRY_CAST(regexp_extract({a[0]}, '([-+]?[0-9]*\\.?[0-9]+([eE][-+]?[0-9]+)?)', 1) AS DOUBLE)"
        ),
    ),
    # parse_number(x): "1,100", " 12 ", "1.5E+03" -> double. A comma counts only as a thousands separator
    # (1,5 stays NULL, never 15), and nan/inf are NULL.
    FnSpec("parse_number", 1, "double", _parse_number_sql, normalizes=True),
    FnSpec("is_not_null", 1, "bool", lambda a: f"({a[0]} IS NOT NULL)"),
    # when_not_null(guard, x): x, or NULL when guard is NULL. Ties a derived field to the field it describes
    # (a relation symbol means nothing on a row that has no value).
    FnSpec(
        "when_not_null",
        2,
        "text",
        lambda a: f"(CASE WHEN {a[0]} IS NOT NULL THEN {a[1]} END)",
        normalizes=True,
    ),
    # convert_unit(value, from_unit, to_unit): rendered by plan._execute from the pack's UnitTable. NULL when the
    # dimensions differ or the unit is unknown, so a non-molar value stays unconverted instead of being guessed.
    FnSpec("convert_unit", 3, "double", lambda a: "/*rendered with UnitTable*/"),
    # canonical_unit(x): the pack's spelling ("µM", "μM", "umol/L" -> "uM"), or NULL when x is not a unit it
    # knows (a concept name or "해당사항 없음" in a unit column). Rendered with the UnitTable like convert_unit.
    FnSpec("canonical_unit", 1, "text", lambda a: "/*rendered with UnitTable*/", normalizes=True),
)

_CORE_DOCS = {
    "trim": "Strip surrounding whitespace; NULL stays NULL.",
    "lower": "Lowercase text.",
    "to_text": "Any value as text.",
    "cast_double": "Text or number -> double; NULL when it does not parse (no exception).",
    "concat": "Concatenate texts; NULL if any part is NULL.",
    "coalesce": "First non-NULL argument.",
    "null_if": "null_if(x, m1, m2, ...): x trimmed, or NULL when x is empty or equals one of the markers "
    "(write every missing-value spelling of the source as a literal, e.g. '해당 없음', 'N/A', '-').",
    "normalize_relation": "Relation spellings ('=', '<', '<=', '>', '>=', '~', full-width, quoted, '=>') -> "
    "canonical symbol; NULL stays NULL (the source stated none) and an unknown spelling becomes NULL.",
    "relation_of": "The relation symbol at the start of a text value ('<10' -> '<'); '=' when there is none.",
    "number_of": "The first number inside a text value ('<10 uM' -> 10.0); NULL when none.",
    "parse_number": "'1,100', ' 12 ', '1.5E+03' -> double; a lone comma decimal ('1,5') and nan/inf -> NULL.",
    "is_not_null": "Boolean: x IS NOT NULL (for filters).",
    "when_not_null": "when_not_null(guard, x): x when guard is not NULL, else NULL (ties a relation to its value).",
    "convert_unit": "convert_unit(value, from_unit, to_unit): value in to_unit (p-scales like '-log10(M)' "
    "handled); NULL when the unit is unknown or of another dimension. to_unit must be a literal.",
    "canonical_unit": "The pack's spelling of a unit ('µM', 'umol/L' -> 'uM'); NULL when the text is not a unit.",
}
CORE_FNS: tuple[FnSpec, ...] = tuple(replace(f, doc=_CORE_DOCS[f.name]) for f in _CORE)


@dataclass(frozen=True)
class Vocabulary:
    fns: Mapping[str, FnSpec]
    units: UnitTable
    pack_versions: Mapping[
        str, str
    ]  # {"bio": "1"}: a Plan compiled against bio@1 refuses to run on bio@2

    @classmethod
    def build(
        cls,
        pack_name: str,
        pack_version: str,
        pack_fns: Sequence[FnSpec] = (),
        units: UnitTable | None = None,
    ) -> "Vocabulary":
        fns = {f.name: f for f in (*CORE_FNS, *pack_fns)}
        if len(fns) != len(CORE_FNS) + len(pack_fns):
            raise ValueError("pack function name collides with core or another function")
        return cls(fns=fns, units=units or UnitTable(), pack_versions={pack_name: pack_version})

    def describe(self) -> list[dict]:
        """What an LLM planner is told it may call. Derived from the registry, so prompt and executor cannot drift."""
        return [
            {"name": f.name, "arity": f.arity, "returns": f.returns, "doc": f.doc}
            for f in self.fns.values()
        ]


def _type_of(e: Expr, vocab: Vocabulary) -> str:
    if isinstance(e, Lit):
        return {bool: "bool", int: "bigint", float: "double", str: "text"}.get(
            type(e.value), "null"
        )
    if isinstance(e, Fn):
        spec = vocab.fns.get(e.name)
        return spec.returns if spec else "unknown"
    return "any"


def _walk(e: Expr):
    yield e
    if isinstance(e, Fn):
        for a in e.args:
            yield from _walk(a)


def check_plan(plan: Plan, vocab: Vocabulary) -> list[str]:
    """Pure static validation; runs on every proposal from every planner (rules and LLMs alike).
    Returns human-readable problems; an empty list means the plan may be bound and run.
    Not checked here: that a `conforms_to` target's columns are present (TargetSchema.spec guarantees it for
    recipes; the pack owns the target and check_plan does not know packs)."""
    problems: list[str] = []
    want = vocab.pack_versions.get(plan.pack.name)
    if want != plan.pack.version:
        problems.append(
            f"plan needs pack {plan.pack.name}@{plan.pack.version}, vocabulary has {want}"
        )
    slots = {s.name: s for s in plan.requires}
    if len(slots) != len(plan.requires):
        problems.append("duplicate slot names")
    names = [t.name for t in plan.outputs]
    if len(set(names)) != len(names):
        problems.append(f"output table names are not unique: {names}")

    for t in plan.outputs:
        cols = [c.name for c in t.columns]
        if len(set(cols)) != len(cols):
            problems.append(f"{t.name}: duplicate column names")
        for c in cols:
            if c in RESERVED_COLUMNS:
                problems.append(f"{t.name}.{c}: reserved system column name")
        exprs = [(f"{t.name}.{c.name}", c.expr) for c in t.columns]
        exprs += [(f"{t.name}.{c.name}.unit", c.unit) for c in t.columns if c.unit is not None]
        exprs += [(f"{t.name}.filter[{i}]", f) for i, f in enumerate(t.filters)]
        for where, root in exprs:
            for e in _walk(root):
                if isinstance(e, Col) and e.slot not in slots:
                    problems.append(f"{where}: slot {e.slot} is not declared in requires")
                elif isinstance(e, Sem):
                    if e.slot not in slots:
                        problems.append(f"{where}: slot {e.slot} is not declared in requires")
                    elif not slots[e.slot].needs_semantics:
                        problems.append(
                            f"{where}: Sem on slot {e.slot}, which has needs_semantics=false"
                        )
                elif isinstance(e, Ctx):
                    pass
                elif isinstance(e, Fn):
                    spec = vocab.fns.get(e.name)
                    if spec is None:
                        problems.append(f"{where}: unknown function {e.name}")
                    elif spec.arity is not None and spec.arity != len(e.args):
                        problems.append(
                            f"{where}: {e.name} takes {spec.arity} args, got {len(e.args)}"
                        )
                    elif e.name == "convert_unit" and not (
                        isinstance(e.args[2], Lit) and isinstance(e.args[2].value, str)
                    ):
                        problems.append(
                            f"{where}: convert_unit target unit must be a string literal"
                        )
        for i, f in enumerate(t.filters):
            if _type_of(f, vocab) != "bool":
                problems.append(f"{t.name}.filter[{i}]: filter is not boolean-typed")
        refs = {
            "distinct_on": t.distinct_on,
            "primary_key": t.primary_key,
        }
        for label, cs in refs.items():
            problems += [f"{t.name}.{label}: unknown column {c}" for c in cs if c not in cols]
        for inv in t.invariants:
            used: tuple[str, ...] = ()
            if isinstance(inv, NotNull | Unique | LossFree):
                used = inv.cols
            elif isinstance(inv, InSet | Range):
                used = (inv.col,)
            problems += [
                f"{t.name}: invariant {inv.kind} on unknown column {c}"
                for c in used
                if c not in cols
            ]
    return problems


def referenced_slots(e: Expr) -> set[str]:
    """Column lineage = the Col slots an expression reads. Static, so provenance needs no runtime tracing."""
    if isinstance(e, Col):
        return {e.slot}
    if isinstance(e, Fn):
        return set().union(*(referenced_slots(a) for a in e.args)) if e.args else set()
    return set()
