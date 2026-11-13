"""Independent spot check: rebuild naive and gold for N tasks from the raw CSVs and the injection record with plain
pandas (no inject.py code), run the stored oracle code in-process, compare with tasks.jsonl.

    PYTHONPATH=. .venv/bin/python -m scripts.eval_v2.spotcheck --n 10
"""

import argparse
import json
import random

import numpy as np
import pandas as pd
from scripts.eval_v2.common import B1, ROOT, read_jsonl
from scripts.eval_v2.compare import compare, normalize_output


def run(code: str, df: pd.DataFrame) -> str:
    ns = {"pd": pd, "np": np}
    exec(code, ns)
    return normalize_output(ns["answer"](df.copy()))


def rebuild(task: dict) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """(naive table, gold table or None when gold == original answer is expected)."""
    inj = json.loads((ROOT / task["injection_file"]).read_text())
    files = [pd.read_csv(ROOT / f) for f in task["files"]]
    kind, tgt = task["kind"], inj.get("target")
    if kind == "ORIG":
        return files[0], files[0]
    raw = files[0]
    if kind == "K1":
        naive = raw
        gold = raw.copy()
        gold[tgt] = gold[tgt].mask(gold[tgt] == inj["sentinel"]).astype(float)
        return naive, gold
    if kind in ("K2", "K3"):
        naive = raw.copy()
        naive[tgt] = pd.to_numeric(raw[tgt], errors="coerce")
        if kind == "K2":
            return naive, naive
        gold = raw.copy()  # strip thousand separators and the "(est.)" note
        gold[tgt] = pd.to_numeric(raw[tgt].astype(str).str.replace(",", "").str.replace(" (est.)", "", regex=False))
        return naive, gold
    if kind == "K4":
        gold = raw.rename(columns={f"{tgt} (thousands)": tgt})
        gold[tgt] = gold[tgt] * 1000
        naive = raw.rename(columns={f"{tgt} (thousands)": tgt})
        return naive, gold
    if kind == "K6":
        return files[0], pd.concat(files, ignore_index=True)
    if kind == "K7":  # gold is the original table: the DataBench parquet itself (dedup by key could also drop natural duplicates)
        orig = pd.read_parquet(ROOT / f"data/ext/databench/data/{task['dataset']}/all.parquet")
        assert len(raw) == len(orig) + inj["n_duplicates"]
        return raw, orig
    if kind == "K8":
        gold = raw.copy()
        gold[tgt] = gold[tgt].astype(float)  # x10 perturbation can make an int column read back as int; originals may be x.0
        idx = [c["row"] for c in inj["cells"]]
        gold.loc[idx, tgt] = [c["original"] for c in inj["cells"]]
        return raw, gold
    raise ValueError(kind)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--tasks", default="tasks.jsonl")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    tasks = read_jsonl(B1 / a.tasks)
    oracle = {r["qid"]: r for r in read_jsonl(B1 / "oracle.jsonl") if r["status"] == "accepted"}
    rng = random.Random(a.seed)
    by_kind: dict[str, list] = {}
    for t in tasks:
        by_kind.setdefault(t["kind"], []).append(t)
    picks = []
    kinds = sorted(by_kind)
    while len(picks) < a.n:  # round robin over kinds so every injector is spot-checked
        for k in kinds:
            if len(picks) < a.n and by_kind[k]:
                picks.append(by_kind[k].pop(rng.randrange(len(by_kind[k]))))
    bad = 0
    for t in picks:
        code = oracle[t["qid"]]["code"]
        naive_t, gold_t = rebuild(t)
        try:
            naive, gold = run(code, naive_t), run(code, gold_t)
        except Exception as e:
            print(f"{t['task_id']:40s} ERROR {type(e).__name__}: {str(e)[:80]}")
            bad += 1
            continue
        ok_g, ok_n = compare(gold, t["gold"], t["answer_type"]), compare(naive, t["naive"], t["answer_type"])
        bad += not (ok_g and ok_n)
        print(f"{t['task_id']:40s} {t['stratum']} gold_match={ok_g} naive_match={ok_n}  gold={t['gold'][:30]} naive={t['naive'][:30]}")
    print(f"{len(picks) - bad}/{len(picks)} tasks reproduced")


if __name__ == "__main__":
    main()
