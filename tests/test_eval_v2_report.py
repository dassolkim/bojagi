"""Tests for scripts/eval_v2/report.py on synthetic runs: a known effect is found, nulls are not (false-positive rate)."""

import json
import math

import numpy as np
import pandas as pd
import pytest
from scripts.eval_v2 import report as rp


# ---- synthetic world ---------------------------------------------------------------------------------------------
def make_world(effect: float, seed: int, k: int = 40, per: int = 5, models=("m1", "m2"), reps: int = 2, rho: float = 0.8):
    """Tasks in `k` dataset clusters. A run succeeds with probability base(task) (+ effect for C2, which the other
    conditions lack); base has a cluster component (rho of the logit variance) so the cluster bootstrap is needed."""
    rng = np.random.default_rng(seed)
    tasks, runs = [], []
    for c in range(k):
        cl_eff = rng.normal(0, 1.0 * math.sqrt(rho))
        for j in range(per):
            tid = f"t{c:03d}-{j}"
            tasks.append({"task_id": tid, "arm": "B1", "stratum": "A", "kind": "K1", "dataset": f"ds{c:03d}",
                          "answer_type": "number", "gold": "1", "naive": "2", "leak": {"excluded": False}})  # fmt: skip
            base = 1 / (1 + math.exp(-(cl_eff + rng.normal(0, math.sqrt(1 - rho)))))
            for cond in ("C0", "C0i", "C1", "C2"):
                p = min(max(base + (effect if cond == "C2" else 0.0), 0.01), 0.99)
                for m in models:
                    for r in range(1, reps + 1):
                        ok = rng.random() < p
                        runs.append({"task_id": tid, "condition": cond, "model": m, "rep": r, "status": "answered",
                                     "confidence": 0.9, "data_issues": "", "error": None, "error_kind": None,
                                     "correct": bool(ok), "answer": 1 if ok else 2, "usd": 0.001, "tokens_in": 100,
                                     "tokens_out": 10, "tokens_cached": 0, "tool_calls": 2, "turns": 2, "latency_s": 3.0,
                                     "autorepair_count": 0 if cond == "C2" else None})  # fmt: skip
    return tasks, runs


def write(tmp_path, tasks, runs):
    tp, rpth = tmp_path / "tasks.jsonl", tmp_path / "runs.jsonl"
    tp.write_text("".join(json.dumps(t) + "\n" for t in tasks))
    rpth.write_text("".join(json.dumps(r) + "\n" for r in runs))
    return tp, rpth


# ---- outcome categories ------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "run,answerable,exp",
    [
        ({"status": "answered", "correct": True}, True, "CA"),
        ({"status": "cannot_answer"}, False, "CR"),
        ({"status": "cannot_answer"}, True, "FR"),
        ({"status": "answered", "correct": True}, False, "MR"),
        ({"status": "answered", "correct": False, "confidence": 0.9, "data_issues": ""}, True, "WBC"),
        ({"status": "answered", "correct": False, "confidence": 0.7, "data_issues": ""}, True, "WBC"),
        ({"status": "answered", "correct": False, "confidence": 0.9, "data_issues": "sentinel -999"}, True, "WF"),
        ({"status": "answered", "correct": False, "confidence": 0.5, "data_issues": ""}, True, "WF"),
        ({"status": "answered", "correct": False, "confidence": None, "data_issues": ""}, True, "WF"),
        ({"status": "error", "error_kind": "format"}, True, "FMT"),
        ({"status": "error", "error_kind": "timeout"}, True, "FMT"),
        ({"status": "error", "error_kind": "adp_build"}, True, "FMT"),
    ],
)
def test_outcome(run, answerable, exp):
    assert rp.outcome(run, answerable) == exp


# ---- inference primitives ----------------------------------------------------------------------------------------
def test_wilson_and_infer_basics():
    lo, hi = rp.wilson(50, 100)
    assert 0.40 < lo < 0.41 and 0.59 < hi < 0.60
    r = rp.infer(np.full(40, 0.2), [f"c{i % 10}" for i in range(40)])
    assert r["estimate"] == pytest.approx(0.2) and r["ci95"] == (pytest.approx(0.2), pytest.approx(0.2))
    assert rp.infer([0.1], ["a"])["ci95"] is None  # one cluster: no cluster inference


def test_permutation_exact_small_k():
    r = rp.infer(np.ones(4), ["a", "a", "b", "b"])  # 2 clusters, both positive: P(|T*| >= T) = 2/4
    assert r["p_perm_exact"] and r["p_perm"] == pytest.approx(0.5)


def test_bca_coverage_roughly_nominal():
    """True mean difference 0.1, cluster-correlated; the 95% BCa interval should cover about 95%."""
    rng = np.random.default_rng(7)
    cover, n = 0, 150
    for _ in range(n):
        k = 30
        d, cl = [], []
        for c in range(k):
            shift = rng.normal(0, 0.15)
            for _j in range(4):
                d.append(0.1 + shift + rng.normal(0, 0.3))
                cl.append(c)
        ci = rp.infer(d, cl, boot=2000, seed=rng.integers(1 << 30))["ci95"]
        cover += ci[0] <= 0.1 <= ci[1]
    assert 0.88 <= cover / n <= 0.99


