"""ADP publish, readiness and the store, on the real pilot files."""

import dataclasses
import json
import shutil
import time
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from bojagi.adp import ARL, GateStatus, assess, open_adp
from bojagi.domains.bio import PACK
from bojagi.workspace import Outcome, Workspace

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"
CHEMBL = ROOT / "data" / "raw" / "chembl" / "CHEMBL240_IC50"
needs_raw = pytest.mark.skipif(not TDC.exists(), reason="data/raw is absent")


def _snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Everything the workspace holds except the append-only event log."""
    return {
        str(p.relative_to(root)): (p.stat().st_mtime_ns, p.stat().st_size)
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name != "events.jsonl"
    }


@needs_raw
def test_all_six_datasets_onboard_with_derived_readiness(onboarded) -> None:
    ws, results = onboarded
    assert [r.outcome for r in results] == [Outcome.BUILT] * 6
    by_id = {r.dataset_id: r for r in results}
    assert set(by_id) == {
        "tdc/herg",
        "tdc/ames",
        "tdc/caco2_wang",
        "tdc/ld50_zhu",
        "tdc/solubility_aqsoldb",
        "chembl/CHEMBL240_IC50",
    }
    assert by_id["chembl/CHEMBL240_IC50"].arl == ARL.L3_TRUSTED
    assert all(by_id[d].arl == ARL.L2_CONFORMED for d in by_id if d.startswith("tdc/"))
    assert any("semantics_curated" in a for a in by_id["tdc/herg"].attention)
    for _, bid in ws.store.current_builds():
        adp = open_adp(ws.store.build_dir(bid))
        assert assess(adp) == adp.readiness
        assert (ws.store.build_dir(bid) / "SKILL.md").read_text().startswith("# ")


@needs_raw
def test_chembl_directory_is_one_dataset_of_twenty_resources(onboarded) -> None:
    ws, results = onboarded
    r = next(x for x in results if x.dataset_id == "chembl/CHEMBL240_IC50")
    adp = open_adp(ws.store.build_dir(r.build_id))
    assert len(adp.provenance.resources) == 20
    assert sum(x.rows for x in adp.provenance.resources) == 19130
    m = next(t for t in adp.tables if t.name == "measurement")
    assert m.rows_in == 19130 and m.rows == 19130 and m.dropped_by_filter == 0
    rows = pq.read_table(ws.store.build_dir(r.build_id) / m.path, columns=["_row_id"]).to_pydict()
    assert len({x.split(":")[0] for x in rows["_row_id"]}) == 1
    value = next(c for c in m.columns if c.name == "value_nM")
    assert value.unit == "nM" and {x.source_column for x in value.lineage} == {
        "standard_value",
        "standard_units",
    }
    rel = next(c for c in m.columns if c.name == "relation")
    assert (
        rel.top_values and sum(n for _, n in rel.top_values) == m.rows - 2016 - 6
    )  # relation is NULL without a value, and on the 6 rows whose source states none


@needs_raw
def test_dictionary_resolves_unit_from_the_semantic_binding(onboarded) -> None:
    ws, results = onboarded
    r = next(x for x in results if x.dataset_id == "tdc/caco2_wang")
    adp = open_adp(ws.store.build_dir(r.build_id))
    m = next(t for t in adp.tables if t.name == "measurement")
    assert next(c for c in m.columns if c.name == "value").unit == "log10(cm/s)"
    assert next(c for c in m.columns if c.name == "value").lineage[0].source_column == "Y"
    assert adp.provenance.plan.hash == adp.provenance.plan_hash
    assert adp.provenance.binding.columns["y"] == "Y"


@needs_raw
def test_second_onboard_is_reused_and_writes_nothing(onboarded) -> None:
    ws, _ = onboarded
    before = _snapshot(ws.store.root)
    events_before = ws.store.events_path.read_text().count("\n")
    time.sleep(0.05)
    again = ws.onboard_many(sorted(TDC.glob("*.tab")), source="tdc")
    again.append(ws.onboard(CHEMBL, source="chembl"))
    assert [r.outcome for r in again] == [Outcome.REUSED] * 6
    assert _snapshot(ws.store.root) == before
    assert ws.store.events_path.read_text().count("\n") > events_before  # only the log grows


@needs_raw
def test_crash_after_staging_keeps_previous_current_and_retry_converges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import bojagi.workspace as wsmod

    src = tmp_path / "herg.tab"
    shutil.copy(TDC / "herg.tab", src)
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    first = ws.onboard(src, source="tdc")
    pointer = tmp_path / ".airt" / "datasets" / "tdc" / "herg.current"
    assert pointer.read_text() == first.build_id

    lines = src.read_text().splitlines()
    src.write_text("\n".join(lines[:-1]) + "\n")  # a new version of the same dataset

    real = wsmod.publish

    def crash(*a, **k):
        real(*a, **k)
        raise RuntimeError("power cut after staging")

    monkeypatch.setattr(wsmod, "publish", crash)
    with pytest.raises(RuntimeError, match="power cut"):
        ws.onboard(src, source="tdc")
    assert pointer.read_text() == first.build_id
    assert not list((tmp_path / ".airt" / "builds").glob("*.partial"))
    assert ws.catalog().tools()  # the previous version still opens

    monkeypatch.setattr(wsmod, "publish", real)
    second = ws.onboard(src, source="tdc")
    assert second.outcome is Outcome.BUILT and second.build_id != first.build_id
    assert pointer.read_text() == second.build_id
    assert ws.onboard(src, source="tdc").outcome is Outcome.REUSED


@needs_raw
def test_open_adp_refuses_a_manifest_whose_readiness_was_edited(onboarded, tmp_path: Path) -> None:
    ws, results = onboarded
    r = next(x for x in results if x.dataset_id == "tdc/herg")
    copy = tmp_path / "b"
    shutil.copytree(ws.store.build_dir(r.build_id), copy)
    doc = json.loads((copy / "manifest.json").read_text())
    doc["readiness"]["level"] = 3
    (copy / "manifest.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="disagrees with derived readiness"):
        open_adp(copy)


@needs_raw
def test_stale_example_fails_the_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bojagi.adp._publish import StaleExample
    from bojagi.domains.bio import _recipes
    from bojagi.plan import ExampleQuery

    stale = ExampleQuery(question="stale", sql="SELECT no_such_col FROM measurement")
    measurement = _recipes.TDC_PLAN.outputs[1].model_copy(update={"examples": (stale,)})
    plan = _recipes.TDC_PLAN.model_copy(
        update={"outputs": (_recipes.TDC_PLAN.outputs[0], measurement)}
    )
    monkeypatch.setattr(_recipes, "TDC_PLAN", plan)
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    with pytest.raises(StaleExample, match="stale"):
        ws.onboard(TDC / "herg.tab", source="tdc")
    assert not list((tmp_path / ".airt" / "builds").glob("*"))
    assert not list((tmp_path / ".airt" / "datasets").rglob("*.current"))


def test_gates_with_nothing_to_check_are_not_applicable_not_passed(tmp_path: Path) -> None:
    no_recipes = dataclasses.replace(PACK, recipes=())  # the generic planner takes the file
    ws = Workspace(tmp_path / ".airt", pack=no_recipes)

    r = ws.onboard(TDC / "herg.tab", source="tdc")

    adp = open_adp(ws.store.build_dir(r.build_id))
    status = {g.name: g.status for g in adp.readiness.gates}
    assert status["value_columns_have_meaning"] is GateStatus.NOT_APPLICABLE
    assert status["semantics_curated"] is GateStatus.NOT_APPLICABLE
    assert status["examples_execute"] is GateStatus.NOT_APPLICABLE
    assert status["conformed_to_target"] is GateStatus.FAILED
    assert adp.readiness.level is ARL.L1_TYPED
    assert all(
        not item.startswith(("semantics_curated", "examples_execute"))
        for item in adp.readiness.open_items
    )


@needs_raw
def test_value_accounting_reaches_the_manifest_and_the_card(onboarded) -> None:
    ws, results = onboarded
    r = next(x for x in results if x.dataset_id == "chembl/CHEMBL240_IC50")
    adp = open_adp(ws.store.build_dir(r.build_id))
    m = next(t for t in adp.tables if t.name == "measurement")
    col = {c.name: c for c in m.columns}
    assert col["relation"].changed is None, (
        "the source's relation is kept as stated: nothing nulled or filled"
    )
    nm = col["value_nM"].changed
    assert nm is not None and (nm.nulled, nm.rewritten, nm.filled) == (16, 0, 0)
    assert nm.nulled == sum(u.rows for u in adp.provenance.unconverted)
    card = (ws.store.build_dir(r.build_id) / "SKILL.md").read_text()
    assert "Values the plan changed" in card and "`value_nM` from `standard_value`" in card


@needs_raw
def test_an_attached_evaluation_is_the_only_way_to_l4_and_a_rebuild_starts_without_it(
    onboarded,
) -> None:
    from bojagi.adp import Evaluation, attach_evaluation

    ws, results = onboarded
    r = next(x for x in results if x.dataset_id == "chembl/CHEMBL240_IC50")
    build = ws.store.build_dir(r.build_id)
    before = (build / "manifest.json").read_bytes()
    base = open_adp(build)
    assert int(base.readiness.level) == 3 and base.evaluation is None
    l4 = next(g for g in base.readiness.gates if g.name == "agent_scenarios_pass")
    assert l4.status is GateStatus.NOT_APPLICABLE

    def ev(passed: int, runs: int = 33, questions: int = 6, build_id=r.build_id) -> Evaluation:
        return Evaluation(
            build_id=build_id,
            dataset_id=r.dataset_id,
            model="openai:test",
            condition="full",
            ran_at="2026-11-07T00:00:00+00:00",
            run_file="eval/runs/x.json",
            questions=questions,
            runs=runs,
            passed=passed,
        )

    adp = attach_evaluation(build, ev(31))
    assert int(adp.readiness.level) == 4 and adp.evaluation is not None
    assert (build / "manifest.json").read_bytes() == before, "the build itself is untouched"
    assert "Agent evaluation: 31/33" in (build / "SKILL.md").read_text()
    assert int(open_adp(build).readiness.level) == 4, "re-opening reads the sidecar"

    adp = attach_evaluation(build, ev(25))
    gate = next(g for g in adp.readiness.gates if g.name == "agent_scenarios_pass")
    assert (
        int(adp.readiness.level) == 3 and gate.status is GateStatus.FAILED and "76%" in gate.detail
    )
    assert "agent_scenarios_pass" in adp.readiness.open_items[0]

    adp = attach_evaluation(build, ev(33, questions=2))
    assert int(adp.readiness.level) == 3, "two questions are no evidence about a dataset"

    with pytest.raises(ValueError, match="evaluation is for build"):
        attach_evaluation(build, ev(33, build_id="other"))
    (build / "evaluation.json").write_text(ev(33, build_id="other").model_dump_json())
    assert open_adp(build).evaluation is None, "a sidecar for another build is ignored"
    (build / "evaluation.json").unlink()
