"""Plan IR checks, binding, and the executor, on synthetic tables and on the real TDC files."""

import hashlib
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from bojagi._types import ConceptId, SlotName
from bojagi.domains.bio import PACK
from bojagi.formats import open_tables, read_table
from bojagi.plan import (
    Binding,
    BoundPlan,
    Col,
    ColumnSlot,
    ExecContext,
    Fn,
    InvariantViolation,
    LineageIntact,
    Lit,
    Mismatch,
    NotNull,
    OutCol,
    PackRef,
    Plan,
    RowsAccounted,
    Sem,
    SemanticBinding,
    SlotAssignment,
    TableSpec,
    Trust,
    UnboundSlots,
    Vocabulary,
    bind,
    check_plan,
    execute,
    match_slots,
)
from bojagi.sources import AccessClass, Source, resolve_local
from bojagi.structure import profile

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"
VOCAB = PACK.vocabulary()
SRC = Source(id="tdc", title="t", access=AccessClass.PUBLIC)
needs_raw = pytest.mark.skipif(not TDC.exists(), reason="data/raw is absent")


def _slot(name: str, *kinds: str, **kw) -> ColumnSlot:
    return ColumnSlot(name=SlotName(name), kinds=tuple(kinds), **kw)  # type: ignore[arg-type]


def _plan(columns: tuple[OutCol, ...], *, requires=None, **spec_kw) -> Plan:
    requires = requires or (_slot("a", "text"), _slot("n", "numeric"))
    return Plan(
        pack=PackRef(name="bio", version=PACK.version),
        requires=requires,
        outputs=(TableSpec(name="t", columns=columns, **spec_kw),),
    )


def _col(name: str, expr, dtype="text") -> OutCol:
    return OutCol(name=name, expr=expr, dtype=dtype)


def _ctx(rows: int | None = None) -> ExecContext:
    return ExecContext(source_id="s", dataset_id="s/d", resource_hash="ab" * 32, physical_rows=rows)


def _bound(plan: Plan, cols: dict[str, str]) -> BoundPlan:
    return BoundPlan(plan=plan, binding=Binding(columns={SlotName(k): v for k, v in cols.items()}))


# ---- check_plan ------------------------------------------------------------------------------------------
def test_check_plan_accepts_the_bio_recipes() -> None:
    from bojagi.domains.bio._recipes import CHEMBL_PLAN, TDC_PLAN

    assert check_plan(TDC_PLAN, VOCAB) == []
    assert check_plan(CHEMBL_PLAN, VOCAB) == []


@pytest.mark.parametrize(
    ("column", "needle"),
    [
        (_col("x", Col(slot=SlotName("nope"))), "not declared"),
        (_col("x", Fn(name="no_such_fn", args=())), "unknown function"),
        (_col("x", Fn(name="trim", args=())), "takes 1 args"),
        (_col("x", Sem(slot=SlotName("a"), attr="unit")), "needs_semantics=false"),
        (_col("_src_row", Lit(value=1), "bigint"), "reserved"),
        (
            _col(
                "x",
                Fn(
                    name="convert_unit",
                    args=(Col(slot=SlotName("n")), Lit(value="nM"), Col(slot=SlotName("a"))),
                ),
                "double",
            ),
            "string literal",
        ),
    ],
)
def test_check_plan_rejects(column: OutCol, needle: str) -> None:
    assert any(needle in p for p in check_plan(_plan((column,)), VOCAB))


def test_check_plan_rejects_non_bool_filter_unknown_key_and_pack_version() -> None:
    plan = _plan(
        (_col("x", Col(slot=SlotName("a"))),),
        filters=(Col(slot=SlotName("a")),),
        distinct_on=("missing",),
        invariants=(NotNull(cols=("also_missing",)),),
    )
    problems = " | ".join(check_plan(plan, VOCAB))
    assert "not boolean-typed" in problems
    assert "distinct_on: unknown column missing" in problems
    assert "unknown column also_missing" in problems
    other = Vocabulary.build("bio", "999")
    assert any(
        f"bio@{PACK.version}" in p for p in check_plan(_plan((_col("x", Lit(value=1)),)), other)
    )


