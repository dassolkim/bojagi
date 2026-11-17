"""Post hoc (computed after unblinding, not preregistered): agent effort, B2 card visibility and absolute cost.

Item 1: per model on group A, task-paired means of SQL queries, all tool calls, tokens, USD, latency and turns under
        C0, C0i, C2, the ratios C2/C0i and C2/C0 with a dataset-cluster percentile bootstrap (the method and seed of
        scripts/eval_v2_explore/cost_vs_instruction.py), per-tool call counts, and cap/timeout shares.
Item 2: B2 analysed tasks classified by what the C2 card said about the documented missing-value code in the target
        column (visible / truncated / undetected / build_failed), with accuracy by class and the naive-answer share.
Item 3: absolute cost per model x condition, totals against data/eval-v2/spend.json, build time and planner of the
        bojagi builds, census build seconds, and the per-question USD difference C2 - C0i (break-even arithmetic).

    .venv/bin/python scripts/eval_v2_posthoc/effort_cost.py

Writes eval/v2/posthoc/effort_cost.json and eval/v2/posthoc/effort_cost.md.
"""

import glob
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts/eval_v2")
import report as R  # noqa: E402

OUT = Path("eval/v2/posthoc")
SEED, BOOT = 20261119, 4000  # as in scripts/eval_v2_explore/cost_vs_instruction.py
PRIMARY = list(R.PRIMARY_MODELS)
TOOLS = ("search_datasets", "describe_dataset", "list_tables", "query_sql", "get_provenance", "retrieve")
METRICS = ("query_sql", "tool_calls", "tokens_in", "tokens_out", "usd", "latency_s", "turns")
CARD_FINDINGS = 12  # src/bojagi/adp/_skill.py
TURN_CAP, TOOL_CAP, TIMEOUT_S = 10, 40, 300  # scripts/eval_v2/run.py


def short(m):
    return m.split("/")[-1].split(":")[-1]


def load():
    runs = R.load_runs(sorted(Path(p) for p in glob.glob("data/eval-v2/runs/v2-*.jsonl")))
    tasks = R.load_tasks([Path("data/eval-v2/b1/tasks.audited.jsonl"), Path("data/eval-v2/b2/tasks.audited.jsonl"),
                          Path("data/eval-v2/b3/tasks.jsonl")])
    df = R.prepare(runs, tasks, regrade=True)
    assert len(df) == 19362 and df.task_id.nunique() == 1011
    df["query_sql"] = [(d or {}).get("query_sql", 0) if isinstance(d, dict) else 0 for d in df.tool_calls_by_tool]
    for c in ("usd", "tokens_in", "tokens_out", "latency_s", "turns", "tool_calls"):
        df[c] = df[c].fillna(0).astype(float)
    return df


def sanity(df):
    a = df[df.group == "A"]
    return {"H1a": R.compare_pair(a, "C2", "C0", models=PRIMARY), "H1b": R.compare_pair(a, "C2", "C0i", models=PRIMARY)}


def ratio_ci(num, den, clusters):
    """Ratio of task means num/den with a dataset-cluster percentile bootstrap (fresh rng per cell)."""
    cl = pd.factorize(pd.Series(clusters))[0]
    k = cl.max() + 1
    sn, sd = np.bincount(cl, num, k), np.bincount(cl, den, k)
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, k, size=(BOOT, k))
    with np.errstate(divide="ignore", invalid="ignore"):
        b = sn[idx].sum(1) / sd[idx].sum(1)
    est = num.sum() / den.sum() if den.sum() else float("nan")
    if k < 2 or not np.isfinite(b).all():
        return est, None
    return float(est), [float(x) for x in np.percentile(b, [2.5, 97.5])]


