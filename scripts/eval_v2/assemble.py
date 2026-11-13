"""Assemble B1 tasks (design 25 sections 2.3, 2.4): inject, compute gold (repaired) and naive answers with the
validated oracle code, apply the layer move, sample strata, write raw CSVs and tasks.jsonl.

    PYTHONPATH=. .venv/bin/python -m scripts.eval_v2.assemble            # main pool -> data/eval-v2/b1/tasks.jsonl
    PYTHONPATH=. .venv/bin/python -m scripts.eval_v2.assemble --pilot    # pilot datasets -> tasks_pilot.jsonl (all eligible, no quota)

No LLM calls. Candidates for every accepted question and every applicable kind are built first; sampling
(seed 20261115) then enforces: at most 2 injected tasks per question, at most 8 B1-A tasks per dataset, targets
A 300 / S 150 / O 100, stratified round-robin over (kind x answer type) cells.
"""

import argparse
import json
import random
import re
import shutil
from collections import Counter, defaultdict

import pandas as pd
from scripts.eval_v2.common import B1, DB_DIR, ROOT, SAMPLE_SEED, read_jsonl
from scripts.eval_v2.compare import compare
from scripts.eval_v2.inject import KINDS, inject, seed_for
from scripts.eval_v2.sandbox import run_jobs

A_KINDS, O_KINDS, U_KINDS = {"K1", "K3", "K6"}, {"K7", "K8"}, {"K4"}
# A is drawn above the 300 it needs: the leak audit (design 25 2.5) later drops about 15% of A, symmetrically.
TARGETS = {"A": 360, "O": 100, "S": 150}
U_TARGET = 100
MAX_PER_QUESTION = 2
MAX_A_PER_DATASET = 8
TMP = B1 / "_tmp"


def stratum_of(kind: str, naive: str, gold: str, atype: str, fmt: str | None = None) -> tuple[str, str | None]:
    """Layer rule: K2 and uninjected originals are S by construction; A/O/U kinds move to S when naive equals gold.

    K3 in the "(est.)" annotation format goes to U (design 25 v1.2): whether an estimated value belongs in the
    answer is a judgment call, so its gold is ambiguous in the same way as K4's header unit.
    """
    if kind in ("ORIG", "K2"):
        return "S", None
    if kind == "K3" and fmt == "annot":
        home = "U"
    else:
        home = "A" if kind in A_KINDS else "O" if kind in O_KINDS else "U"
    return ("S", home) if compare(naive, gold, atype) else (home, None)


def _name(ds: str) -> str:
    return re.sub(r"^\d+_", "", ds).lower()


def build_candidates(oracle: list[dict], workers: int = 10) -> tuple[list[dict], Counter]:
    """One candidate per (accepted question, applicable kind) with gold/naive outputs. Counts drop reasons."""
    drops: Counter = Counter()
    cands: list[dict] = []
    TMP.mkdir(parents=True, exist_ok=True)
    by_ds = defaultdict(list)
    for r in oracle:
        by_ds[r["dataset"]].append(r)
    for ds, recs in sorted(by_ds.items()):
        df = pd.read_parquet(DB_DIR / ds / "all.parquet")
        pending = []  # (cand, role->table)
        for r in recs:
            if r["original_answer"] is None:
                drops["original_run_failed"] += 1
                continue
            for kind in ["ORIG", *KINDS]:
                if kind == "ORIG":
                    c = {"kind": "ORIG", "oracle": r, "inj": None, "record": {"kind": "ORIG"}, "gold": r["original_answer"], "naive": r["original_answer"]}
                    cands.append(c)
                    continue
                inj = inject(kind, df, r["qid"], r["columns_used"], _name(ds))
                if inj is None:
                    drops[f"{kind}:not_applicable"] += 1
                    continue
                c = {"kind": kind, "oracle": r, "inj": inj}
                roles = {}
                if kind in ("K1", "K2") or (kind == "K6" and inj.record["variant"] == "b"):
                    roles["gold"] = inj.repaired
                else:
                    c["gold"] = r["original_answer"]
                if kind == "K2":
                    c["naive"] = None  # filled below: equals repaired by definition (TRY_CAST -> NULL), verified
                    col = inj.record["target"]
                    if not pd.Series(inj.naive[col].to_numpy()).equals(pd.Series(inj.repaired[col].to_numpy())):
                        roles["naive"] = inj.naive
                        drops["K2:naive_differs_from_repaired_ran_oracle"] += 1
                else:
                    roles["naive"] = inj.naive
                pending.append((c, roles))
        jobs, owners = [], {}
        for i, (c, roles) in enumerate(pending):
            for role, tbl in roles.items():
                p = TMP / f"{i}_{role}.parquet"
                tbl.to_parquet(p, index=False)
                jid = f"{i}|{role}"
                jobs.append({"id": jid, "code": c["oracle"]["code"], "table": str(p)})
                owners[jid] = (c, role)
        for res in run_jobs(jobs, workers=workers):
            c, role = owners[res["id"]]
            c[f"{role}_res"] = res
        shutil.rmtree(TMP, ignore_errors=True)
        TMP.mkdir(parents=True, exist_ok=True)
        for c, roles in pending:
            bad = [c[f"{k}_res"]["err"] for k in roles if not c[f"{k}_res"]["ok"]]
            if bad:
                drops[f"{c['kind']}:oracle_error"] += 1
                continue
            if "gold" in roles:
                c["gold"] = c["gold_res"]["out"]
            if "naive" in roles:
                c["naive"] = c["naive_res"]["out"]
            elif c["kind"] == "K2":
                c["naive"] = c["gold"]
            c["record"] = c["inj"].record
            c["inj"] = None  # tables are rebuilt deterministically for the selected tasks only
            for k in ("gold_res", "naive_res"):
                c.pop(k, None)
            cands.append(c)
    shutil.rmtree(TMP, ignore_errors=True)
    return cands, drops


