"""Publish: derive the manifest, assess readiness, commit atomically. Also the reader. One module because both
halves share the on-disk format and nothing else may know it."""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from bojagi._types import BuildId, ConceptId, SlotName, digest
from bojagi.adp._model import (
    ARL,
    AccessPolicy,
    Adp,
    ColumnEntry,
    Evaluation,
    GateResult,
    GateStatus,
    Lineage,
    Provenance,
    Readiness,
    ResourceRef,
    TableEntry,
)
from bojagi.adp._skill import render_skill
from bojagi.formats import TableRef
from bojagi.plan import (
    ENGINE_VERSION,
    BoundPlan,
    Executed,
    Lit,
    Origin,
    OutCol,
    Sem,
    TableSpec,
    Trust,
    ValueChange,
    referenced_slots,
)
from bojagi.sources import AiUse, Dataset
from bojagi.store import Store
from bojagi.structure import Finding

TOP_VALUES_MAX_DISTINCT = 50
_SYSTEM_COLUMNS = (
    ("_src_row", "bigint", "System: zero-based row index in the concatenated source tables."),
    (
        "_row_id",
        "text",
        "System: stable row id '<source hash 12>:<_src_row>'; cite it, get_provenance resolves it.",
    ),
)


class StaleExample(ValueError):
    """An example query in the plan does not run on the data it documents."""


def build_id(ds: Dataset, refs: Sequence[TableRef], bound: BoundPlan) -> BuildId:
    """Idempotency key: same bytes + catalog text + selected tables + bound plan + engine => same id => skip."""
    return BuildId(
        digest(
            {
                "res": [r.content_hash for r in ds.resources],
                "meta": [ds.title, ds.description, ds.keywords, ds.identifiers, ds.landing_page],
                "sel": [r.selector for r in refs],
                "bound": bound.hash,
                "engine": ENGINE_VERSION,
                "gates": GATES_VERSION,
            }
        )[:24]
    )


# Readiness is a table, not a function of hand-written ifs. Adding a gate = adding a row; the level is derived.
Check = Callable[[Adp], tuple[GateStatus, str]]
GATES_VERSION = 3  # in build_id: a gate rule change rebuilds, so a stored readiness always matches assess() (3: L4 gate)


def _verdict(ok: bool) -> GateStatus:
    return GateStatus.PASSED if ok else GateStatus.FAILED


def _typed_and_documented(a: Adp) -> tuple[GateStatus, str]:
    bad = [
        f"{t.name}.{c.name}" for t in a.tables for c in t.columns if not (c.dtype and c.description)
    ]
    return _verdict(not bad), f"columns without dtype or description: {bad[:5]}"


def _provenance_complete(a: Adp) -> tuple[GateStatus, str]:
    p = a.provenance
    ok = bool(p.resources and p.plan_hash and p.binding.columns) and all(
        len(r.ref.resource.content_hash) == 64 for r in p.resources
    )
    return _verdict(ok), "provenance lacks resource hashes, plan hash or binding"


def _invariants(a: Adp) -> tuple[GateStatus, str]:
    bad = [
        f"{r.table}:{r.invariant.kind}" for r in a.provenance.verification.results if r.violations
    ]
    return _verdict(not bad), f"invariants violated: {bad[:5]}"


def _conformed(a: Adp) -> tuple[GateStatus, str]:
    return _verdict(any(t.conforms_to for t in a.tables)), (
        "no table conforms to a domain target schema; a recipe or LLM plan for this structure is needed"
    )


def _meaning(a: Adp) -> tuple[GateStatus, str]:
    bound = a.provenance.binding.columns
    needing = [s.name for s in a.provenance.plan.requires if s.needs_semantics and s.name in bound]
    if not needing:
        return (
            GateStatus.NOT_APPLICABLE,
            "no column needs a semantic binding (meaning is fixed by the plan or the source)",
        )
    missing = [n for n in needing if n not in a.semantics]
    return _verdict(not missing), f"value columns without a semantic binding: {missing}"


