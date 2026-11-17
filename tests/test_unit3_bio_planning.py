"""Bio pack, planning compiler, plan cache and the ADR-003 gate, on the real pilot files."""

import json
import shutil
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pydantic import ValidationError
from rdkit import Chem

from bojagi._types import ContentHash, DatasetId, SlotName
from bojagi.domains.bio import PACK
from bojagi.domains.bio._chem import canonical_smiles, inchikey
from bojagi.domains.bio._recipes import CHEMBL_PLAN, TDC_PLAN, TDC_SEMANTICS
from bojagi.formats import open_tables, read_table
from bojagi.plan import ExecContext, Mismatch, Origin, Trust, execute, match_slots
from bojagi.planning import (
    Compiled,
    Compiler,
    Disclosed,
    DisclosurePolicy,
    Gate,
    GenericPlanner,
    PlanRequest,
    PlanStore,
    Sink,
    Tier,
)
from bojagi.sources import AccessClass, Dataset, Resource, Source, resolve_local
from bojagi.store import Store
from bojagi.structure import Fingerprint, Profile, profile
from bojagi.workspace import Workspace

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"
CHEMBL = ROOT / "data" / "raw" / "chembl" / "CHEMBL240_IC50"
needs_raw = pytest.mark.skipif(not TDC.exists(), reason="data/raw is absent")


def _load(path: Path, source: str):
    ds = resolve_local(path, PACK.source(source))
    ref = open_tables(ds.resources[0])[0]
    table = read_table(ref)
    prof = profile(table, format=ref.format, ordered=ref.ordered, recognizers=PACK.recognizers)
    return ds, table, prof


def _events(ws: Workspace) -> list[dict]:
    return [json.loads(line) for line in ws.store.events_path.read_text().splitlines()]


# ---- chemistry vocabulary --------------------------------------------------------------------------------
def test_inchikey_and_canonical_smiles() -> None:
    aspirin = "CC(=O)Oc1ccccc1C(=O)O"
    assert inchikey(aspirin) == "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"
    assert inchikey("OC(=O)c1ccccc1OC(C)=O") == inchikey(aspirin)
    assert canonical_smiles("OC(=O)c1ccccc1OC(C)=O") == canonical_smiles(aspirin)
    assert inchikey("not a molecule") is None and inchikey(None) is None
    assert Chem.MolFromSmiles(canonical_smiles(aspirin) or "") is not None