# ---- item 1 ---------------------------------------------------------------------------------------------------------
def item1(df):
    a = df[(df.group == "A") & df.condition.isin(["C0", "C0i", "C2"])]
    ds = df.drop_duplicates("task_id").set_index("task_id").dataset
    out = []
    for m in sorted(a.model.unique()):
        x = a[a.model == m]
        have = x.groupby("task_id").condition.nunique()
        tids = sorted(have[have == 3].index)
        x = x[x.task_id.isin(tids)]
        per = x.groupby(["task_id", "condition"])[list(METRICS)].mean()
        cl = ds.reindex(tids).to_list()
        row = {"model": m, "n_tasks": len(tids), "n_clusters": len(set(cl)),
               "n_runs": {c: int((x.condition == c).sum()) for c in ("C0", "C0i", "C2")}, "metrics": {}}
        for met in METRICS:
            v = {c: per.xs(c, level="condition")[met].reindex(tids).to_numpy() for c in ("C0", "C0i", "C2")}
            r = {"mean": {c: float(v[c].mean()) for c in v}}
            for b in ("C0i", "C0"):
                est, ci = ratio_ci(v["C2"], v[b], cl)
                r[f"C2/{b}"] = {"ratio": est, "ci95": ci}
            row["metrics"][met] = r
        # C2/C0 on every task with both, to show whether requiring C0i dropped tasks
        y = a[(a.model == m)]
        h = y[y.condition.isin(["C0", "C2"])].groupby("task_id").condition.nunique()
        t2 = sorted(h[h == 2].index)
        p2 = y[y.task_id.isin(t2)].groupby(["task_id", "condition"])[list(METRICS)].mean()
        row["C2/C0_all_tasks"] = {"n_tasks": len(t2), "n_clusters": int(ds.reindex(t2).nunique())}
        for met in METRICS:
            v0 = p2.xs("C0", level="condition")[met].reindex(t2).to_numpy()
            v2 = p2.xs("C2", level="condition")[met].reindex(t2).to_numpy()
            est, ci = ratio_ci(v2, v0, ds.reindex(t2).to_list())
            row["C2/C0_all_tasks"][met] = {"C0": float(v0.mean()), "C2": float(v2.mean()), "ratio": est, "ci95": ci}
        # b: per-tool calls per run; c: turns and caps (runs on the same task set)
        row["tools"], row["caps"] = {}, {}
        for c in ("C0", "C0i", "C2"):
            z = x[x.condition == c]
            cnt = Counter()
            for d in z.tool_calls_by_tool:
                cnt.update(d if isinstance(d, dict) else {})
            tot = sum(cnt.values())
            row["tools"][c] = {"n_runs": len(z), "per_run": {t: cnt[t] / len(z) for t in sorted(set(cnt) | set(TOOLS))},
                               "share_not_query_sql": (tot - cnt["query_sql"]) / tot if tot else None,
                               "all_calls_per_run": tot / len(z)}
            err = z.error.astype(str)
            turn_cap = int(((z.error_kind == "cap") & err.str.contains("request_limit")).sum())
            tool_cap = int(((z.error_kind == "cap") & err.str.contains("tool_calls_limit")).sum())
            either = int(((z.error_kind == "cap") & err.str.contains("turn or tool-call cap")).sum())
            tmo = int((z.error_kind == "timeout").sum())
            row["caps"][c] = {"n_runs": len(z), "turns_mean": float(z.turns.mean()), "turns_max": int(z.turns.max()),
                              "turn_cap": turn_cap, "tool_cap": tool_cap, "turn_or_tool_cap_posthoc": either,
                              "timeout": tmo, "any_cap_share": (turn_cap + tool_cap + either + tmo) / len(z)}
        out.append(row)
    return out


