"""Ablation conditions for L5: `raw` serves the source files as delivered, `tables` the ADP tables without their
semantics, both through the same two tools; answers are resolved and graded against the condition's own data."""

import asyncio
import importlib.util
import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from bojagi.serve._catalog import AgentError

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not (ROOT / "data" / "raw" / "tdc").exists(), reason="data/raw is absent"
)


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_raw_is_the_files_as_delivered_and_closed_to_the_file_system(onboarded) -> None:
    b = _load("eval_baselines")
    ws, _ = onboarded
    raw = b.raw_backend(ws.catalog())
    tables = {t.name: t for t in raw.list_tables()}
    assert tables['"tdc_herg"'].rows == 655, "no dedupe: the tautomer row is still there"
    chembl = {c.name: c.type for c in tables['"chembl_CHEMBL240_IC50"'].columns}
    assert chembl["standard_value"] == "VARCHAR" and "activity_id" in chembl
    assert "value_nM" not in chembl and '"measurement"' not in tables
    for bad in (
        "SELECT * FROM read_csv('/etc/hosts')",
        "DROP TABLE tdc_herg",
        "SELECT 1; SELECT 2",
    ):
        with pytest.raises(AgentError):
            raw.query_sql(bad)


def test_tables_keeps_the_names_and_drops_the_help(onboarded) -> None:
    b = _load("eval_baselines")
    ws, _ = onboarded
    cat = ws.catalog()
    plain = b.tables_backend(cat)
    names = {t.name for t in plain.list_tables()}
    assert {'"measurement"', '"compound"', '"tdc/herg"."measurement"'} <= names
    assert set(plain.tools()) == {"list_tables", "query_sql"}
    with pytest.raises(AgentError) as e:
        plain.query_sql("SELECT count(*) FROM tdc/herg.measurement")
    assert '"tdc/herg"' not in str(e.value), "no reference repair or spelling hint"
    assert cat.query_sql("SELECT count(*) FROM tdc/herg.measurement").note, (
        "the full catalog repairs it"
    )


def test_grounded_evidence_counts_only_ids_a_tool_returned() -> None:
    ev = _load("eval_agent")
    item = {"expected": {"must_cite": ["assay_chembl_id", "document_chembl_id"]}}
    answer = {"assay_chembl_id": "CHEMBL5316910", "document_chembl_id": "CHEMBL5316274"}
    seen = [
        {
            "tool": "query_sql",
            "text": '{"rows": [["CHEMBL5316910", "CHEMBL5316274"]]}',
            "error": False,
        }
    ]
    assert ev.grounded_evidence(item, answer, seen) == {
        "assay_id": "CHEMBL5316910",
        "document_id": "CHEMBL5316274",
    }
    failed = [{**seen[0], "error": True}]
    assert ev.grounded_evidence(item, answer, failed) == {}


def test_a_raw_run_sees_two_tools_and_is_graded_on_the_raw_data(onboarded) -> None:
    ev = _load("eval_agent")
    ws, _ = onboarded
    spec = json.loads(ev.eval_run.EXPECTED.read_text())
    item = next(i for i in spec["items"] if i["id"] == "S2-02")
    seen_tools: list[set[str]] = []
    answer_sql = (
        "SELECT activity_id FROM chembl_CHEMBL240_IC50 "
        "WHERE standard_type = 'IC50' AND standard_units IS NOT NULL AND standard_units <> 'nM'"
    )

    def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen_tools.append({t.name for t in info.function_tools})
        if sum(isinstance(m, ModelResponse) for m in messages) == 0:
            return ModelResponse(parts=[ToolCallPart("query_sql", {"sql": answer_sql})])
        return ModelResponse(parts=[TextPart(json.dumps({"answer_sql": answer_sql}))])

    recs = asyncio.run(
        ev.run_eval(
            FunctionModel(model),
            [item],
            root=ws.store.root,
            repeat=1,
            cap=5,
            timeout=120,
            catalog=ws.catalog(),
            condition="raw",
        )
    )
    assert seen_tools[0] == {"list_tables", "query_sql"}
    rec = recs[0]
    assert rec["error"] is None and rec["tools"] == ["query_sql"]
    assert rec["status"] == "pass", rec[
        "grade"
    ]  # the 16 non-nM records, found in the raw activity table


def test_grader_reads_a_number_in_a_text_column_as_that_number() -> None:
    """The raw condition serves ChEMBL's standard_value as VARCHAR; "0.021" answers 0.021."""
    spec = importlib.util.spec_from_file_location("grade", ROOT / "eval" / "grade.py")
    assert spec and spec.loader
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    item = {"expected": {"type": "number", "value": 0.021}}
    assert g.grade(item, {"value": "0.021"})["status"] == "pass"
    assert g.grade(item, {"value": "0.0210"})["status"] == "pass"
    assert g.grade(item, {"value": "abc"})["status"] == "fail"
    assert (
        g.grade({"expected": {"type": "number", "value": 16}}, {"value": "16"})["status"] == "pass"
    )


def test_compare_pairs_runs_by_question_and_reports_ci_and_mcnemar() -> None:
    cmp = _load("eval_compare")

    def run(model: str, statuses: dict[str, list[bool]], cost: float = 0.01) -> dict:
        recs = [
            {
                "id": q,
                "repeat": i + 1,
                "status": "pass" if ok else "fail",
                "failure_class": None if ok else "format",
                "cost_usd": cost,
                "tokens": {"input": 100},
            }
            for q, oks in statuses.items()
            for i, ok in enumerate(oks)
        ]
        return {"model": model, "condition": "raw", "records": recs}

    a = run("m", {"Q1": [True, True, False], "Q2": [False, False, False], "Q3": [True, True, True]})
    b = run("m", {"Q1": [True, True, True], "Q2": [True, True, False], "Q3": [True, True, True]})
    c = cmp.compare(a, b)
    assert c["questions"] == 3 and c["a"]["passed"] == 5 and c["b"]["passed"] == 8
    assert c["per_question"]["Q2"] == {"a": 0.0, "b": pytest.approx(2 / 3)}
    assert c["mcnemar"] == {"a_pass_b_fail": 0, "a_fail_b_pass": 3, "p": 0.25}
    assert c["ci95"][0] <= c["mean_diff_b_minus_a"] <= c["ci95"][1]
    assert cmp.mcnemar_exact(0, 0) == 1.0 and cmp.mcnemar_exact(5, 5) == 1.0
    assert cmp.mcnemar_exact(0, 8) == pytest.approx(2 / 256)
    assert c["b"]["usd_per_pass"] == pytest.approx(0.09 / 8, abs=1e-4)
    assert "exact p = 0.25" in cmp.render(c)
