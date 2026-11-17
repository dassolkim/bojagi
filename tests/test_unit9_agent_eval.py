"""L5 harness without Ollama: a pydantic-ai FunctionModel plays the LLM, the bojagi MCP server runs for real over stdio.
It proves the plumbing (MCP toolset, tool-call cap, answer parsing, shared grading, failure classes), not model quality."""

import asyncio
import importlib.util
import json
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"
CH = '"chembl/CHEMBL240_IC50"'

pytestmark = pytest.mark.skipif(not TDC.exists(), reason="data/raw is absent")


def _harness():
    spec = importlib.util.spec_from_file_location("eval_agent", ROOT / "scripts" / "eval_agent.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sql(q: str) -> ToolCallPart:
    return ToolCallPart("query_sql", {"sql": q})


def _say(text: str) -> ModelResponse:
    return ModelResponse(parts=[TextPart(text)])


def _scripted(plans: dict[str, list]):
    """Each question id maps to the model turns to play, in order. A turn is a list of tool calls or a text answer."""
    questions = {
        i["id"]: i["question"]
        for i in json.loads((ROOT / "eval" / "v0" / "expected.json").read_text())["items"]
    }

    def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        first = messages[0]
        assert isinstance(first, ModelRequest)
        prompt = " ".join(str(getattr(p, "content", "")) for p in first.parts)
        qid = next(q for q, text in questions.items() if text in prompt)
        step = sum(isinstance(m, ModelResponse) for m in messages)
        turns = plans[qid]
        turn = turns[min(step, len(turns) - 1)]
        return _say(turn) if isinstance(turn, str) else ModelResponse(parts=turn)

    return FunctionModel(model)


def test_scripted_model_through_the_real_mcp_server(onboarded) -> None:
    ev = _harness()
    ws, _ = onboarded
    spec = json.loads(ev.eval_run.EXPECTED.read_text())
    plans = {
        "S2-03": [
            [_sql(f"SELECT count(*) FROM {CH}.measurement WHERE value IS NULL")],
            'Done. {"answer": 2016}',
        ],
        "S2-01": [[_sql(f"SELECT count(*) FROM {CH}.measurement")], '{"answer": 19130}'],
        "S3-01": ['{"answer": {"blockers": 1, "total": 2}}'],
        "S3-02": [[_sql("SELEC 1")], '{"answer": 1}'],
        "S3-03": ['{"answer": 3896}'],
        "S2-02": ["I could not find it."],
        "S3-04": [[_sql("SELECT 1")]],
        "S1-02": [[_sql("SELEC 1")]],  # the same broken call again and again: retries run out
    }
    items = [i for i in spec["items"] if i["id"] in plans]
    recs = asyncio.run(
        ev.run_eval(
            _scripted(plans),
            items,
            root=ws.store.root,
            repeat=1,
            cap=5,
            timeout=120,
            catalog=ws.catalog(),
            system="You answer questions about data products.",
        )
    )
    got = {r["id"]: r for r in recs}

    ok = got["S2-03"]
    assert (ok["status"], ok["failure_class"], ok["tools"]) == ("pass", None, ["query_sql"])
    assert ok["tokens"]["requests"] == 2 and ok["latency_s"] >= 0

    assert got["S2-01"]["failure_class"] == "censor_misread"  # never filtered on `relation`
    assert got["S3-01"]["failure_class"] == "hallucination"  # an answer with no tool call
    assert got["S3-02"]["failure_class"] == "sql_error" and got["S3-02"]["sql_errors"] == 1
    ungrounded = got["S3-03"]  # the right number, but no tool call stands behind it
    assert (ungrounded["grade"]["status"], ungrounded["status"]) == ("pass", "fail")
    assert ungrounded["failure_class"] == "hallucination"
    assert got["S2-02"]["failure_class"] == "format"
    assert got["S1-02"]["failure_class"] == "sql_error" and "max retries" in got["S1-02"]["error"]
    # cap counts tool-calling turns; the turn that crosses it still runs
    assert got["S3-04"]["failure_class"] == "cap_exceeded" and got["S3-04"]["tool_calls"] == 6


def test_parse_final_takes_the_last_json_object_with_an_answer() -> None:
    ev = _harness()
    assert ev.parse_final('x {"a": 1} y {"answer": 2} z {"answer": 3}') == {"answer": 3}
    assert ev.parse_final('```json\n{"answer_sql": "SELECT 1"}\n```') == {"answer_sql": "SELECT 1"}
    assert ev.parse_final("no json here") is None


def test_budget_stops_new_runs_and_parallel_runs_keep_question_order(onboarded) -> None:
    ev = _harness()
    ws, _ = onboarded
    spec = json.loads(ev.eval_run.EXPECTED.read_text())
    plans = {
        "S2-03": [
            [_sql(f"SELECT count(*) FROM {CH}.measurement WHERE value IS NULL")],
            '{"answer": 2016}',
        ],
        "S3-03": ['{"answer": 1}'],
    }
    items = [i for i in spec["items"] if i["id"] in plans]
    common = dict(root=ws.store.root, cap=5, timeout=120, catalog=ws.catalog(), system="Answer.")
    pricey = (1e6, 1e6, 1e6)  # USD per 1M tokens: one request already costs more than the budget
    capped = asyncio.run(
        ev.run_eval(_scripted(plans), items, repeat=2, price=pricey, max_usd=0.01, **common)
    )
    assert len(capped) == 1 and capped[0]["cost_usd"] > 0.01
    both = asyncio.run(
        ev.run_eval(
            _scripted(plans), items, repeat=2, concurrency=3, for_model="openai:gpt-4o", **common
        )
    )
    assert [(r["id"], r["repeat"]) for r in both] == [
        (i["id"], rep) for i in items for rep in (1, 2)
    ]
    assert {r["cost_usd"] for r in both} == {0.0}
    assert all(r["tokens"]["cache_read"] is not None for r in both)
    assert both[0]["status"] == "pass", (
        "the audited tools of an external-model server answer over MCP"
    )
    log = ws.store.events_path.read_text()
    assert '"sink": "openai:gpt-4o"' in log and '"tool": "query_sql"' in log


def test_price_override_and_local_models_cost_nothing() -> None:
    from bojagi.serve.models import ModelSpec

    ev = _harness()
    assert ev.price_of(ModelSpec.parse("openai:gpt-sol"), "1.25,10") == (1.25, 10.0, 1.25)
    assert ev.price_of(ModelSpec.parse("ollama:qwen3.5:4b"), None) == (0.0, 0.0, 0.0)
    with pytest.raises(SystemExit):
        ev.price_of(ModelSpec.parse("openai:x"), "1")


def test_attach_run_scores_each_dataset_on_its_own_questions(onboarded) -> None:
    from bojagi.adp import open_adp

    ev = _harness()
    ws, _ = onboarded
    items = [
        {"id": "Q1", "datasets": ["tdc/herg"]},
        {"id": "Q2", "datasets": ["tdc/herg", "chembl/CHEMBL240_IC50"]},
        {"id": "Q3", "datasets": ["chembl/CHEMBL240_IC50"]},
        {"id": "Q4", "datasets": ["chembl/CHEMBL240_IC50"]},
    ]
    run = {
        "model": "openai:test",
        "condition": "full",
        "ran_at": "2026-11-07T00:00:00+00:00",
        "run_file": "eval/runs/x.json",
        "records": [
            {"id": q, "repeat": i, "status": s}
            for q, ss in {"Q1": "pp", "Q2": "pf", "Q3": "pp", "Q4": "pp"}.items()
            for i, s in enumerate(ss, 1)
            for s in [{"p": "pass", "f": "fail"}[s]]
        ],
    }
    got = {
        e.dataset_id: (e.questions, e.runs, e.passed) for e in ev.attach_run(ws.store, run, items)
    }
    assert got == {"tdc/herg": (2, 4, 3), "chembl/CHEMBL240_IC50": (3, 6, 5)}
    levels = {
        ds: int(open_adp(ws.store.build_dir(b)).readiness.level)
        for ds, b in ws.store.current_builds()
    }
    assert levels["chembl/CHEMBL240_IC50"] == 3, (
        "5/6 is 83%: below the 90% bar, so L3 with a failed L4 gate"
    )
    assert levels["tdc/herg"] == 2, (
        "an evaluation does not skip L3 (TDC semantics are inferred, not curated)"
    )
    for _, b in ws.store.current_builds():
        (ws.store.build_dir(b) / "evaluation.json").unlink(missing_ok=True)
