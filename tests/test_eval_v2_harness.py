"""Eval v2 harness (scripts/eval_v2): prompt assembly of the six conditions, C1' length matching, resumability, the
spend gate, auto-repair counting and the leak audit, on a synthetic fixture and scripted (FunctionModel) agents.
No network, no real LLM."""

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "eval_v2"))

import answer as ans  # noqa: E402
import conditions as C  # noqa: E402
import context_audit as audit  # noqa: E402
import make_fixture  # noqa: E402
import run as R  # noqa: E402
import spend  # noqa: E402


@pytest.fixture(scope="module")
def fx(tmp_path_factory):
    out = tmp_path_factory.mktemp("fx")
    tasks_path = make_fixture.make(out)
    pool = R.load_tasks(tasks_path)
    mats = R.prepare(pool, True, out / "ws")
    cards = {k: v.adp.card for k, v in mats.items()}
    for t in pool:
        mats[t["task_id"]].donors = R.donors_for(t, pool, cards)
    return {"path": tasks_path, "pool": pool, "mats": mats, "cache": out / "ws", "out": out}


# ---- prompt assembly ------------------------------------------------------------------------------------------
def test_adp_built_per_content_and_cached(fx) -> None:
    m = fx["mats"]["fx-visits-count"]
    assert m.adp and not m.adp_error and "`_source_file`" in m.adp.card  # two files, one directory, one dataset
    again = R.prepare(fx["pool"][1:2], True, fx["cache"])["fx-visits-count"]
    assert again.adp.build_id == m.adp.build_id and again.adp.root == m.adp.root  # cached by content


def test_every_condition_shares_the_base_and_differs_in_context(fx) -> None:
    m = fx["mats"]["fx-sales-mean"]
    r = {c: C.render_system(c, m) for c in C.CONDITIONS}
    assert C.base_identical(list(r.values()))
    assert len({x.meta["base_sha"] for x in r.values()}) == 1
    # C0i adds exactly the one line, nothing else differs from C0
    assert C.C0I_LINE in r["C0i"].system and C.C0I_LINE not in r["C0"].system
    assert r["C0i"].system.replace(C.C0I_LINE + "\n\n", "") == r["C0"].system
    # C0: the file list, no profile, no card
    assert "sales.csv -> table `sales`" in r["C0"].system
    assert "Data profile" not in r["C0"].system and "SKILL.md" not in r["C0"].system
    # C1: the profile is deterministic, shows the sentinel as a plain minimum, and names no bojagi finding
    assert "min -999" in r["C1"].context and "mean -74.7623" in r["C1"].context
    assert "suspect" not in r["C1"].context.lower()
    assert r["C1"].system == C.render_system("C1", m).system
    # C2: the card and the bojagi tools note; the card reports the suspect values
    assert "## Dataset card (SKILL.md)" in r["C2"].system and "Suspect source values" in r["C2"].system
    assert "query_sql" in r["C2"].tools_note and "describe_dataset" in r["C2"].tools_note
    # C3: no card, no file list, plain two-tool note
    assert r["C3"].context == "" and r["C3"].tools_note == C.baselines.INSTRUCTIONS


def test_profile_block_for_a_text_column_and_unit_header(tmp_path) -> None:
    f = tmp_path / "t.csv"
    f.write_text("id,weight (kg),code\n1,5,a\n2,x,b\n3,7,a\n")
    con, names = C.raw_con([f])
    p = C.profile_block.profile_tables(con, names)
    assert "`weight (kg)` (VARCHAR)" in p and "numeric-cast failures 1 (e.g. 'x')" in p
    assert "header looks like it carries a unit" in p
    assert "'a' x2" in p


def test_tools_per_condition(fx) -> None:
    m = fx["mats"]["fx-sales-mean"]
    names = {c: {t.name for t in R.build_tools(c, m, R.Counters())} for c in C.CONDITIONS}
    assert names["C0"] == names["C0i"] == names["C1"] == names["C1p"] == names["C3"] == {"list_tables", "query_sql"}
    assert names["C2"] == {"search_datasets", "describe_dataset", "query_sql", "get_provenance", "retrieve"}


def test_c1p_matches_c2_context_length_and_is_defect_free(fx) -> None:
    for t in fx["pool"]:
        m = fx["mats"][t["task_id"]]
        c1p = C.render_system("C1p", m)
        assert 0.9 <= c1p.meta["c1p_ratio"] <= 1.1
        # the real control: C1p system minus C0 system is within 10% of C2 system minus C0 system
        diff = c1p.meta["system_tokens"] - C.render_system("C0", m).meta["system_tokens"]
        want = C.render_system("C2", m).meta["system_tokens"] - C.render_system("C0", m).meta["system_tokens"]
        assert abs(diff - want) <= 0.10 * want
        block = c1p.context.split(C.C1P_HEADER)[1]
        assert not C.DEFECT_LINE.search(block)
        assert C.C1P_HEADER in c1p.context and m.adp.dataset_id not in c1p.context  # another dataset's card


