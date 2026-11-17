"""Exploratory (post hoc, after unblinding): per-model cost, tokens, tool calls and latency of C2 (bojagi) against C0i
(one-line instruction) on B1-A, paired by task, with a dataset-cluster bootstrap 95% interval for the C2/C0i ratio.
Kept outside scripts/eval_v2/ so the frozen manifest is untouched. Doc 26 section 3.7.

    .venv/bin/python scripts/eval_v2_explore/cost_vs_instruction.py
"""

import collections
import glob
import json

import numpy as np

T = {json.loads(x)["task_id"]: json.loads(x) for x in open("data/eval-v2/b1/tasks.audited.jsonl")}
R: dict = collections.defaultdict(list)
for f in glob.glob("data/eval-v2/runs/v2-b1-*.jsonl"):
    for line in open(f):
        r = json.loads(line)
        t = T[r["task_id"]]
        if t["stratum"] == "A" and not t["leak"]["excluded"]:
            R[(r["model"], r["task_id"], r["condition"])].append(r)

METRICS = {
    "usd": lambda r: r["usd"] or 0,
    "tokens_in": lambda r: r["tokens_in"] or 0,
    "query_sql": lambda r: (r.get("tool_calls_by_tool") or {}).get("query_sql", 0),
    "tool_calls": lambda r: r["tool_calls"] or 0,
    "latency_s": lambda r: r["latency_s"] or 0,
}
rng = np.random.default_rng(20261119)
print("| model | metric | C0 | C0i | C2 | C2/C0i [95%] |\n|---|---|---|---|---|---|")
for model in sorted({k[0] for k in R}):
    tids = sorted({k[1] for k in R if k[0] == model and (model, k[1], "C2") in R and (model, k[1], "C0i") in R})
    by_ds = collections.defaultdict(list)
    for i, t in enumerate(tids):
        by_ds[T[t]["dataset"]].append(i)
    keys = list(by_ds)
    for name, f in METRICS.items():
        v = {c: np.array([np.mean([f(r) for r in R[(model, t, c)]]) for t in tids]) for c in ("C0", "C0i", "C2")}
        boots = []
        for _ in range(4000):
            idx = [i for k in rng.choice(keys, len(keys)) for i in by_ds[k]]
            boots.append(v["C2"][idx].mean() / v["C0i"][idx].mean())
        lo, hi = np.percentile(boots, [2.5, 97.5])
        print(f"| {model.split('/')[-1]} | {name} | {v['C0'].mean():.4g} | {v['C0i'].mean():.4g} | {v['C2'].mean():.4g} | "
              f"{v['C2'].mean() / v['C0i'].mean():.2f} [{lo:.2f}, {hi:.2f}] |")
