"""Deterministic execution: BoundPlan + Arrow table -> parquet files + InvariantReport. No LLM, no network.

Every TableSpec becomes one DuckDB statement. Every invariant becomes one DuckDB query over the file that was
written, so the report describes the artifact and not the intermediate. The executor owns nothing about domains:
chemistry arrives as vocabulary functions.

Two invariants are appended to every table by the executor and cannot be left out by a plan author:
RowsAccounted (physical input rows = rows written + rows dropped by a filter + rows dropped by distinct_on)
and LineageIntact (`_src_row` is never null and unique). Every output row also carries `_row_id`, which is
`<resource hash first 12>:<_src_row>` and names its source row.
"""

import hashlib
import importlib.util
from decimal import Decimal
from pathlib import Path

import duckdb
import pyarrow as pa
from duckdb.func import FunctionNullHandling
from duckdb.sqltypes import VARCHAR

from bojagi._types import Frozen
from bojagi.plan._binding import BoundPlan
from bojagi.plan._ir import (
    Col,
    Ctx,
    Expr,
    Fn,
    InSet,
    Invariant,
    LineageIntact,
    Lit,
    LossFree,
    NotNull,
    Range,
    RowCount,
    RowsAccounted,
    Sem,
    TableSpec,
    Unique,
)
from bojagi.plan._vocab import Vocabulary, check_plan, referenced_slots, sql_literal

ENGINE_VERSION = "airt-exec/2"  # part of BuildId: bump to force a rebuild when execution semantics change (2: value accounting)

_DUCK_TYPES = {
    "text": "VARCHAR",
    "double": "DOUBLE",
    "bigint": "BIGINT",
    "bool": "BOOLEAN",
    "date": "DATE",
    "timestamp": "TIMESTAMP",
}


class ExecContext(Frozen):
    source_id: str
    dataset_id: str
    resource_hash: str
    physical_rows: int | None = (
        None  # the format layer's independent row count, checked by RowsAccounted
    )


class InvariantResult(Frozen):
    table: str
    invariant: Invariant
    violations: int
    sample: tuple[
        dict, ...
    ] = ()  # <= 5 offending rows, by _src_row; never shown to external LLMs above D1


class InvariantReport(Frozen):
    results: tuple[InvariantResult, ...]

    @property
    def ok(self) -> bool:
        return all(r.violations == 0 for r in self.results)


class WrittenTable(Frozen):
    name: str
    path: str  # relative to the out dir: tables/<name>.parquet
    rows: int
    rows_in: int  # rows of the input table, so row loss is always visible in provenance
    dropped_by_filter: int = 0
    dropped_by_dedupe: int = 0
    filter_drops: tuple[
        tuple[str, int], ...
    ] = ()  # (rule, rows failing it); a row can fail several rules
    sha256: str


def _describe(e: Expr) -> str:
    """One-line reading of a filter expression, so the reason a row was dropped is in the manifest."""
    match e:
        case Col(slot=s):
            return s
        case Lit(value=v):
            return repr(v)
        case Sem(slot=s, attr=a):
            return f"{s}.{a}"
        case Ctx(attr=a):
            return a
        case Fn(name=n, args=a):
            return f"{n}({', '.join(_describe(x) for x in a)})"


class Unconverted(Frozen):
    """Rows whose value has a unit that convert_unit could not convert (non-molar units stay as reported,
    with a NULL converted value). Counted on the rows that pass the filters, before distinct_on."""

    table: str
    column: str
    unit: str
    rows: int


class ValueChange(Frozen):
    """Value accounting for one output column, the counterpart of row accounting: over the rows that pass the
    filters, how many values the column's rule turned from something into NULL (`nulled`), from one non-null into
    a different non-null (`rewritten`; two spellings of one number do not count, and a derivation such as a key
    from a structure is not counted at all), or from NULL into a value (`filled`). `source` is the referenced
    column the output differs from least. A transformation that changes an answer leaves a trace here, where an
    agent and a reviewer can see it."""

    table: str
    column: str
    source: str  # slot name
    rule: str  # the expression, as _describe renders it
    nulled: int = 0
    rewritten: int = 0
    filled: int = 0