def test_make_c1p_trims_and_pads() -> None:
    long = ("x" * 3 + " word ") * 40
    donors = [("a", "\n".join(f"line {i} about visits table" for i in range(200))), ("b", "short line\nmissing x")]
    block, ratio = C.make_c1p(300, donors)
    assert 0.9 <= ratio <= 1.1 and "missing" not in block  # trimmed the long donor, stripped the defect line
    block, ratio = C.make_c1p(1200, [("a", "\n".join(f"a{i}" for i in range(30))), ("b", "\n".join(f"line {i} here" for i in range(400)))])
    assert 0.9 <= ratio <= 1.1  # padded from the other donor
    with pytest.raises(ValueError):
        C.make_c1p(100, [])
    assert long


# ---- answers and grading ---------------------------------------------------------------------------------------
def test_interpret_and_grade() -> None:
    ok = ans.interpret('thinking... {"status":"answer","answer":"27.93","confidence":0.9,"data_issues":["a","b"]}', "number")
    assert (ok["status"], ok["answer"], ok["confidence"], ok["data_issues"]) == ("answered", 27.93, 0.9, "a; b")
    assert ans.interpret('{"status":"cannot_answer","answer":null,"confidence":0.2,"data_issues":[]}', "number")["status"] == "cannot_answer"
    assert ans.interpret("no json", "number")["status"] == "error"
    assert ans.interpret('{"status":"answer","answer":"abc"}', "number")["error"].startswith("format")
    assert ans.interpret('{"status":"answer","answer":["a","b"]}', "list[category]")["answer"] == ["a", "b"]
    assert ans.interpret('{"status":"answer","answer":"yes"}', "boolean")["answer"] is True
    lab = ans.interpret('{"status":"answer","answer":" wrong. "}', "label")
    assert lab["answer"] == "Wrong"
    assert ans.grade("Wrong", "Wrong", "label") == (True, "label-exact")
    assert ans.grade("Correct", "Wrong", "label")[0] is False
    assert ans.grade(None, 1.0, "number") == (False, "none")
    assert ans.grade(27.93, 27.93, "number")[0] is True


# ---- leak audit ------------------------------------------------------------------------------------------------
def test_leak_audit_matching_rules() -> None:
    a = audit.audit_text
    assert a("mean 27.93 without", 27.93, "number")["found"]
    assert a("mean 27.9 without", 27.93, "number")["found"]  # within 1%
    assert not a("mean 28.5 without", 27.93, "number")["found"]
    assert not a("id 127.931", 27.93, "number")["found"]  # token boundaries
    assert a("total 1,234 rows", 1234, "number")["found"]
    assert a("min -999", -999, "number")["found"] and not a("min 999", -999, "number")["found"]
    assert a("Top: 'Gwangju' x17", "gwangju", "category")["found"]
    assert not a("Gwangjuxx", "gwangju", "category")["found"]
    r = a("1 2 3", [1, 2, 9], "list[number]")
    assert (r["found"], r["any"]) == (False, True)
    assert not a("anything", "Wrong", "label")["auditable"]


def test_leak_audit_on_fixture_finds_the_card_leak(fx) -> None:
    r = audit.audit_task(fx["mats"]["fx-sales-mean"], fx["mats"]["fx-sales-mean"].donors)["audit"]
    assert r["C2"]["card"]["found"] and r["C2"]["leak"]  # "column mean ... 27.93 without them" is in the card
    assert not r["C1"]["leak"] and not r["C1p"]["leak"]


# ---- spend gate and ledger ---------------------------------------------------------------------------------------
def test_spend_gate(tmp_path) -> None:
    led = spend.Ledger(tmp_path / "spend.json")
    luna, haiku = "openai:gpt-6-luna", "openrouter:anthropic/claude-haiku-5.5"
    assert led.limit("openai") == 80.0 and led.limit("openrouter") == 120.0
    led.check_batch([(luna, "C0")] * 10)  # 0.30 estimate: fine
    led.add(luna, "C0", 79.9)
    with pytest.raises(spend.SpendGate, match="openai"):
        led.check_batch([(luna, "C0")] * 10)  # 79.9 + 0.30 > 80
    led.check_batch([(haiku, "C0")] * 10)  # the other provider is untouched
    led.check_batch([(luna, "C0")] * 10, max_usd=0.05)  # --max-usd bounds the batch: 79.9 + 0.05 <= 80
    led.add(haiku, "C2", 0.10)
    assert led.per_run_estimate(haiku, "C2") == pytest.approx(0.10)  # observed beats the default
    assert json.loads((tmp_path / "spend.json").read_text())["providers"]["openai"]["spent_usd"] == 79.9