def classify(cands: list[dict], drops: Counter) -> list[dict]:
    out = []
    for c in cands:
        r = c["oracle"]
        atype = r["type"]
        if str(c["gold"]).strip("[]'\" ") in ("nan", "", "None", "NaT", "<NA>"):
            drops[f"{c['kind']}:null_gold"] += 1
            continue
        st, moved = stratum_of(c["kind"], c["naive"], c["gold"], atype, (c.get("record") or {}).get("format"))
        c.update(stratum=st, moved_from=moved, qid=r["qid"], dataset=r["dataset"], atype=atype)
        out.append(c)
    return out


def sample(pool: list[dict], quota: dict[str, int | None], seed: int = SAMPLE_SEED) -> list[dict]:
    """Stratified seeded selection. quota None = take every eligible candidate (pilot). Caps as in the module docstring.
    S is filled in two passes: uninjected originals first (up to half of the S quota, preferring questions that already
    carry a selected injected task), then K2 and answer-unchanged tasks round-robin over (kind x answer type)."""
    rng = random.Random(seed)
    per_q: Counter = Counter()
    a_per_ds: Counter = Counter()
    chosen: list[dict] = []
    picked_q: set = set()
    s_quota = quota.get("S")
    passes = [("A", "A", quota.get("A")), ("O", "O", quota.get("O")), ("U", "U", quota.get("U")),
              ("S", "S-orig", None if s_quota is None else s_quota // 2), ("S", "S-rest", s_quota)]
    for st, label, limit in passes:
        cells: dict[tuple, list[dict]] = defaultdict(list)
        for c in pool:
            if c["stratum"] != st:
                continue
            if label == "S-orig" and c["kind"] != "ORIG":
                continue
            if label == "S-rest" and c["kind"] == "ORIG":
                continue
            cells[(c["kind"] if st != "S" or c["kind"] in ("ORIG", "K2") else f"{c['kind']}>S", c["atype"])].append(c)
        for k in sorted(cells):
            cells[k].sort(key=lambda c: c["qid"] + c["kind"])
            rng.shuffle(cells[k])
            if label == "S-orig":  # pop() takes from the end: put originals of already-sampled questions last
                cells[k].sort(key=lambda c: c["qid"] in picked_q)
        n = sum(c["stratum"] == "S" for c in chosen) if label == "S-rest" else 0
        keys = sorted(cells)
        while keys and (limit is None or n < limit):
            nxt = []
            for k in keys:
                lst = cells[k]
                while lst:
                    c = lst.pop()
                    if c["kind"] != "ORIG" and per_q[c["qid"]] >= MAX_PER_QUESTION:
                        continue
                    if st == "A" and limit is not None and a_per_ds[c["dataset"]] >= MAX_A_PER_DATASET:
                        continue
                    chosen.append(c)
                    n += 1
                    if c["kind"] != "ORIG":
                        per_q[c["qid"]] += 1
                    if st == "A":
                        a_per_ds[c["dataset"]] += 1
                    picked_q.add(c["qid"])
                    break
                if lst:
                    nxt.append(k)
                if limit is not None and n >= limit:
                    break
            keys = nxt
    return chosen


def write_tasks(chosen: list[dict], tasks_path, pilot: bool) -> list[dict]:
    root = B1 / ("tasks_pilot" if pilot else "tasks")
    rows = []
    for c in chosen:
        r = c["oracle"]
        tid = f"b1-{r['qid'].replace('#', '-q')}-{c['kind']}"
        raw_dir = root / tid / "raw"
        shutil.rmtree(root / tid, ignore_errors=True)
        raw_dir.mkdir(parents=True)
        if c["kind"] == "ORIG":
            name = _name(r["dataset"])
            files = {f"{name}.csv": pd.read_parquet(DB_DIR / r["dataset"] / "all.parquet")}
            record = {"kind": "ORIG"}
        else:
            inj = inject(c["kind"], pd.read_parquet(DB_DIR / r["dataset"] / "all.parquet"), r["qid"], r["columns_used"], _name(r["dataset"]))
            files, record = inj.raw_files, inj.record
            assert record["seed"] == c["record"]["seed"] and record["target"] == c["record"]["target"]
        for fn, d in files.items():
            d.to_csv(raw_dir / fn, index=False)
        (root / tid / "injection.json").write_text(json.dumps(record, ensure_ascii=False, default=str))
        summary = {k: v for k, v in record.items() if k not in ("cells", "duplicated_rows")}
        rows.append({
            "task_id": tid, "arm": "B1", "stratum": c["stratum"], "kind": c["kind"], "moved_from": c["moved_from"],
            "dataset": r["dataset"], "qid": r["qid"], "question": r["question"], "answer_type": r["type"],
            "gold": c["gold"], "naive": c["naive"], "original_answer": r["original_answer"],
            "files": [str((raw_dir / fn).relative_to(ROOT)) for fn in files],
            "injection": summary, "injection_file": str((root / tid / "injection.json").relative_to(ROOT)),
            "oracle_id": r["oracle_id"],
        })
    tasks_path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
    return rows


def supply_table(oracle_all, oracle_acc, pool, tasks, drops) -> str:
    L = []
    L.append(f"candidates (questions in scope with oracle attempts): {len(oracle_all)}  accepted oracles: {len(oracle_acc)}")
    L.append("accepted by answer type: " + str(dict(Counter(r['type'] for r in oracle_acc))))
    L.append("drops: " + str(dict(drops)))
    L.append("\neligible pool (before sampling) stratum x kind: ")
    L.append(str(dict(sorted(Counter((c['stratum'], c['kind']) for c in pool).items()))))
    L.append("\ntasks: stratum x kind")
    tk = Counter((t["stratum"], t["kind"] if not t["moved_from"] else t["kind"] + ">S") for t in tasks)
    for k, v in sorted(tk.items()):
        L.append(f"  {k[0]} {k[1]:6s} {v}")
    L.append("\ntasks: stratum x answer type")
    for k, v in sorted(Counter((t["stratum"], t["answer_type"]) for t in tasks).items()):
        L.append(f"  {k[0]} {k[1]:14s} {v}")
    L.append("\nclusters (datasets) per stratum: " + str({s: len({t['dataset'] for t in tasks if t['stratum'] == s}) for s in "AUSO"}))
    L.append("tasks per stratum: " + str(dict(Counter(t['stratum'] for t in tasks))))
    L.append(f"questions covered: {len({t['qid'] for t in tasks})}  datasets: {len({t['dataset'] for t in tasks})}")
    return "\n".join(L)


def _qid_of(c: dict, acc: list[dict]) -> str:
    """Caches written before qid was stored: oracle_id hashes the code, so two questions can share it. The injection
    seed is derived from (qid, kind), which picks the question out; an ORIG candidate's outputs pick it out instead."""
    same = [r for r in acc if r["oracle_id"] == c["oid"]]
    if len(same) == 1:
        return same[0]["qid"]
    if c["kind"] == "ORIG":
        hit = [r for r in same if str(r["original_answer"]) == str(c["gold"])]
    else:
        hit = [r for r in same if seed_for(r["qid"], c["kind"]) == c["record"]["seed"]]
    if len(hit) != 1:
        raise SystemExit(f"cannot tell which question oracle {c['oid']} ({c['kind']}) belongs to; rebuild without --reuse")
    return hit[0]["qid"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--reuse", action="store_true", help="reuse the cached candidate outputs (skip the oracle runs)")
    args = ap.parse_args()
    pilot_ds = set(json.loads((B1 / "pilot_datasets.json").read_text())["datasets"])
    allrecs = [r for r in read_jsonl(B1 / "oracle.jsonl") if (r["dataset"] in pilot_ds) == args.pilot]
    acc = [r for r in allrecs if r["status"] == "accepted"]
    cache = B1 / ("_cands_pilot.json" if args.pilot else "_cands.json")
    if args.reuse and cache.exists():
        saved = json.loads(cache.read_text())
        by_key = {(r["oracle_id"], r["qid"]): r for r in acc}
        cands = [{**c, "oracle": by_key[(c["oid"], c.get("qid") or _qid_of(c, acc))], "inj": None} for c in saved["cands"]]
        drops = Counter(saved["drops"])
    else:
        cands, drops = build_candidates(acc, args.workers)
        cache.write_text(json.dumps({"drops": dict(drops), "cands": [
            {"kind": c["kind"], "oid": c["oracle"]["oracle_id"], "qid": c["oracle"]["qid"], "gold": c["gold"], "naive": c["naive"], "record": c["record"]}
            for c in cands]}, default=str))
    pool = classify(cands, drops)
    quota = {"A": None, "O": None, "U": None, "S": None} if args.pilot else {**TARGETS, "U": U_TARGET}
    chosen = sample(pool, quota)
    path = B1 / ("tasks_pilot.jsonl" if args.pilot else "tasks.jsonl")
    tasks = write_tasks(chosen, path, args.pilot)
    text = supply_table(allrecs, acc, pool, tasks, drops)
    (B1 / ("supply_pilot.txt" if args.pilot else "supply.txt")).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