class Executed(Frozen):
    tables: tuple[WrittenTable, ...]
    report: InvariantReport
    unconverted: tuple[Unconverted, ...] = ()
    value_changes: tuple[ValueChange, ...] = ()
    engine: str = ENGINE_VERSION


def _fns_in(e: Expr) -> set[str]:
    if isinstance(e, Fn):
        return {e.name}.union(*(_fns_in(a) for a in e.args))
    return set()


def _cols_in_order(e: Expr) -> list[str]:
    """The Col slots an expression reads, in argument order, each once."""
    if isinstance(e, Col):
        return [e.slot]
    out: list[str] = []
    if isinstance(e, Fn):
        for a in e.args:
            out += [s for s in _cols_in_order(a) if s not in out]
    return out


class InvariantViolation(Exception):
    def __init__(self, report: InvariantReport) -> None:
        super().__init__("invariants violated")
        self.report = report


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _lit(v: str | int | float | bool | None) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, str):
        return sql_literal(v)
    return repr(v)


class _Renderer:
    def __init__(self, bound: BoundPlan, vocab: Vocabulary, ctx: ExecContext) -> None:
        self.bound, self.vocab, self.ctx = bound, vocab, ctx

    def expr(self, e: Expr) -> str:
        if isinstance(e, Col):
            return _q(e.slot)
        if isinstance(e, Lit):
            return _lit(e.value)
        if isinstance(e, Sem):
            sb = self.bound.binding.semantics.get(e.slot)
            if sb is None:
                raise ValueError(f"no semantic binding for slot {e.slot}")
            return _lit(getattr(sb, e.attr))
        if isinstance(e, Ctx):
            if e.attr == "src_row":
                return "_src_row"
            return _lit(getattr(self.ctx, e.attr))
        if e.name == "convert_unit":
            return self._convert_unit(e)
        if e.name == "canonical_unit":
            units = self.vocab.units
            spellings = {**{c: c for c in (*units.base, *units.neg_log)}, **units.aliases}
            whens = " ".join(
                f"WHEN {sql_literal(k)} THEN {sql_literal(v)}" for k, v in spellings.items()
            )
            return f"(CASE trim(CAST({self.expr(e.args[0])} AS VARCHAR)) {whens} ELSE NULL END)"
        return self.vocab.fns[e.name].sql([self.expr(a) for a in e.args])

    def _convert_unit(self, e: Fn) -> str:
        units = self.vocab.units
        value, frm, to = e.args
        assert isinstance(to, Lit) and isinstance(to.value, str)  # check_plan guarantees it
        target = units.aliases.get(to.value, to.value)
        if target not in units.base:
            raise ValueError(f"convert_unit: unknown target unit {to.value}")
        dim, to_factor = units.base[target]
        spellings = {**{c: c for c in (*units.base, *units.neg_log)}, **units.aliases}
        v = f"CAST({self.expr(value)} AS DOUBLE)"
        whens = []
        for spelling, canon in spellings.items():
            if canon in units.neg_log:
                cdim, factor = units.neg_log[canon]
                scaled = f"power(10.0, -{v})"
            else:
                cdim, factor = units.base.get(canon, (None, 0.0))
                scaled = v
            if cdim == dim:
                ratio = float(Decimal(repr(factor)) / Decimal(repr(to_factor)))
                whens.append(f"WHEN {sql_literal(spelling)} THEN {ratio!r} * {scaled}")
        return f"(CASE trim(CAST({self.expr(frm)} AS VARCHAR)) {' '.join(whens)} ELSE NULL END)"


def _fn_names(e: Expr) -> set[str]:
    if isinstance(e, Fn):
        return {e.name}.union(*(_fn_names(a) for a in e.args)) if e.args else {e.name}
    return set()