# ---- binding ---------------------------------------------------------------------------------------------
def _table_of(path: Path):
    ref = open_tables(resolve_local(path, SRC).resources[0])[0]
    table = read_table(ref)
    return table, profile(
        table, format=ref.format, ordered=ref.ordered, recognizers=PACK.recognizers
    )


@needs_raw
def test_match_slots_binds_every_tdc_file_with_its_own_column_names() -> None:
    from bojagi.domains.bio._recipes import TDC_PLAN

    got = {}
    for p in sorted(TDC.glob("*.tab")):
        m = match_slots(TDC_PLAN, _table_of(p)[1].structure)
        assert isinstance(m, SlotAssignment)
        got[p.stem] = dict(m.columns)
    assert got["ld50_zhu"] == {"smiles": "X", "label": "ID", "y": "Y"}
    assert got["ames"] == {"smiles": "Drug", "label": "Drug_ID", "y": "Y"}


def test_bind_refuses_missing_semantics() -> None:
    plan = _plan(
        (_col("x", Col(slot=SlotName("n")), "double"),),
        requires=(_slot("n", "numeric", needs_semantics=True),),
    )
    with pytest.raises(UnboundSlots):
        bind(plan, SlotAssignment(columns={SlotName("n"): "N"}), {})
    sb = SemanticBinding(concept=ConceptId("c"), endpoint="e", trust=Trust.INFERRED)
    assert bind(plan, SlotAssignment(columns={SlotName("n"): "N"}), {SlotName("n"): sb}).hash


# ---- executor --------------------------------------------------------------------------------------------
def test_executor_appends_mandatory_invariants_the_plan_never_declared(tmp_path: Path) -> None:
    plan = _plan((_col("x", Col(slot=SlotName("a"))),))
    assert plan.outputs[0].invariants == ()
    ex = execute(
        _bound(plan, {"a": "A", "n": "N"}),
        pa.table({"A": ["p", "q"], "N": ["1", "2"]}),
        VOCAB,
        _ctx(2),
        tmp_path,
    )
    kinds = {r.invariant.kind for r in ex.report.results}
    assert {"rows_accounted", "lineage_intact"} <= kinds and ex.report.ok


def test_executor_row_ids_and_system_columns(tmp_path: Path) -> None:
    plan = _plan((_col("x", Col(slot=SlotName("a"))),))
    execute(
        _bound(plan, {"a": "A", "n": "N"}),
        pa.table({"A": ["p", "q", "r"], "N": ["1", "2", "3"]}),
        VOCAB,
        _ctx(3),
        tmp_path,
    )
    t = pq.read_table(tmp_path / "tables/t.parquet")
    assert t.column_names == ["x", "_src_row", "_row_id"]
    assert t.column("_row_id").to_pylist() == ["abababababab:0", "abababababab:1", "abababababab:2"]


def test_rows_accounted_catches_a_reader_that_lost_rows(tmp_path: Path) -> None:
    plan = _plan((_col("x", Col(slot=SlotName("a"))),))
    with pytest.raises(InvariantViolation) as e:
        execute(
            _bound(plan, {"a": "A", "n": "N"}),
            pa.table({"A": ["p", "q"], "N": ["1", "2"]}),
            VOCAB,
            _ctx(3),
            tmp_path,
        )
    bad = [r for r in e.value.report.results if r.violations]
    assert [r.invariant for r in bad] == [RowsAccounted()]


def test_filters_and_dedupe_are_accounted_as_drops(tmp_path: Path) -> None:
    from bojagi.plan import RowCount

    plan = _plan(
        (
            _col("x", Col(slot=SlotName("a"))),
            _col("v", Fn(name="cast_double", args=(Col(slot=SlotName("n")),)), "double"),
        ),
        filters=(
            Fn(name="is_not_null", args=(Fn(name="cast_double", args=(Col(slot=SlotName("n")),)),)),
        ),
        distinct_on=("x",),
        invariants=(RowCount(rule="at_most_input"),),
    )
    table = pa.table({"A": ["p", "p", "q", "r"], "N": ["1", "2", "x", "4"]})
    ex = execute(_bound(plan, {"a": "A", "n": "N"}), table, VOCAB, _ctx(4), tmp_path)
    w = ex.tables[0]
    assert (w.rows, w.rows_in, w.dropped_by_filter, w.dropped_by_dedupe) == (2, 4, 1, 1)
    assert pq.read_table(tmp_path / "tables/t.parquet").column("_src_row").to_pylist() == [0, 3]