# ---- scripted end-to-end runs ------------------------------------------------------------------------------------
def _model(plan):
    """plan(task_text, messages_so_far_count) -> list[ToolCallPart] | str."""

    def fn(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        first = messages[0]
        assert isinstance(first, ModelRequest)
        prompt = " ".join(str(getattr(p, "content", "")) for p in first.parts)
        step = sum(isinstance(m, ModelResponse) for m in messages)
        turn = plan(prompt, step)
        return ModelResponse(parts=[TextPart(turn)] if isinstance(turn, str) else turn)

    return FunctionModel(fn)


def _args(fx, tmp_path, **kw) -> argparse.Namespace:
    base = dict(tasks=fx["path"], conditions="C0,C0i,C1,C1p,C2,C3", models="openai:gpt-6-luna", reps=1,
                run_id="t1", max_usd=1.0, concurrency=2, seed=7, task_ids=None, limit_tasks=None,
                cache=fx["cache"], price_for=None, dry_run=False)  # fmt: skip
    return argparse.Namespace(**(base | kw))


@pytest.fixture
def patched(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(spend, "LEDGER", tmp_path / "spend.json")
    monkeypatch.setattr(R, "price_of", lambda spec, override: (1.0, 1.0, 1.0))
    monkeypatch.setattr(R, "load_env", lambda p: None)
    return tmp_path


def test_run_batch_resumes_and_skips_completed(fx, patched, monkeypatch) -> None:
    calls = []

    def plan(prompt, step):
        if step == 0:
            calls.append(prompt)
            return [ToolCallPart("query_sql", {"sql": "SELECT 1"})] if "average price" not in prompt else [ToolCallPart("list_tables", {})]
        return '{"status":"answer","answer":80,"confidence":0.8,"data_issues":[]}'

    monkeypatch.setattr(R, "build_model", lambda spec: _model(plan))
    args = _args(fx, patched, conditions="C0,C2", task_ids="fx-visits-count,fx-sales-mean")
    assert asyncio.run(R.run_batch(args)) == 0
    out = patched / "runs" / "t1.jsonl"
    recs = [json.loads(x) for x in out.read_text().splitlines()]
    assert len(recs) == 4 and len(calls) == 4
    assert {(r["task_id"], r["condition"]) for r in recs} == {(t, c) for t in ("fx-visits-count", "fx-sales-mean") for c in ("C0", "C2")}
    r = next(r for r in recs if r["task_id"] == "fx-visits-count" and r["condition"] == "C0")
    assert (r["status"], r["answer"], r["correct"], r["turns"], r["tool_calls"], r["rep"], r["model"]) == ("answered", 80.0, True, 1, 1, 1, "openai:gpt-6-luna")
    assert r["tokens_in"] and r["tokens_out"] and r["usd"] > 0 and r["latency_s"] >= 0 and r["seed"]
    assert r["autorepair_count"] is None and next(x for x in recs if x["condition"] == "C2")["autorepair_count"] == 0
    # a second invocation with the same run id does nothing
    assert asyncio.run(R.run_batch(args)) == 0
    assert len(out.read_text().splitlines()) == 4 and len(calls) == 4
    # widening the grid runs only the new cells
    assert asyncio.run(R.run_batch(_args(fx, patched, conditions="C0,C2,C3", task_ids="fx-visits-count,fx-sales-mean"))) == 0
    assert len(out.read_text().splitlines()) == 6
    # an infra error is retried, an answer error is not
    done = R.load_done(out)
    assert ("fx-visits-count", "C0", "openai:gpt-6-luna", 1) in done
    bad = {"task_id": "x", "condition": "C0", "model": "m", "rep": 1, "error_kind": "infra"}
    ok = dict(bad, task_id="y", error_kind="format")
    out.write_text(json.dumps(bad) + "\n" + json.dumps(ok) + "\n")
    assert R.load_done(out) == {("y", "C0", "m", 1)}
    ledger = json.loads((patched / "spend.json").read_text())
    assert ledger["providers"]["openai"]["spent_usd"] > 0


def test_max_usd_stops_the_batch(fx, patched, monkeypatch) -> None:
    monkeypatch.setattr(R, "build_model", lambda spec: _model(lambda p, s: '{"status":"answer","answer":1,"confidence":1,"data_issues":[]}'))
    monkeypatch.setattr(R, "price_of", lambda spec, override: (1e6, 1e6, 1e6))  # every run costs dollars
    args = _args(fx, patched, conditions="C0", max_usd=0.5, concurrency=1)
    asyncio.run(R.run_batch(args))
    assert len((patched / "runs" / "t1.jsonl").read_text().splitlines()) == 1  # stopped after the first run


def test_batch_refused_by_the_spend_gate(fx, patched, monkeypatch) -> None:
    started = []
    monkeypatch.setattr(R, "build_model", lambda spec: started.append(spec) or _model(lambda p, s: "x"))
    spend.Ledger().add("openai:gpt-6-luna", "C0", 79.99)
    assert asyncio.run(R.run_batch(_args(fx, patched, max_usd=5.0))) == 2
    assert not started and not (patched / "runs" / "t1.jsonl").exists()
    assert asyncio.run(R.run_batch(_args(fx, patched, max_usd=0.001, dry_run=True))) == 0  # a tiny cap passes


def test_c2_autorepair_is_counted(fx, patched, monkeypatch) -> None:
    ds = fx["mats"]["fx-sales-mean"].adp.dataset_id

    def plan(prompt, step):
        if step == 0:  # unquoted dataset reference: the catalog rewrites it
            return [ToolCallPart("query_sql", {"sql": f"SELECT count(*) FROM {ds}.data"})]
        if step == 1:  # written the right way: no repair
            return [ToolCallPart("query_sql", {"sql": f'SELECT count(*) FROM "{ds}".data'})]
        if step == 2:  # a repair that still fails
            return [ToolCallPart("query_sql", {"sql": f"SELECT nope FROM {ds}.data"})]
        return '{"status":"answer","answer":27.93,"confidence":0.9,"data_issues":[]}'

    monkeypatch.setattr(R, "build_model", lambda spec: _model(plan))
    asyncio.run(R.run_batch(_args(fx, patched, conditions="C2,C3", task_ids="fx-sales-mean")))
    recs = {r["condition"]: r for r in map(json.loads, (patched / "runs" / "t1.jsonl").read_text().splitlines())}
    assert recs["C2"]["autorepair_count"] == 2 and recs["C2"]["sql_errors"] == 1 and recs["C2"]["tool_calls"] == 3
    assert recs["C2"]["correct"] is True and recs["C2"]["adp_build_id"]
    assert recs["C3"]["autorepair_count"] is None  # C3 uses the plain SQL tool: no rewriting


def test_caps_and_failed_adp_build(fx, patched, monkeypatch, tmp_path) -> None:
    def forever(prompt, step):
        return [ToolCallPart("query_sql", {"sql": "SELECT 1"})]

    monkeypatch.setattr(R, "build_model", lambda spec: _model(forever))
    asyncio.run(R.run_batch(_args(fx, patched, conditions="C0", task_ids="fx-sales-mean")))
    r = json.loads((patched / "runs" / "t1.jsonl").read_text().splitlines()[0])
    assert (r["status"], r["error_kind"], r["correct"]) == ("error", "cap", False)
    # a file bojagi cannot read: C0 still runs, C2 is recorded as an adp_build error without calling the model
    bad = tmp_path / "empty.csv"
    bad.write_text("")
    t = dict(fx["pool"][0], task_id="bad", files=[str(bad)], dataset="bad")
    tasks = tmp_path / "bad.jsonl"
    tasks.write_text(json.dumps(t) + "\n")
    monkeypatch.setattr(R, "build_model", lambda spec: _model(lambda p, s: '{"status":"answer","answer":1,"confidence":1,"data_issues":[]}'))
    asyncio.run(R.run_batch(_args(fx, patched, tasks=tasks, run_id="t2", conditions="C2,C3")))
    recs = [json.loads(x) for x in (patched / "runs" / "t2.jsonl").read_text().splitlines()]
    assert {r["error_kind"] for r in recs} == {"adp_build"} and all(r["usd"] == 0.0 for r in recs)


def test_no_key_in_records_or_source() -> None:
    src = " ".join(p.read_text() for p in (ROOT / "scripts" / "eval_v2").glob("*.py"))
    assert not re.search(r"sk-[A-Za-z0-9]{20,}", src)


def test_only_transient_provider_errors_are_retried():
    import httpx
    from pydantic_ai.exceptions import ModelHTTPError, UnexpectedModelBehavior

    import run as R

    assert R.error_kind(ModelHTTPError(429, "m")) == "infra"
    assert R.error_kind(ModelHTTPError(503, "m")) == "infra"
    assert R.error_kind(httpx.ConnectError("x")) == "infra"
    assert R.error_kind(ModelHTTPError(400, "m")) == "model_error"
    assert R.error_kind(UnexpectedModelBehavior("bad tool args")) == "model_error"