def _preflight(bound: BoundPlan, vocab: Vocabulary) -> None:
    plan = bound.plan
    problems = check_plan(plan, vocab)
    if problems:
        raise ValueError("invalid plan: " + "; ".join(problems))
    missing = [
        s.name for s in plan.requires if not s.optional and s.name not in bound.binding.columns
    ]
    if missing:
        raise ValueError(f"binding has no column for required slots {missing}")
    names: set[str] = set()
    for t in plan.outputs:
        for e in [*(c.expr for c in t.columns), *t.filters]:
            names |= _fn_names(e)
    for n in sorted(names):
        for mod in vocab.fns[n].requires:
            if importlib.util.find_spec(mod) is None:
                raise ModuleNotFoundError(f"function {n} needs python module {mod}")


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = con.execute(sql).fetchone()
    return int(row[0] or 0) if row else 0


def _sample(con: duckdb.DuckDBPyConnection, sql: str) -> tuple[dict, ...]:
    return tuple({"_src_row": r[0]} for r in con.execute(sql).fetchall())


def _with_mandatory(spec: TableSpec) -> tuple[Invariant, ...]:
    mandatory = (RowsAccounted(), LineageIntact())
    return (*mandatory, *(i for i in spec.invariants if i not in mandatory))


def _row_condition(inv: Invariant) -> str | None:
    if isinstance(inv, NotNull):
        return " OR ".join(f"{_q(c)} IS NULL" for c in inv.cols)
    if isinstance(inv, InSet):
        values = ", ".join(sql_literal(v) for v in inv.values)
        return f"{_q(inv.col)} IS NOT NULL AND {_q(inv.col)} NOT IN ({values})"
    if isinstance(inv, Range):
        parts = []
        if inv.lo is not None:
            parts.append(f"{_q(inv.col)} < {inv.lo!r}")
        if inv.hi is not None:
            parts.append(f"{_q(inv.col)} > {inv.hi!r}")
        return " OR ".join(parts) or "FALSE"
    return None