def test_lineage_is_unique_and_null_keys_are_not_collapsed_by_dedupe(tmp_path: Path) -> None:
    plan = _plan(
        (_col("x", Fn(name="null_if", args=(Col(slot=SlotName("a")), Lit(value="NA")))),),
        distinct_on=("x",),
        invariants=(NotNull(cols=("x",)),),
    )
    with pytest.raises(InvariantViolation) as e:
        execute(
            _bound(plan, {"a": "A", "n": "N"}),
            pa.table({"A": ["NA", "NA", "k"], "N": ["1", "2", "3"]}),
            VOCAB,
            _ctx(3),
            tmp_path,
        )
    nn = next(r for r in e.value.report.results if isinstance(r.invariant, NotNull))
    assert nn.violations == 2 and [s["_src_row"] for s in nn.sample] == [0, 1]
    assert next(r for r in e.value.report.results if r.invariant == LineageIntact()).violations == 0


def test_convert_unit_and_relation_normalization(tmp_path: Path) -> None:
    c = lambda s: Col(slot=SlotName(s))  # noqa: E731
    plan = _plan(
        (
            _col(
                "nm",
                Fn(
                    name="convert_unit",
                    args=(Fn(name="cast_double", args=(c("n"),)), c("a"), Lit(value="nM")),
                ),
                "double",
            ),
            _col("rel", Fn(name="normalize_relation", args=(c("r"),))),
        ),
        requires=(_slot("a", "text"), _slot("n", "numeric"), _slot("r", "text", optional=True)),
    )
    table = pa.table(
        {
            "A": ["nM", "uM", "mM", "ug.mL-1", None],
            "N": ["14", "2", "0.5", "7", "1"],
            "R": ["=", "'>'", "≤", None, "=>"],
        }
    )
    ex = execute(_bound(plan, {"a": "A", "n": "N", "r": "R"}), table, VOCAB, _ctx(5), tmp_path)
    out = pq.read_table(tmp_path / "tables/t.parquet").to_pydict()
    assert out["nm"] == [14.0, 2000.0, 500000.0, None, None]
    assert out["rel"] == ["=", ">", "<=", None, ">="]
    assert [(u.unit, u.rows) for u in ex.unconverted] == [("ug.mL-1", 1)]


def test_p_scale_values_convert_to_nanomolar(tmp_path: Path) -> None:
    c = lambda s: Col(slot=SlotName(s))  # noqa: E731
    plan = _plan(
        (
            _col(
                "nm",
                Fn(
                    name="convert_unit",
                    args=(Fn(name="cast_double", args=(c("n"),)), c("a"), Lit(value="nM")),
                ),
                "double",
            ),
        ),
    )
    table = pa.table(
        {"A": ["-log10(M)", "-log10(M)", "p(M)", "log10(mol/L)"], "N": ["6", "9", "7.5", "-2"]}
    )
    ex = execute(_bound(plan, {"a": "A", "n": "N"}), table, VOCAB, _ctx(4), tmp_path)
    out = pq.read_table(tmp_path / "tables/t.parquet").to_pydict()
    assert out["nm"][0] == pytest.approx(1000.0) and out["nm"][1] == pytest.approx(1.0)
    assert out["nm"][2] == pytest.approx(10**-7.5 * 1e9)
    assert (
        out["nm"][3] is None
    )  # logS (solubility) is not a p-scale potency: left unconverted on purpose
    assert [(u.unit, u.rows) for u in ex.unconverted] == [("log10(mol/L)", 1)]


def test_execution_is_byte_deterministic(tmp_path: Path) -> None:
    plan = _plan((_col("x", Col(slot=SlotName("a"))),))
    shas = set()
    for i in range(2):
        ex = execute(
            _bound(plan, {"a": "A", "n": "N"}),
            pa.table({"A": ["p", "q"], "N": ["1", "2"]}),
            VOCAB,
            _ctx(2),
            tmp_path / str(i),
        )
        shas.add(ex.tables[0].sha256)
    assert len(shas) == 1


def test_a_plan_that_fails_check_never_reaches_sql(tmp_path: Path) -> None:
    plan = _plan((_col("x", Fn(name="drop_table", args=())),))
    with pytest.raises(ValueError, match="unknown function"):
        execute(
            _bound(plan, {"a": "A", "n": "N"}),
            pa.table({"A": ["p"], "N": ["1"]}),
            VOCAB,
            _ctx(1),
            tmp_path,
        )