# ---- item 2 ---------------------------------------------------------------------------------------------------------
def _num_eq(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def classify(t, bid):
    if not bid:
        return "build_failed", "no adp_build_id on the C2 runs"
    mans = glob.glob(f"data/eval-v2/ws/*/builds/{bid}/manifest.json")
    man = json.load(open(mans[0]))
    card = Path(mans[0]).with_name("SKILL.md").read_text()
    listed = [f for f in man["findings"] if f["kind"] not in ("unit_in_header", "absent_in_resource")]
    hit = [i for i, f in enumerate(listed) if f["column"] == t["column"] and _num_eq(f.get("value"), t["code"])]
    if not hit:
        other = [f["column"] for f in listed if f["column"] != t["column"] and _num_eq(f.get("value"), t["code"])]
        return "undetected", f"{len(listed)} findings; none on `{t['column']}` with value {t['code']}" + (
            f" (same code flagged on {other[:3]})" if other else "")
    on_card = any(l.strip().startswith(f"- suspect values in {t['column']} [") for l in card.splitlines())
    pos = hit[0]
    cls = "visible" if len(listed) <= CARD_FINDINGS or pos < CARD_FINDINGS else "truncated"
    assert on_card == (cls == "visible"), (t["task_id"], on_card, cls)
    return cls, f"finding #{pos + 1} of {len(listed)} card-eligible findings"


def item2(df):
    T = {json.loads(l)["task_id"]: json.loads(l) for l in open("data/eval-v2/b2/tasks.audited.jsonl")}
    b = df[df.group == "B2"]
    rows = []
    for tid in sorted(b.task_id.unique()):
        t, x = T[tid], b[b.task_id == tid]
        missing = [k for k in ("column", "code") if not t.get(k)]
        bids = sorted(set(x[x.condition == "C2"].adp_build_id.dropna()))
        assert len(bids) <= 1
        cls, why = ("unclear", f"missing {missing}") if missing else classify(t, bids[0] if bids else None)
        r = {"task_id": tid, "dataset": t["dataset"], "file": Path(t["files"][0]).name, "code": t["code"],
             "column": t["column"], "template": t.get("template"), "class": cls, "why": why,
             "adp_build_id": bids[0] if bids else None, "acc": {}, "n_runs": {}, "naive_match": {}}
        for m in PRIMARY:
            for c in ("C0", "C0i", "C1", "C2"):
                z = x[(x.model == m) & (x.condition == c)]
                r["acc"][f"{short(m)}|{c}"] = float(z.success.mean()) if len(z) else None
                r["n_runs"][f"{short(m)}|{c}"] = len(z)
                r["naive_match"][f"{short(m)}|{c}"] = int((z.naive_match == True).sum())  # noqa: E712
        rows.append(r)
    agg = {}
    for cls in ("visible", "truncated", "undetected", "build_failed", "unclear"):
        ts = [r for r in rows if r["class"] == cls]
        ids = [r["task_id"] for r in ts]
        g = {"n_tasks": len(ts)}
        z = b[b.task_id.isin(ids) & b.model.isin(PRIMARY)]
        for c in ("C0", "C0i", "C1", "C2"):
            zc = z[z.condition == c]
            for m in PRIMARY:
                zm = zc[zc.model == m]
                g[f"{short(m)}|{c}"] = {"acc": float(zm.success.mean()) if len(zm) else None, "n_runs": len(zm),
                                        "naive_match_share": float((zm.naive_match == True).mean()) if len(zm) else None}  # noqa: E712
            pooled = zc.groupby("task_id").success.mean()
            g[f"pooled|{c}"] = {"acc": float(pooled.mean()) if len(pooled) else None, "n_tasks": len(pooled)}
        agg[cls] = g
    return {"tasks": rows, "by_class": agg}


# ---- item 3 ---------------------------------------------------------------------------------------------------------
def item3(df, i1):
    b1 = df[df.arm == "B1"]
    cost = []
    for scope, x in (("A", b1[b1.group == "A"]), ("B1_all", b1)):
        for (m, c), z in x[x.condition.isin(["C0", "C0i", "C1", "C2"])].groupby(["model", "condition"]):
            cost.append({"scope": scope, "model": m, "condition": c, "n_runs": len(z), "usd_mean": float(z.usd.mean()),
                         "tokens_in_mean": float(z.tokens_in.mean()), "latency_mean_s": float(z.latency_s.mean()),
                         "usd_total": float(z.usd.sum())})
    # totals: analysed rows, every v2 record, every record in the runs directory
    raw = {}
    for f in sorted(glob.glob("data/eval-v2/runs/*.jsonl")):
        for l in open(f):
            if l.strip():
                r = json.loads(l)
                key = ("v2" if Path(f).name.startswith("v2-") else "pilot_smoke", r["model"])
                raw[key] = raw.get(key, 0) + (r.get("usd") or 0)
    spend = json.load(open("data/eval-v2/spend.json"))
    sp_model = {}
    for k, v in spend["runs"].items():
        m, c = k.split("|")
        sp_model.setdefault(m, {"all": 0, "excl_v3": 0, "n_excl_v3": 0})
        sp_model[m]["all"] += v["usd"]
        if not c.startswith("v3-"):
            sp_model[m]["excl_v3"] += v["usd"]
            sp_model[m]["n_excl_v3"] += v["n"]
    totals = {}
    for m in sorted(df.model.unique()):
        totals[m] = {"analysed_rows": float(df[df.model == m].usd.sum()), "n_analysed": int((df.model == m).sum()),
                     "v2_records_all": raw.get(("v2", m), 0.0), "pilot_smoke_records": raw.get(("pilot_smoke", m), 0.0),
                     "spend_json_runs": sp_model.get(m, {}).get("all"),
                     "spend_json_runs_excl_v3": sp_model.get(m, {}).get("excl_v3"),
                     "spend_json_n_excl_v3": sp_model.get(m, {}).get("n_excl_v3")}
    totals["ALL"] = {k: sum(v[k] or 0 for v in totals.values()) for k in totals[next(iter(totals))]}
    totals["spend_json_providers"] = {p: v["spent_usd"] for p, v in spend["providers"].items()}
    totals["spend_json_notes"] = spend.get("notes")

    # build side
    used = set(df[df.condition.isin(["C2", "C3"])].adp_build_id.dropna())
    builds = {}
    for arm in ("b1", "b2", "b3"):
        rs = [json.loads(l) for l in open(f"data/eval-v2/{arm}/tasks.adp_build.jsonl")]
        s = [r["s"] for r in rs]
        per_build = {}
        for r in rs:
            if r.get("build_id"):
                per_build[r["build_id"]] = max(per_build.get(r["build_id"], 0), r["s"])
        builds[arm] = {"n_task_rows": len(rs), "n_ok": sum(r["ok"] for r in rs), "s_median_per_task": statistics.median(s),
                       "s_total": sum(s), "s_max": max(s), "n_distinct_builds": len(per_build),
                       "s_median_per_distinct_build_max": statistics.median(per_build.values()) if per_build else None}
    mf = []
    for bid in sorted(used):
        p = glob.glob(f"data/eval-v2/ws/*/builds/{bid}/manifest.json")
        prov = json.load(open(p[0]))["provenance"]
        o = prov["plan_origin"]
        dt = (pd.Timestamp(prov["built_at"]) - pd.Timestamp(o["created_at"])).total_seconds() if prov.get("built_at") else None
        mf.append({"build_id": bid, "planner": o["planner"], "model": o.get("model"), "s_plan_to_built": dt})
    dts = [r["s_plan_to_built"] for r in mf if r["s_plan_to_built"] is not None]
    ev = Counter()
    for f in glob.glob("data/eval-v2/ws/*/events.jsonl"):
        for l in open(f):
            e = json.loads(l)
            ev[f"{e['event']}|planner={e.get('planner')}|sink={e.get('sink')}"] += 1
    manifest_side = {"n_builds_used_in_C2_C3_runs": len(mf), "planners": dict(Counter(r["planner"] for r in mf)),
                     "plan_origin_model_non_null": sum(r["model"] is not None for r in mf),
                     "s_plan_to_built_median": statistics.median(dts) if dts else None,
                     "s_plan_to_built_max": max(dts) if dts else None, "n_with_times": len(dts),
                     "events": dict(ev)}
    cen = [json.loads(l) for l in open("data/census-holdout/results.jsonl")]
    census = {}
    for unit in ("file", "record"):
        s = [r["seconds"] for r in cen if r["unit"] == unit and "seconds" in r]
        census[unit] = {"n_units": sum(r["unit"] == unit for r in cen), "n_with_seconds": len(s),
                        "seconds_median": statistics.median(s) if s else None, "seconds_total": sum(s),
                        "seconds_max": max(s) if s else None}
    census["summary_json_has_timing"] = False

    # break-even arithmetic from item 1 (task-paired means on group A)
    be = []
    for r in i1:
        u, lat = r["metrics"]["usd"]["mean"], r["metrics"]["latency_s"]["mean"]
        be.append({"model": r["model"], "primary": r["model"] in PRIMARY, "n_tasks": r["n_tasks"],
                   "usd_C0i": u["C0i"], "usd_C2": u["C2"], "usd_C2_minus_C0i": u["C2"] - u["C0i"],
                   "usd_C2_minus_C0": u["C2"] - u["C0"], "latency_C2_minus_C0i_s": lat["C2"] - lat["C0i"]})
    return {"cost": cost, "totals": totals, "build_audit": builds, "manifests": manifest_side, "census": census,
            "break_even": be}


# ---- markdown -------------------------------------------------------------------------------------------------------
def f(x, nd=3):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "-"
    return f"{x:.{nd}g}" if abs(x) >= 1e-3 or x == 0 else f"{x:.3e}"


def ci(c):
    return f"[{c[0]:.2f}, {c[1]:.2f}]" if c else "undefined"


def to_md(res):
    s = res["sanity"]
    L = ["# Effort and cost (post hoc)", "",
         "Post hoc, computed after unblinding, not preregistered. Produced by `scripts/eval_v2_posthoc/effort_cost.py` "
         "from the run records loaded as in `scripts/eval_v2/report.py --regrade` (19,362 analysed runs, 1,011 tasks).", "",
         f"Sanity check: H1a (A, C2-C0, primary) {s['H1a']['estimate']:+.3f} [{s['H1a']['ci95'][0]:+.3f}, {s['H1a']['ci95'][1]:+.3f}]; "
         f"H1b (C2-C0i) {s['H1b']['estimate']:+.3f} [{s['H1b']['ci95'][0]:+.3f}, {s['H1b']['ci95'][1]:+.3f}].", "",
         "## Definitions", "",
         "- `query_sql` = `tool_calls_by_tool['query_sql']` (0 when absent); all tool calls = `tool_calls`; tokens = "
         "`tokens_in` / `tokens_out` as recorded; USD = `usd`; latency = `latency_s` (wall time of the agent loop); turns = "
         "`turns` (model responses that contained a tool call, `run.py`).",
         "- Item 1 task set, per model: group A tasks with at least one run under each of C0, C0i and C2 for that model. "
         "Per task the mean over repetitions, then the mean over tasks (task-paired). Ratio = mean(C2)/mean(Cx) over the same "
         f"tasks. 95% interval: dataset-cluster percentile bootstrap, {BOOT} resamples, seed {SEED}, fresh generator per cell "
         "(the method of `scripts/eval_v2_explore/cost_vs_instruction.py`; that script draws all cells from one generator, "
         "so its intervals differ in the second decimal).",
         f"- Caps (run.py): turn cap {TURN_CAP} (pydantic-ai `request_limit` {TURN_CAP + 1}), tool-call cap {TOOL_CAP}, "
         f"timeout {TIMEOUT_S} s. A run hit the turn cap if `error_kind == 'cap'` and the error mentions `request_limit`; "
         "tool cap if it mentions `tool_calls_limit`; timeout if `error_kind == 'timeout'`.",
         "- Item 2 classes: the finding must be on the task's `column` (exact name) with `value` numerically equal to the "
         f"task's `code`. The card lists the first {CARD_FINDINGS} findings other than `unit_in_header`/`absent_in_resource` "
         "in manifest order (`_attention.suspect_values`); `visible` = within those, `truncated` = later, checked against "
         "the SKILL.md text. `build_failed` C2 runs are FMT (wrong). Accuracy = `success` (CA or CR). `naive_match` "
         "(`report._naive_match`) is True only for a wrong answered run whose answer equals the task's `naive` answer, "
         "i.e. the statistic computed with the code included as a value; share = True / all runs in the cell.",
         "- Item 3 costs are run-level means (not task-paired) over all analysed runs in the cell.", ""]

    L += ["## Item 1a. Effort on group A, task-paired means and ratios", "",
          "Filter: group A, analysed tasks with runs under C0, C0i and C2 for the model. Unit: task. n below.", "",
          "| model | n tasks (clusters) | metric | C0 | C0i | C2 | C2/C0i [95%] | C2/C0 [95%] |", "|---|---|---|---|---|---|---|---|"]
    for r in res["item1"]:
        for met in METRICS:
            x = r["metrics"][met]
            L.append(f"| {short(r['model'])} | {r['n_tasks']} ({r['n_clusters']}) | {met} | {f(x['mean']['C0'])} | {f(x['mean']['C0i'])} | "
                     f"{f(x['mean']['C2'])} | {x['C2/C0i']['ratio']:.2f} {ci(x['C2/C0i']['ci95'])} | {x['C2/C0']['ratio']:.2f} {ci(x['C2/C0']['ci95'])} |")
    L += ["", "C2/C0 on every group A task with C0 and C2 runs (a check that the three-condition task set drops nothing; n tasks equals 1a when every task has all three):", "",
          "| model | n tasks (clusters) | query_sql C0 | C2 | C2/C0 [95%] | tool_calls C2/C0 | usd C2/C0 |", "|---|---|---|---|---|---|---|"]
    for r in res["item1"]:
        a = r["C2/C0_all_tasks"]
        q = a["query_sql"]
        L.append(f"| {short(r['model'])} | {a['n_tasks']} ({a['n_clusters']}) | {f(q['C0'])} | {f(q['C2'])} | {q['ratio']:.2f} {ci(q['ci95'])} | "
                 f"{a['tool_calls']['ratio']:.2f} {ci(a['tool_calls']['ci95'])} | {a['usd']['ratio']:.2f} {ci(a['usd']['ci95'])} |")
    q = [r["metrics"]["query_sql"] for r in res["item1"]]
    L += ["", f"SQL-query ratio range over the five models: C2/C0i {min(x['C2/C0i']['ratio'] for x in q):.2f}-"
          f"{max(x['C2/C0i']['ratio'] for x in q):.2f}; C2/C0 {min(x['C2/C0']['ratio'] for x in q):.2f}-"
          f"{max(x['C2/C0']['ratio'] for x in q):.2f}.", ""]

    L += ["## Item 1b. Calls per run by tool", "", "Filter: same task set as 1a. Unit: run. Share = non-`query_sql` calls / all calls.", "",
          "| model | condition | n runs | " + " | ".join(TOOLS) + " | all | share not query_sql |", "|---|---|---|" + "---|" * (len(TOOLS) + 2)]
    for r in res["item1"]:
        for c in ("C0", "C0i", "C2"):
            t = r["tools"][c]
            extra = [k for k in t["per_run"] if k not in TOOLS]
            assert not extra, extra
            L.append(f"| {short(r['model'])} | {c} | {t['n_runs']} | " + " | ".join(f"{t['per_run'][k]:.2f}" for k in TOOLS)
                     + f" | {t['all_calls_per_run']:.2f} | {f(t['share_not_query_sql'])} |")
    L += ["", "## Item 1c. Turns and caps", "", "Filter: same task set as 1a. Unit: run.", "",
          "| model | condition | n runs | turns mean | turns max | turn cap | tool cap | turn/tool cap (post-loop check) | timeout | share capped |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in res["item1"]:
        for c in ("C0", "C0i", "C2"):
            k = r["caps"][c]
            L.append(f"| {short(r['model'])} | {c} | {k['n_runs']} | {k['turns_mean']:.2f} | {k['turns_max']} | {k['turn_cap']} | "
                     f"{k['tool_cap']} | {k['turn_or_tool_cap_posthoc']} | {k['timeout']} | {k['any_cap_share']:.4f} |")

    i2 = res["item2"]
    L += ["", "## Item 2. B2: what the C2 card showed about the documented code", "",
          f"Filter: B2 analysed tasks (leak audit), n = {len(i2['tasks'])}. Accuracy columns: mean `success` over the model's runs "
          "(n runs per cell in the JSON, 2 per task and condition).", "",
          "| task | dataset | code | column | class | detail | luna C0 | C0i | C2 | haiku C0 | C0i | C2 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in i2["tasks"]:
        a = r["acc"]
        L.append(f"| {r['task_id']} | {r['dataset']} | {r['code']} | `{r['column']}` | {r['class']} | {r['why']} | "
                 + " | ".join(f(a[f"{short(m)}|{c}"], 2) for m in PRIMARY for c in ("C0", "C0i", "C2")) + " |")
    L += ["", "Aggregate by class. Per model: run-level accuracy (n runs); pooled: task-level mean over the two primary models, then over tasks.", "",
          "| class | n tasks | condition | luna acc (n) | haiku acc (n) | pooled acc | luna naive share | haiku naive share |", "|---|---|---|---|---|---|---|---|"]
    lu, ha = (short(m) for m in PRIMARY)
    for cls, g in i2["by_class"].items():
        if not g["n_tasks"]:
            L.append(f"| {cls} | 0 | - | - | - | - | - | - |")
            continue
        for c in ("C0", "C0i", "C1", "C2"):
            a, b, p = g[f"{lu}|{c}"], g[f"{ha}|{c}"], g[f"pooled|{c}"]
            L.append(f"| {cls} | {g['n_tasks']} | {c} | {f(a['acc'], 3)} ({a['n_runs']}) | {f(b['acc'], 3)} ({b['n_runs']}) | {f(p['acc'], 3)} | "
                     f"{f(a['naive_match_share'], 3)} | {f(b['naive_match_share'], 3)} |")

    i3 = res["item3"]
    L += ["", "## Item 3a. Absolute cost per model and condition", "",
          "Filter: B1 arm, conditions C0/C0i/C1/C2; scope A = group A, B1_all = groups A, S, O, U. Unit: run.", "",
          "| scope | model | condition | n runs | USD/run | tokens_in/run | latency s/run | USD total |", "|---|---|---|---|---|---|---|---|"]
    for r in i3["cost"]:
        L.append(f"| {r['scope']} | {short(r['model'])} | {r['condition']} | {r['n_runs']} | {r['usd_mean']:.5f} | {r['tokens_in_mean']:.0f} | "
                 f"{r['latency_mean_s']:.2f} | {r['usd_total']:.3f} |")
    L += ["", "Total USD from run records vs `data/eval-v2/spend.json` (`runs` entries summed per model; v3-* entries belong to a "
          "later experiment). analysed = the 19,362 analysed rows; v2 records = every record in `runs/v2-*.jsonl` including "
          "leak-excluded tasks and superseded infra retries; pilot/smoke = the other run files.", "",
          "| model | n analysed | analysed USD | v2 records USD | pilot/smoke USD | spend.json runs USD (excl. v3) | spend.json n (excl. v3) | spend.json incl. v3 |",
          "|---|---|---|---|---|---|---|---|"]
    for m, t in i3["totals"].items():
        if m.startswith("spend_json"):
            continue
        L.append(f"| {short(m)} | {t['n_analysed']} | {t['analysed_rows']:.2f} | {t['v2_records_all']:.2f} | {t['pilot_smoke_records']:.2f} | "
                 f"{f(t['spend_json_runs_excl_v3'], 4)} | {t['spend_json_n_excl_v3']} | {f(t['spend_json_runs'], 4)} |")
    L += ["", f"spend.json provider totals (include all harness spend, e.g. oracle/grading and v3): {i3['totals']['spend_json_providers']}; "
          f"notes: {i3['totals']['spend_json_notes']}", ""]
    L += ["## Item 3b. Build side", "",
          "Build time was recorded by the build audit (`scripts/eval_v2/build_adps.py`, field `s` = wall seconds of `ensure_adp`) "
          "in `data/eval-v2/<arm>/tasks.adp_build.jsonl`, one row per task, including the leak-excluded tasks. Tasks with "
          "identical file contents share a workspace, so a later task reuses the build and records ~0 s; the per-build "
          "column takes the max over its tasks. `events.jsonl` in the workspaces holds only disclosure and plan events "
          "(no build duration). Manifests carry `provenance.plan_origin.created_at` and `provenance.built_at`; their "
          "difference is reported as a second, manifest-only measure.", "",
          "| arm | task rows | built ok | median s/task | total s | max s | distinct builds | median s/build |", "|---|---|---|---|---|---|---|---|"]
    for arm, b in i3["build_audit"].items():
        L.append(f"| {arm} | {b['n_task_rows']} | {b['n_ok']} | {b['s_median_per_task']:.2f} | {b['s_total']:.1f} | {b['s_max']:.2f} | "
                 f"{b['n_distinct_builds']} | {f(b['s_median_per_distinct_build_max'])} |")
    ms = i3["manifests"]
    L += ["", f"Builds referenced by C2/C3 runs: {ms['n_builds_used_in_C2_C3_runs']}; planners {ms['planners']}; "
          f"`plan_origin.model` non-null in {ms['plan_origin_model_non_null']} (no LLM planner). built_at - plan created_at: "
          f"median {f(ms['s_plan_to_built_median'])} s, max {f(ms['s_plan_to_built_max'])} s (n {ms['n_with_times']}). "
          f"Workspace events: {ms['events']}.", "",
          "Census (`data/census-holdout/results.jsonl`, field `seconds`; `summary.json` has no timing field, its keys per unit are "
          "units, outcomes, arl, any_suspect, header_units, kinds, errors):", "",
          "| unit | units | with seconds | median s | total s | max s |", "|---|---|---|---|---|---|"]
    for u in ("file", "record"):
        c = i3["census"][u]
        L.append(f"| {u} | {c['n_units']} | {c['n_with_seconds']} | {f(c['seconds_median'])} | {c['seconds_total']:.2f} | {f(c['seconds_max'])} |")
    L += ["", "## Item 3c. Per-question USD difference (break-even arithmetic, not a claim)", "",
          "Filter and unit as item 1a (task-paired means on group A). The build costs $0 in API fees (rule-only, no LLM) and "
          "the build seconds above; a positive difference is extra USD per question under C2.", "",
          "| model | primary | n tasks | USD/question C0i | C2 | C2 - C0i | C2 - C0 | latency C2 - C0i (s) |", "|---|---|---|---|---|---|---|---|"]
    for r in i3["break_even"]:
        L.append(f"| {short(r['model'])} | {r['primary']} | {r['n_tasks']} | {r['usd_C0i']:.6f} | {r['usd_C2']:.6f} | {r['usd_C2_minus_C0i']:+.6f} | "
                 f"{r['usd_C2_minus_C0']:+.6f} | {r['latency_C2_minus_C0i_s']:+.2f} |")
    return "\n".join(L) + "\n"


def main():
    df = load()
    res = {"note": "post hoc, computed after unblinding, not preregistered", "sanity": sanity(df)}
    res["item1"] = item1(df)
    res["item2"] = item2(df)
    res["item3"] = item3(df, res["item1"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "effort_cost.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    md = to_md(res)
    (OUT / "effort_cost.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