def _curated(a: Adp) -> tuple[GateStatus, str]:
    if not a.semantics:
        return GateStatus.NOT_APPLICABLE, "no semantic binding to curate"
    inferred = [
        f"{s} ({b.endpoint}, {b.trust.value})"
        for s, b in a.semantics.items()
        if b.trust is not Trust.CURATED
    ]
    return _verdict(not inferred), f"semantics not curated by a domain owner: {inferred}"


def _license(a: Adp) -> tuple[GateStatus, str]:
    return _verdict(a.access.license.ai_use is not AiUse.UNKNOWN), (
        "license.ai_use is unknown: training-set export is blocked until the terms are verified"
    )


def _examples(a: Adp) -> tuple[GateStatus, str]:
    if not any(t.examples for t in a.tables):
        return GateStatus.NOT_APPLICABLE, "no example queries to run"
    bad = [t.name for t in a.tables if t.examples and not t.examples_verified]
    return _verdict(not bad), f"example queries not verified on: {bad}"


L4_MIN_QUESTIONS = (
    3  # an evaluation that touches fewer questions of a dataset is no evidence about it
)
L4_MIN_PASS_RATE = 0.9


def _scenarios(a: Adp) -> tuple[GateStatus, str]:
    ev = a.evaluation
    if ev is None:
        return GateStatus.NOT_APPLICABLE, "no agent evaluation attached to this build"
    if ev.questions < L4_MIN_QUESTIONS:
        return GateStatus.FAILED, (
            f"agent evaluation covers {ev.questions} question(s) of this dataset; {L4_MIN_QUESTIONS} needed"
        )
    return _verdict(ev.pass_rate >= L4_MIN_PASS_RATE), (
        f"agent scenarios passed {ev.passed}/{ev.runs} runs ({ev.pass_rate:.0%}) with {ev.model} "
        f"[{ev.condition}]; {L4_MIN_PASS_RATE:.0%} needed"
    )


GATES: tuple[tuple[ARL, str, Check], ...] = (
    (ARL.L1_TYPED, "tables_typed_and_documented", _typed_and_documented),
    (ARL.L1_TYPED, "provenance_complete", _provenance_complete),
    (ARL.L2_CONFORMED, "invariants_pass", _invariants),
    (ARL.L2_CONFORMED, "conformed_to_target", _conformed),
    (ARL.L2_CONFORMED, "value_columns_have_meaning", _meaning),
    (ARL.L3_TRUSTED, "semantics_curated", _curated),
    (ARL.L3_TRUSTED, "license_and_access_known", _license),
    (ARL.L3_TRUSTED, "examples_execute", _examples),
    (ARL.L4_VALIDATED, "agent_scenarios_pass", _scenarios),
)


def assess(adp: Adp) -> Readiness:
    """Pure; ignores adp.readiness. level = highest L such that no gate at or below L failed and every level up
    to L has at least one gate that actually passed: a level made only of not-applicable gates is not earned.
    L4 needs `adp.evaluation`, which only an attached evaluation run provides (not publish). open_items = failed
    gate details."""
    results = []
    for level, name, check in GATES:
        status, why = check(adp)
        detail = "" if status is GateStatus.PASSED else why
        results.append(GateResult(level=level, name=name, status=status, detail=detail))
    top = ARL.L0_READABLE
    for level in sorted({g.level for g in results}):
        at = [g.status for g in results if g.level == level]
        if GateStatus.FAILED in at or GateStatus.PASSED not in at:
            break
        top = level
    return Readiness(
        level=top,
        gates=tuple(results),
        open_items=tuple(f"{g.name}: {g.detail}" for g in results if g.status is GateStatus.FAILED),
    )


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _unit_of(col: OutCol, bound: BoundPlan) -> str | None:
    u = col.unit
    if isinstance(u, Lit):
        return None if u.value is None else str(u.value)
    if isinstance(u, Sem):
        sb = bound.binding.semantics.get(u.slot)
        return getattr(sb, u.attr) if sb else None
    return None