def execute(
    bound: BoundPlan,
    table: pa.Table,
    vocab: Vocabulary,
    ctx: ExecContext,
    out_dir: Path,
    *,
    enforce: bool = True,
) -> Executed:
    """Render, run, then verify what was written. `enforce` raises InvariantViolation with the full report;
    dry-runs on a sample pass enforce=True too."""
    _preflight(bound, vocab)
    if "_src_row" in table.column_names:
        raise ValueError("input table already has a _src_row column")
    n_in = table.num_rows
    source = table.append_column("_src_row", pa.array(range(n_in), pa.int64()))
    (out_dir / "tables").mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(":memory:")
    con.execute(
        "SET threads=1"
    )  # one thread: row order and parquet bytes are a function of the input alone
    for f in vocab.fns.values():
        if f.udf is not None:
            con.create_function(
                f.sql_name, f.udf, [VARCHAR], VARCHAR, null_handling=FunctionNullHandling.SPECIAL
            )
    con.register("_in", source)
    slots = ", ".join(
        f"{_q(bound.binding.columns[s.name]) if s.name in bound.binding.columns else 'NULL'} AS {_q(s.name)}"
        for s in bound.plan.requires
    )
    con.execute(f"CREATE TEMP VIEW src AS SELECT {slots}, _src_row FROM _in")
    r = _Renderer(bound, vocab, ctx)
    prefix = ctx.resource_hash[:12]

    written: list[WrittenTable] = []
    results: list[InvariantResult] = []
    unconverted: list[Unconverted] = []
    changes: list[ValueChange] = []
    for spec in bound.plan.outputs:
        rel = f"tables/{spec.name}.parquet"
        path = out_dir / rel
        filt = " AND ".join(f"coalesce(({r.expr(f)}), FALSE)" for f in spec.filters) or "TRUE"
        cols = ", ".join(
            f"CAST({r.expr(c.expr)} AS {_DUCK_TYPES[c.dtype]}) AS {_q(c.name)}"
            for c in spec.columns
        )
        inner = f"SELECT {cols}, _src_row FROM src WHERE {filt}"
        keys = ", ".join(
            f"{_q(k)}, CASE WHEN {_q(k)} IS NULL THEN _src_row END" for k in spec.distinct_on
        )
        window = f"row_number() OVER (PARTITION BY {keys} ORDER BY _src_row)"
        body = f"SELECT * FROM ({inner}) QUALIFY {window} = 1" if spec.distinct_on else inner
        final = (
            f"SELECT * , {sql_literal(prefix + ':')} || CAST(_src_row AS VARCHAR) AS _row_id "
            f"FROM ({body}) ORDER BY _src_row"
        )
        con.execute(
            f"COPY ({final}) TO {sql_literal(str(path))} (FORMAT PARQUET, COMPRESSION zstd)"
        )
        out = f"read_parquet({sql_literal(str(path))})"
        rows_out = _scalar(con, f"SELECT count(*) FROM {out}")
        dropped_filter = _scalar(con, f"SELECT count(*) FROM src WHERE NOT ({filt})")
        dropped_dedupe = (
            _scalar(
                con,
                f"SELECT count(*) FROM (SELECT {window} AS rn FROM ({inner})) WHERE rn > 1",
            )
            if spec.distinct_on
            else 0
        )
        drops = tuple(
            (
                _describe(f),
                _scalar(con, f"SELECT count(*) FROM src WHERE NOT coalesce(({r.expr(f)}), FALSE)"),
            )
            for f in spec.filters
        )
        written.append(
            WrittenTable(
                name=spec.name,
                filter_drops=drops,
                path=rel,
                rows=rows_out,
                rows_in=n_in,
                dropped_by_filter=dropped_filter,
                dropped_by_dedupe=dropped_dedupe,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )
        for inv in _with_mandatory(spec):
            results.append(
                _check(
                    con, spec, inv, out, rows_out, n_in, dropped_filter + dropped_dedupe, ctx, bound
                )
            )
        for c in spec.columns:
            e = c.expr
            if isinstance(e, Fn) and e.name == "convert_unit":
                v, u = r.expr(e.args[0]), r.expr(e.args[1])
                q = (
                    f"SELECT trim(CAST({u} AS VARCHAR)) AS u, count(*) FROM src WHERE {filt} "
                    f"AND ({v}) IS NOT NULL AND ({u}) IS NOT NULL AND ({r.expr(e)}) IS NULL "
                    f"GROUP BY u ORDER BY u"
                )
                unconverted += [
                    Unconverted(table=spec.name, column=c.name, unit=str(u_), rows=int(k))
                    for u_, k in con.execute(q).fetchall()
                ]
            if isinstance(e, Fn):
                slots = [s for s in _cols_in_order(e) if s in bound.binding.columns]
                if slots:
                    normalizes = all(vocab.fns[f].normalizes for f in _fns_in(e))
                    changes.append(
                        min(
                            (
                                _account(con, spec.name, c.name, s, e, r.expr(e), filt, normalizes)
                                for s in slots
                            ),
                            key=lambda ch: ch.nulled + ch.rewritten + ch.filled,
                        )
                    )
    report = InvariantReport(results=tuple(results))
    if enforce and not report.ok:
        raise InvariantViolation(report)
    return Executed(
        tables=tuple(written),
        report=report,
        unconverted=tuple(unconverted),
        value_changes=tuple(ch for ch in changes if ch.nulled or ch.rewritten or ch.filled),
    )


def _account(
    con: duckdb.DuckDBPyConnection,
    table: str,
    column: str,
    slot: str,
    e: Fn,
    out_sql: str,
    filt: str,
    normalizes: bool,
) -> ValueChange:
    """The rule's effect on `slot`'s values. A derivation (InChIKey from SMILES) rewrites every value by design, so
    `rewritten` is counted for normalizing functions only; `nulled` and `filled` always are."""
    src = f"nullif(trim(CAST({_q(slot)} AS VARCHAR)), '')"
    out = f"CAST(({out_sql}) AS VARCHAR)"
    same_number = (
        f"(TRY_CAST({src} AS DOUBLE) IS NOT NULL AND TRY_CAST({out} AS DOUBLE) IS NOT NULL "
        f"AND TRY_CAST({src} AS DOUBLE) = TRY_CAST({out} AS DOUBLE))"
    )
    row = con.execute(
        f"SELECT count(*) FILTER (WHERE {src} IS NOT NULL AND {out} IS NULL), "
        f"count(*) FILTER (WHERE {src} IS NOT NULL AND {out} IS NOT NULL AND {src} <> {out} "
        f"AND NOT {same_number}), "
        f"count(*) FILTER (WHERE {src} IS NULL AND {out} IS NOT NULL) "
        f"FROM src WHERE {filt}"
    ).fetchone() or (0, 0, 0)
    return ValueChange(
        table=table,
        column=column,
        source=slot,
        rule=_describe(e),
        nulled=int(row[0]),
        rewritten=int(row[1]) if normalizes else 0,
        filled=int(row[2]),
    )


def _check(
    con: duckdb.DuckDBPyConnection,
    spec: TableSpec,
    inv: Invariant,
    out: str,
    rows_out: int,
    rows_in: int,
    dropped: int,
    ctx: ExecContext,
    bound: BoundPlan,
) -> InvariantResult:
    violations, sample = 0, ()
    cond = _row_condition(inv)
    if cond is not None:
        violations = _scalar(con, f"SELECT count(*) FROM {out} WHERE {cond}")
        if violations:
            sample = _sample(
                con, f"SELECT _src_row FROM {out} WHERE {cond} ORDER BY _src_row LIMIT 5"
            )
    elif isinstance(inv, Unique):
        cols = ", ".join(_q(c) for c in inv.cols)
        dup = f"SELECT count(*) AS c, min(_src_row) AS m FROM {out} GROUP BY {cols} HAVING count(*) > 1"
        violations = _scalar(con, f"SELECT coalesce(sum(c - 1), 0) FROM ({dup})")
        if violations:
            sample = _sample(con, f"SELECT m FROM ({dup}) ORDER BY m LIMIT 5")
    elif isinstance(inv, RowCount):
        if inv.rule == "preserved":
            violations = abs(rows_out - rows_in)
        else:
            violations = max(0, rows_out - rows_in)
    elif isinstance(inv, RowsAccounted):
        physical = abs(ctx.physical_rows - rows_in) if ctx.physical_rows is not None else 0
        violations = physical + abs(rows_in - (rows_out + dropped))
    elif isinstance(inv, LineageIntact):
        bad = f"_src_row IS NULL OR _src_row < 0 OR _src_row >= {rows_in}"
        dup_rows = rows_out - _scalar(con, f"SELECT count(DISTINCT _src_row) FROM {out}")
        violations = _scalar(con, f"SELECT count(*) FROM {out} WHERE {bad}") + dup_rows
        if violations:
            sample = _sample(
                con, f"SELECT _src_row FROM {out} WHERE {bad} ORDER BY _src_row LIMIT 5"
            )
    elif isinstance(inv, LossFree):
        for col in inv.cols:
            expr = next(c.expr for c in spec.columns if c.name == col)
            used = [s for s in sorted(referenced_slots(expr)) if s in bound.binding.columns]
            if not used:
                continue
            present = " AND ".join(
                f"s.{_q(s)} IS NOT NULL AND CAST(s.{_q(s)} AS VARCHAR) <> ''" for s in used
            )
            q = f"FROM {out} o JOIN src s USING (_src_row) WHERE o.{_q(col)} IS NULL AND {present}"
            k = _scalar(con, f"SELECT count(*) {q}")
            violations += k
            if k and not sample:
                sample = _sample(con, f"SELECT o._src_row {q} ORDER BY o._src_row LIMIT 5")
    return InvariantResult(table=spec.name, invariant=inv, violations=violations, sample=sample)