# ---- the five TDC files: one plan, five meanings ----------------------------------------------------------
@needs_raw
def test_five_tdc_files_cost_one_planner_compile_and_four_cache_hits(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    compiled: dict[str, Compiled] = {}
    for p in sorted(TDC.glob("*.tab")):
        ds, table, prof = _load(p, "tdc")
        compiled[p.stem] = ws.compiler.compile(ds, prof, table)

    events = _events(ws)
    kinds = Counter(e["event"] for e in events)
    assert kinds["plan_new"] == 1 and kinds["plan_hit"] == 4
    assert "llm_call" not in kinds
    assert [e["planner"] for e in events if e["event"] == "plan_new"] == ["rules"]
    assert [c.from_cache for c in compiled.values()] == [False, True, True, True, True]
    assert len({c.bound.plan.hash for c in compiled.values()}) == 1
    assert len({e["key"] for e in events if e["event"].startswith("plan_")}) == 1

    expect = {
        "herg": ("herg_blocker", "binary", None, "none"),
        "ames": ("ames_mutagenicity", "binary", None, "none"),
        "caco2_wang": ("caco2_permeability", "continuous", "log10(cm/s)", "log10"),
        "solubility_aqsoldb": ("aqueous_solubility", "continuous", "log10(mol/L)", "log10"),
        "ld50_zhu": ("ld50_acute_toxicity", "continuous", "-log10(mol/kg)", "neglog10"),
    }
    for stem, (endpoint, vkind, unit, transform) in expect.items():
        sem = compiled[stem].bound.binding.semantics[SlotName("y")]
        assert (sem.endpoint, sem.value_kind, sem.unit, sem.transform) == (
            endpoint,
            vkind,
            unit,
            transform,
        )
        assert sem.trust is Trust.INFERRED, (
            "TDC meanings stay INFERRED until a domain owner curates them"
        )
    assert compiled["herg"].bound.binding.semantics[SlotName("y")].target == "CHEMBL240"
    assert compiled["ld50_zhu"].bound.binding.columns == {"smiles": "X", "label": "ID", "y": "Y"}


@needs_raw
def test_meaning_reaches_the_published_rows_not_just_the_binding(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    for stem in ("herg", "caco2_wang"):
        ds, table, prof = _load(TDC / f"{stem}.tab", "tdc")
        c = ws.compiler.compile(ds, prof, table)
        ctx = ExecContext(
            source_id="tdc", dataset_id=ds.id, resource_hash=ds.resources[0].content_hash
        )
        execute(c.bound, table, ws.vocab, ctx, tmp_path / stem)
        m = pq.read_table(tmp_path / stem / "tables/measurement.parquet").to_pydict()
        assert set(m["endpoint"]) == {TDC_SEMANTICS[stem].endpoint}
        assert set(m["value_kind"]) == {TDC_SEMANTICS[stem].value_kind}
        assert set(m["unit"]) == {TDC_SEMANTICS[stem].unit}
        assert set(m["value_nM"]) == {None}, "a log or a class label is never converted to nM"


@needs_raw
def test_unknown_tdc_file_publishes_generic_and_never_invents_a_meaning(tmp_path: Path) -> None:
    unknown = tmp_path / "tox21.tab"
    shutil.copy(TDC / "herg.tab", unknown)
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    ds, table, prof = _load(unknown, "tdc")
    c = ws.compiler.compile(ds, prof, table)
    assert c.origin.planner == "generic" and c.bound.binding.semantics == {}
    assert c.bound.plan.outputs[0].name == "data" and c.bound.plan.outputs[0].conforms_to is None
    ctx = ExecContext(source_id="tdc", dataset_id=ds.id, resource_hash=ds.resources[0].content_hash)
    ex = execute(c.bound, table, ws.vocab, ctx, tmp_path / "out")
    assert ex.tables[0].rows == table.num_rows and ex.report.ok


# ---- the TDC plan on ChEMBL, and ChEMBL via its recipe ---------------------------------------------------
@needs_raw
def test_tdc_plan_is_refused_on_the_chembl_table_because_the_label_slot_is_ambiguous() -> None:
    _, _, prof = _load(CHEMBL / "page_0000000.json", "chembl")
    m = match_slots(TDC_PLAN, prof.structure)
    assert isinstance(m, Mismatch)
    assert m.slot == "label" and m.reason.startswith("ambiguous: ")
    assert "standard_type" in m.reason  # a free-text column among many; not guessed


@needs_raw
def test_bucket_proposes_but_the_slot_match_refuses_a_wrongly_cached_plan(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    ds, table, prof = _load(CHEMBL / "page_0000000.json", "chembl")
    ws.compiler.plans.put(
        Fingerprint.of(prof.structure), TDC_PLAN, Origin(planner="test", created_at="t")
    )
    c = ws.compiler.compile(ds, prof, table)
    kinds = [e["event"] for e in _events(ws)]
    assert "plan_hit" not in kinds and kinds.count("plan_new") == 1
    assert c.origin.planner == "rules" and not c.from_cache
    assert c.bound.plan.hash == CHEMBL_PLAN.hash


@needs_raw
def test_chembl_compiles_via_its_recipe_and_rules_hold_on_all_19130_rows(tmp_path: Path) -> None:
    pages = sorted(CHEMBL.glob("page_*.json"))
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    ds, table0, prof = _load(pages[0], "chembl")
    c = ws.compiler.compile(ds, prof, table0)
    assert c.origin.planner == "rules" and c.bound.plan.hash == CHEMBL_PLAN.hash
    assert c.bound.binding.columns["standard_value"] == "standard_value"

    raw = [r for p in pages for r in json.loads(p.read_text())["activities"]]
    table = pa.concat_tables(
        [
            read_table(open_tables(resolve_local(p, PACK.source("chembl")).resources[0])[0])
            for p in pages
        ],
        promote_options="permissive",
    )
    assert table.num_rows == len(raw) == 19130
    ctx = ExecContext(
        source_id="chembl", dataset_id=ds.id, resource_hash="cd" * 32, physical_rows=19130
    )
    ex = execute(c.bound, table, ws.vocab, ctx, tmp_path / "out")
    assert ex.report.ok

    kept = raw  # every row names its compound by ChEMBL id, so none is dropped
    m = pq.read_table(tmp_path / "out/tables/measurement.parquet").to_pydict()
    w = next(t for t in ex.tables if t.name == "measurement")
    assert w.rows == len(kept) and w.rows_in == 19130 and w.dropped_by_filter == 0

    def want_rel(r: dict) -> str | None:
        return None if r["standard_value"] is None else (r["standard_relation"] or None)

    rel_out = Counter(m["relation"])
    assert rel_out == Counter(want_rel(r) for r in kept)
    assert (
        rel_out[None] == 2016 + 6
        and sum(v for k, v in rel_out.items() if k not in ("=", None)) > 4000
    )
    assert set(rel_out) <= {"=", "<", "<=", ">", ">=", "~", None}

    by_id = {str(r["activity_id"]): r for r in kept}
    for rid, unit, value, nm, rel, comment, key in zip(
        m["record_id"],
        m["unit"],
        m["value"],
        m["value_nM"],
        m["relation"],
        m["activity_comment"],
        m["compound_key"],
        strict=True,
    ):
        src = by_id[rid]
        want = None if src["standard_value"] is None else float(src["standard_value"])
        assert (unit, value) == (src["standard_units"], want)
        assert (nm == value) if unit == "nM" else (nm is None)
        assert rel == want_rel(src)
        assert comment == ((src["activity_comment"] or "").strip() or None)
        assert key == f"chembl:{src['molecule_chembl_id']}" or not key.startswith("chembl:")

    no_structure = [r for r in kept if not r["canonical_smiles"]]
    assert no_structure and all(
        k.startswith("chembl:")
        for rid, k in zip(m["record_id"], m["compound_key"], strict=True)
        if not by_id[rid]["canonical_smiles"]
    )
    non_molar = Counter(
        r["standard_units"] for r in kept if r["standard_units"] not in ("nM", None)
    )
    assert non_molar["ug.mL-1"] > 0
    assert {u.unit: u.rows for u in ex.unconverted if u.column == "value_nM"} == dict(non_molar)
    assert all(
        m["unit"][i] == "ug.mL-1" and m["value_nM"][i] is None
        for i in range(len(m["unit"]))
        if m["unit"][i] == "ug.mL-1"
    )
    assert set(m["endpoint"]) == {"ic50"} and set(m["target_id"]) == {"CHEMBL240"}
    assert all(r.startswith("cdcdcdcdcdcd:") for r in m["_row_id"])


# ---- plan store ------------------------------------------------------------------------------------------
@needs_raw
def test_plan_files_are_write_once(tmp_path: Path) -> None:
    store = Store(tmp_path)
    plans = PlanStore(store)
    _, _, prof = _load(TDC / "herg.tab", "tdc")
    fp = Fingerprint.of(prof.structure)
    assert plans.put(fp, TDC_PLAN, Origin(planner="rules", created_at="1")) is True
    assert plans.put(fp, TDC_PLAN, Origin(planner="llm", created_at="2")) is False
    [(plan, origin)] = plans.candidates(fp)
    assert plan.hash == TDC_PLAN.hash and origin.planner == "rules"
    assert not list((tmp_path / "plans").rglob("*.tmp"))


# ---- ADR-003 gate ----------------------------------------------------------------------------------------
def _small_profile() -> tuple[Profile, Dataset]:
    table = pa.table(
        {
            "who": ["user@example.org", "010-1234-5678", "900101-1234567", "plain"] * 3,
            "n": ["1", "2", "3", "4"] * 3,
        }
    )
    prof = profile(table, format="delimited", ordered=True, recognizers=())
    src = Source(id="kbds", title="k", access=AccessClass.RESTRICTED)
    res = Resource(uri="file:///x", size_bytes=1, content_hash=ContentHash("0" * 64))
    ds = Dataset(id=DatasetId("kbds/x"), source=src, title="x", resources=(res,))
    return prof, ds


def test_gate_caps_restricted_data_at_d1_for_external_sinks_and_strips_cell_values(
    tmp_path: Path,
) -> None:
    prof, ds = _small_profile()
    gate = Gate(DisclosurePolicy(), tmp_path / "events.jsonl")
    ext = Sink(name="anthropic", locality="external")
    view = gate.disclose(ds.card(), prof, ext, Tier.D2_SAMPLE)
    assert view.tier is Tier.D1_STRUCTURE and view.sample is None and view.structure is not None
    assert all(c.top_values == () for c in view.structure.columns), "D1 carries no cell values"
    local = gate.disclose(ds.card(), prof, Sink(name="ollama", locality="local"), Tier.D2_SAMPLE)
    assert local.tier is Tier.D2_SAMPLE and local.sample is not None
    audit = [json.loads(x) for x in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert [(a["sink"], a["wanted"], a["granted"]) for a in audit] == [
        ("anthropic", 2, 1),
        ("ollama", 2, 2),
    ]


def test_gate_masks_pii_in_samples_and_top_values(tmp_path: Path) -> None:
    prof, ds = _small_profile()
    public = ds.card().model_copy(update={"access": AccessClass.PUBLIC})
    view = Gate(DisclosurePolicy(), tmp_path / "e.jsonl").disclose(
        public, prof, Sink(name="anthropic", locality="external"), Tier.D2_SAMPLE
    )
    assert view.sample is not None and view.structure is not None
    cells = {c for row in view.sample.rows for c in row}
    assert {"<email>", "<phone>", "<rrn>", "plain"} <= cells
    assert not any("@" in c or "1234567" in c for c in cells)
    tops = {v for c in view.structure.columns for v, _ in c.top_values}
    assert not any("@" in v or "1234567" in v for v in tops)


def test_disclosed_cannot_be_forged() -> None:
    prof, ds = _small_profile()
    with pytest.raises(ValidationError, match=r"only be created by Gate\.disclose"):
        Disclosed(tier=Tier.D1_STRUCTURE, card=ds.card(), structure=prof.structure, mint=object())


@needs_raw
def test_a_planner_on_restricted_data_never_receives_more_than_the_gate_granted(
    tmp_path: Path,
) -> None:
    seen: list[PlanRequest] = []

    class Spy:
        id, max_tier, sink = "spy", Tier.D3_RAW, Sink(name="spy", locality="external")
        deterministic = False

        def propose(self, req: PlanRequest):
            seen.append(req)
            return None

    store = Store(tmp_path / ".airt")
    gate = Gate(DisclosurePolicy(), store.events_path)
    generic = GenericPlanner(TDC_PLAN.pack)
    comp = Compiler(
        pack=PACK,
        vocab=PACK.vocabulary(),
        gate=gate,
        planners=[Spy(), generic],
        resolvers=[],
        plans=PlanStore(store),
        store=store,
    )
    ds, table, prof = _load(
        TDC / "herg.tab", "kbds"
    )  # same bytes, declared as restricted K-BDS data
    comp.compile(ds, prof, table)
    assert [r.view.tier for r in seen] == [Tier.D1_STRUCTURE]
    assert seen[0].view.sample is None


@needs_raw
def test_a_plan_cached_under_an_older_pack_version_is_never_reused(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    ds, table, prof = _load(TDC / "herg.tab", "tdc")
    old = TDC_PLAN.model_copy(update={"pack": TDC_PLAN.pack.model_copy(update={"version": "0"})})
    ws.compiler.plans.put(
        Fingerprint.of(prof.structure), old, Origin(planner="rules", created_at="t0")
    )

    compiled = ws.compiler.compile(ds, prof, table)

    kinds = [e["event"] for e in _events(ws)]
    assert "plan_stale" in kinds and "plan_hit" not in kinds, kinds
    assert compiled.bound.plan.pack.version == PACK.version


def test_a_rule_plan_edited_without_a_version_bump_is_not_served_from_cache(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    ds, table, prof = _load(TDC / "herg.tab", "tdc")
    edited = TDC_PLAN.model_copy(
        update={
            "outputs": tuple(o.model_copy(update={"merge": "dedupe"}) for o in TDC_PLAN.outputs)
        }
    )
    assert edited.hash != TDC_PLAN.hash and edited.pack == TDC_PLAN.pack
    ws.compiler.plans.put(
        Fingerprint.of(prof.structure), edited, Origin(planner="rules", created_at="t0")
    )

    compiled = ws.compiler.compile(ds, prof, table)

    kinds = [e["event"] for e in _events(ws)]
    assert "plan_stale" in kinds and "plan_hit" not in kinds, kinds
    assert compiled.bound.plan.hash == TDC_PLAN.hash


def test_a_generic_plan_cached_before_a_recipe_existed_gives_way_to_the_recipe(
    tmp_path: Path,
) -> None:
    store = Store(tmp_path / ".airt")
    gate = Gate(DisclosurePolicy(), store.events_path)
    ds, table, prof = _load(TDC / "herg.tab", "tdc")
    generic_only = Compiler(
        pack=PACK,
        vocab=PACK.vocabulary(),
        gate=gate,
        planners=[GenericPlanner(TDC_PLAN.pack)],
        resolvers=[],
        plans=PlanStore(store),
        store=store,
    )
    assert generic_only.compile(ds, prof, table).origin.planner == "generic"
    ws = Workspace(tmp_path / ".airt", pack=PACK)

    compiled = ws.compiler.compile(ds, prof, table)

    assert compiled.bound.plan.hash == TDC_PLAN.hash
    assert "plan_stale" in [e["event"] for e in _events(ws)]


def test_an_unchanged_rule_plan_is_still_a_cache_hit(tmp_path: Path) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    ds, table, prof = _load(TDC / "herg.tab", "tdc")
    ws.compiler.compile(ds, prof, table)

    again = ws.compiler.compile(ds, prof, table)

    assert again.from_cache and [e["event"] for e in _events(ws)][-1] == "plan_hit"