def _column_entries(
    con: duckdb.DuckDBPyConnection,
    spec: TableSpec,
    parquet: Path,
    bound: BoundPlan,
    rows: int,
    changed: Mapping[str, ValueChange] = {},
) -> tuple[ColumnEntry, ...]:
    src = f"read_parquet({_lit(str(parquet))})"
    out = []
    declared: list[tuple[str, str, bool, str, OutCol | None]] = [
        *((c.name, c.dtype, c.nullable, c.description, c) for c in spec.columns),
        *((n, t, False, d, None) for n, t, d in _SYSTEM_COLUMNS),
    ]
    for name, dtype, nullable, desc, col in declared:
        q = _q(name)
        minmax = f"min({q}), max({q})" if dtype in ("double", "bigint") else "NULL, NULL"
        nulls, distinct, lo, hi = con.execute(
            f"SELECT count(*) FILTER (WHERE {q} IS NULL), count(DISTINCT {q}), {minmax} FROM {src}"
        ).fetchone() or (0, 0, None, None)
        top: tuple[tuple[str, int], ...] = ()
        if 0 < distinct <= TOP_VALUES_MAX_DISTINCT:
            top = tuple(
                (str(v), int(n))
                for v, n in con.execute(
                    f"SELECT CAST({q} AS VARCHAR), count(*) AS n FROM {src} WHERE {q} IS NOT NULL "
                    f"GROUP BY 1 ORDER BY n DESC, 1 LIMIT {TOP_VALUES_MAX_DISTINCT}"
                ).fetchall()
            )
        lineage = (
            tuple(
                Lineage(source_slot=SlotName(s), source_column=bound.binding.columns[SlotName(s)])
                for s in sorted(referenced_slots(col.expr))
                if SlotName(s) in bound.binding.columns
            )
            if col
            else ()
        )
        out.append(
            ColumnEntry(
                name=name,
                dtype=dtype,
                nullable=nullable,
                concept=ConceptId(col.concept) if col and col.concept else None,
                unit=_unit_of(col, bound) if col else None,
                description=desc,
                evidence=bool(col and col.evidence),
                null_rate=(nulls / rows) if rows else 0.0,
                n_distinct=int(distinct),
                min=None if lo is None else float(lo),
                max=None if hi is None else float(hi),
                top_values=top,
                lineage=lineage,
                changed=changed.get(name),
            )
        )
    return tuple(out)


def _verify_examples(stage: Path, specs: Sequence[TableSpec]) -> None:
    con = duckdb.connect(":memory:")
    for s in specs:
        path = stage / "tables" / f"{s.name}.parquet"
        con.execute(f"CREATE VIEW {_q(s.name)} AS SELECT * FROM read_parquet({_lit(str(path))})")
    for s in specs:
        for e in s.examples:
            try:
                con.execute(f"SELECT * FROM ({e.sql}) LIMIT 1").fetchall()
            except duckdb.Error as err:
                raise StaleExample(f"{s.name}: example '{e.question}' does not run: {err}") from err