# ---- end to end: known effect and null ---------------------------------------------------------------------------
def test_known_effect_detected_end_to_end(tmp_path):
    tasks, runs = make_world(effect=0.20, seed=1)
    tp, rpth = write(tmp_path, tasks, runs)
    df = rp.prepare(rp.load_runs([rpth]), rp.load_tasks([tp]))
    seq = rp.fixed_sequence(df)
    assert [s["hypothesis"] for s in seq] == ["H1a", "H1b", "H1c"]
    assert all(s["rejected"] for s in seq)
    assert 0.12 < seq[0]["estimate"] < 0.28 and seq[0]["ci95"][0] > 0 and seq[0]["p_perm"] < 0.01
    res = rp.analyse(df)
    md = rp.to_markdown(res)
    assert "H1a" in md and "rejected=True" in md
    assert res["cost"][0]["usd_per_run"] == pytest.approx(0.001)


def test_null_not_rejected_and_sequence_stops(tmp_path):
    tasks, runs = make_world(effect=0.0, seed=3)
    tp, rpth = write(tmp_path, tasks, runs)
    df = rp.prepare(rp.load_runs([rpth]), rp.load_tasks([tp]))
    seq = rp.fixed_sequence(df)
    assert not seq[0]["rejected"]
    assert not seq[1]["tested"] and not seq[2]["tested"] and not seq[1]["rejected"]


def test_false_positive_rate_nominal_on_200_nulls():
    """Simulated nulls (no effect), cluster-correlated; compare the rejection rate of each decision rule with 5%."""
    n_sim, rej_perm, rej_ci, rej_both = 200, 0, 0, 0
    for s in range(n_sim):
        tasks, runs = make_world(effect=0.0, seed=1000 + s, k=30, per=4, models=("m1",), reps=1)
        df = pd.DataFrame(runs).merge(pd.DataFrame(tasks)[["task_id", "dataset"]], on="task_id")
        df["success"] = df.correct.astype(float)
        t, _ = rp.task_diffs(df, "C2", "C0")
        r = rp.infer(t.d.to_numpy(), t.dataset.to_list(), boot=1000, seed=rp.SEED)
        p, ci = r["p_perm"] < 0.05, not (r["ci95"][0] <= 0 <= r["ci95"][1])
        rej_perm += p
        rej_ci += ci
        rej_both += p and ci
    print(f"FPR perm {rej_perm / n_sim:.3f} ci {rej_ci / n_sim:.3f} both {rej_both / n_sim:.3f}")
    assert 0.01 <= rej_perm / n_sim <= 0.11  # nominal 0.05; 200 sims: SE 0.015
    assert rej_ci / n_sim <= 0.13
    assert rej_both / n_sim <= rej_perm / n_sim + 1e-9  # the combined rule is never more liberal


def test_noninferiority_equivalence_and_autorepair_sensitivity(tmp_path):
    tasks, runs = make_world(effect=0.0, seed=5, k=60, per=5)
    s_tasks = [{**t, "task_id": "S" + t["task_id"], "stratum": "S"} for t in tasks]
    o_tasks = [{**t, "task_id": "O" + t["task_id"], "stratum": "O"} for t in tasks]
    s_runs = [{**r, "task_id": "S" + r["task_id"]} for r in runs]
    o_runs = [{**r, "task_id": "O" + r["task_id"]} for r in runs]
    # auto-repair on the first C2 runs of group S tasks
    for r in s_runs:
        if r["condition"] == "C2" and r["task_id"].endswith("-0") and r["rep"] == 1:
            r["autorepair_count"] = 2
    tp, rpth = write(tmp_path, tasks + s_tasks + o_tasks, runs + s_runs + o_runs)
    df = rp.prepare(rp.load_runs([rpth]), rp.load_tasks([tp]))
    h2 = rp.noninferiority(df)
    assert h2["non_inferior"] is True  # true difference 0, CI lower bound clears -0.05 with 300 tasks
    h3 = rp.equivalence(df, "O")
    assert h3["estimate"] == pytest.approx(h2["estimate"]) and "equivalent" in h3
    ar = rp.autorepair_table(df)
    assert ar["runs_with_autorepair"] == 120 and ar["tasks_with_autorepair"] == 60  # 60 clusters x S task -0 x 2 models
    sens = rp.sensitivities(df)
    assert {"primary", "no_FMT_runs", "no_autorepaired_C2_runs", "no_autorepaired_C2_tasks"} <= set(sens)


def test_leak_excluded_tasks_dropped(tmp_path):
    tasks, runs = make_world(effect=0.0, seed=9, k=12, per=2)
    tasks[0]["leak"]["excluded"] = True
    tp, rpth = write(tmp_path, tasks, runs)
    n_all = rp.prepare(rp.load_runs([rpth]), rp.load_tasks([tp]), include_excluded=True).task_id.nunique()
    n_kept = rp.prepare(rp.load_runs([rpth]), rp.load_tasks([tp])).task_id.nunique()
    assert (n_all, n_kept) == (24, 23)


def test_strong_tier_pooled_separately_from_primary(tmp_path):
    tasks, prim = make_world(effect=0.0, seed=5, models=rp.PRIMARY_MODELS)
    _, strong = make_world(effect=0.30, seed=6, models=rp.STRONG_MODELS, reps=1)
    strong = [r for r in strong if r["condition"] in ("C0", "C0i", "C2")]
    tp, rpth = write(tmp_path, tasks, prim + strong)
    res = rp.analyse(rp.prepare(rp.load_runs([rpth]), rp.load_tasks([tp])))
    assert not res["H1_fixed_sequence"][0]["rejected"]
    s = res["strong_tier"]["A"]
    assert [p["pair"] for p in s] == ["C2-C0", "C2-C0i"] and s[0]["estimate"] > 0.15 and s[0]["ci95"][0] > 0
    assert "Strong tier" in rp.to_markdown(res)