# ---- the real TDC files ----------------------------------------------------------------------------------
@needs_raw
def test_one_tdc_plan_executes_on_all_five_files(tmp_path: Path) -> None:
    from bojagi.domains.bio._recipes import TDC_PLAN, TDC_SEMANTICS

    expected = {
        "ames": 7278,
        "caco2_wang": 910,
        "herg": 655,
        "ld50_zhu": 7385,
        "solubility_aqsoldb": 9982,
    }
    assert len(list(TDC.glob("*.tab"))) == 5
    for stem, n in expected.items():
        path = TDC / f"{stem}.tab"
        ds = resolve_local(path, SRC)
        ref = open_tables(ds.resources[0])[0]
        table = read_table(ref)
        prof = profile(table, format=ref.format, ordered=ref.ordered, recognizers=PACK.recognizers)
        m = match_slots(TDC_PLAN, prof.structure)
        assert not isinstance(m, Mismatch), (stem, m)
        bound = bind(TDC_PLAN, m, {SlotName("y"): TDC_SEMANTICS[stem]})
        ctx = ExecContext(
            source_id="tdc",
            dataset_id=ds.id,
            resource_hash=ds.resources[0].content_hash,
            physical_rows=n,
        )
        ex = execute(bound, table, VOCAB, ctx, tmp_path / stem)
        by = {t.name: t for t in ex.tables}
        m_ = by["measurement"]
        assert m_.rows_in == n and m_.dropped_by_filter == 0 and m_.rows == n, stem
        c_ = by["compound"]
        assert c_.rows + c_.dropped_by_dedupe + c_.dropped_by_filter == n, stem
        assert ex.report.ok
        meas = pq.read_table(tmp_path / stem / by["measurement"].path).to_pydict()
        assert meas["endpoint"][0] == TDC_SEMANTICS[stem].endpoint
        assert len(set(meas["_row_id"])) == n
        unparsed = [k for k in meas["compound_key"] if k.startswith("unparsed:")]
        assert len(unparsed) == (
            2 if stem == "solubility_aqsoldb" else 0
        )  # RDKit rejects two N-oxides
        assert all(
            len(k) == 27 and k[14] == "-" for k in meas["compound_key"] if k not in unparsed
        )  # InChIKey shape
        assert (
            hashlib.sha256((tmp_path / stem / by["measurement"].path).read_bytes()).hexdigest()
            == by["measurement"].sha256
        )


def test_value_accounting_counts_nulled_rewritten_and_filled(tmp_path: Path) -> None:
    """Row accounting says how many rows a plan dropped; value accounting says what it did to the values that
    stayed: a missing marker nulled, a spelling rewritten, a blank filled. Two spellings of one number and a
    derivation (a new value by construction) are not rewrites."""
    c = lambda s: Col(slot=SlotName(s))  # noqa: E731
    plan = _plan(
        (
            _col("x", Fn(name="null_if", args=(c("a"), Lit(value="NA")))),
            _col("rel", Fn(name="normalize_relation", args=(c("r"),))),
            _col("rel_or_exact", Fn(name="coalesce", args=(c("r"), Lit(value="=")))),
            _col("n", Fn(name="cast_double", args=(c("n"),)), "double"),
            _col("tag", Fn(name="concat", args=(Lit(value="k:"), c("a")))),
        ),
        requires=(_slot("a", "text"), _slot("n", "numeric"), _slot("r", "text", optional=True)),
    )
    table = pa.table({"A": ["NA", "k", "m"], "N": ["14", "2.0", "3"], "R": ["'>'", "=", None]})
    ex = execute(_bound(plan, {"a": "A", "n": "N", "r": "R"}), table, VOCAB, _ctx(3), tmp_path)
    got = {ch.column: (ch.source, ch.nulled, ch.rewritten, ch.filled) for ch in ex.value_changes}
    assert got == {
        "x": ("a", 1, 0, 0),
        "rel": ("r", 0, 1, 0),
        "rel_or_exact": ("r", 0, 0, 1),
    }, got  # n: "14" -> 14.0 is the same number; tag: a derivation, not a rewrite