def publish(
    stage: Path,
    ds: Dataset,
    refs: Sequence[TableRef],
    bound: BoundPlan,
    origin: Origin,
    executed: Executed,
    findings: Sequence[Finding] = (),
) -> Adp:
    """Derive everything from the bound plan, the executor's report and the written parquet. Raises StaleExample
    when an example query fails. manifest.json is written LAST: Store.stage renames the directory after we
    return, and a directory without manifest.json is never a build."""
    specs = {s.name: s for s in bound.plan.outputs}
    _verify_examples(stage, tuple(specs.values()))
    con = duckdb.connect(":memory:")
    tables = [
        TableEntry(
            name=w.name,
            path=w.path,
            rows=w.rows,
            rows_in=w.rows_in,
            dropped_by_filter=w.dropped_by_filter,
            dropped_by_dedupe=w.dropped_by_dedupe,
            filter_drops=w.filter_drops,
            sha256=w.sha256,
            conforms_to=specs[w.name].conforms_to,
            primary_key=specs[w.name].primary_key,
            merge=specs[w.name].merge,
            doc=specs[w.name].doc,
            caveats=specs[w.name].caveats,
            columns=_column_entries(
                con,
                specs[w.name],
                stage / w.path,
                bound,
                w.rows,
                {ch.column: ch for ch in executed.value_changes if ch.table == w.name},
            ),
            examples=specs[w.name].examples,
            examples_verified=True,
        )
        for w in executed.tables
    ]
    res = tuple(ResourceRef(ref=r, rows=int(r.layout.params.get("physical_rows", 0))) for r in refs)
    draft = Adp(
        build_id=build_id(ds, refs, bound),
        dataset_id=ds.id,
        title=ds.title,
        description=ds.description,
        keywords=ds.keywords,
        identifiers=ds.identifiers,
        landing_page=ds.landing_page,
        source_id=ds.source.id,
        tables=tuple(tables),
        findings=tuple(findings),
        semantics=dict(bound.binding.semantics),
        access=AccessPolicy(access_class=ds.source.access, license=ds.source.license),
        provenance=Provenance(
            resources=res,
            plan_hash=bound.plan.hash,
            plan=bound.plan,
            plan_origin=origin,
            binding=bound.binding,
            engine=executed.engine,
            verification=executed.report,
            unconverted=executed.unconverted,
            built_at=datetime.now(UTC).isoformat(),
        ),
        readiness=Readiness(level=ARL.L0_READABLE, gates=(), open_items=()),
    )
    adp = draft.model_copy(update={"readiness": assess(draft)})
    (stage / "SKILL.md").write_text(render_skill(adp))
    Store.write_atomic(stage / "manifest.json", adp.model_dump_json(indent=2).encode())
    return adp


EVALUATION_FILE = "evaluation.json"


def open_adp(build_dir: Path) -> Adp:
    """The manifest, verified (its stored readiness must be what the gates derive), plus the evaluation attached
    beside it, if any: with it the readiness is re-derived and may reach L4."""
    adp = Adp.model_validate_json((build_dir / "manifest.json").read_text())
    derived = assess(adp)
    if adp.evaluation is not None or not _consistent(adp.readiness, derived):
        raise ValueError(
            f"{adp.dataset_id}: stored readiness disagrees with derived readiness; republish"
        )
    adp = adp.model_copy(update={"readiness": derived})
    side = build_dir / EVALUATION_FILE
    if side.exists():
        ev = Evaluation.model_validate_json(side.read_text())
        if ev.build_id == adp.build_id:
            adp = adp.model_copy(update={"evaluation": ev})
            adp = adp.model_copy(update={"readiness": assess(adp)})
    return adp


def _consistent(stored: Readiness, derived: Readiness) -> bool:
    """A manifest written under an older gate table still opens: every gate it recorded must agree with what the
    gates derive now (an edited level or status is refused), and gates added since are simply derived."""
    now = {g.name: g for g in derived.gates}
    return stored.level == derived.level and all(
        (g.name in now) and now[g.name] == g for g in stored.gates
    )


def attach_evaluation(build_dir: Path, ev: Evaluation) -> Adp:
    """Write the evaluation beside the manifest and re-render SKILL.md from the manifest plus it. The manifest and
    the parquet files are untouched: the build id stays, the readiness shown for it may now say L4."""
    adp = open_adp(build_dir)
    if ev.build_id != adp.build_id:
        raise ValueError(f"evaluation is for build {ev.build_id}, this is {adp.build_id}")
    Store.write_atomic(build_dir / EVALUATION_FILE, ev.model_dump_json(indent=2).encode())
    adp = open_adp(build_dir)
    (build_dir / "SKILL.md").write_text(render_skill(adp))
    return adp
