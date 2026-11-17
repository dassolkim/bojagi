"""Design 25 2.5 leak audit over a task file, and the exclusion flag it implies.

    .venv/bin/python scripts/eval_v2/apply_leak_audit.py --tasks data/eval-v2/b1/tasks.jsonl [--workers 8]

Writes next to the task file (nothing is overwritten):
  leak_audit.jsonl     one row per task: gold and NAIVE visibility per condition and surface, review reasons, excluded
  tasks.audited.jsonl  the task rows plus `leak` = {gold: {C0,C0i,C1,C1p,C2,C3: bool}, naive: {...}, excluded, reasons,
                       review}
(for tasks_pilot.jsonl the names are leak_audit_pilot.jsonl / tasks_pilot.audited.jsonl). No LLM, no network.

Rules (interpretations in the build report):
  - A condition's context is what the agent can read without computing: C0/C0i the file list, C1 the profile block,
    C1p the unrelated card block, C2 the SKILL.md card plus describe_dataset output, C3 nothing.
  - Symmetric exclusion: excluded = gold visible in ANY condition's context, except gold kinds that must not trigger
    it automatically: boolean and label (not auditable by value), a category of at most 2 characters, and a list[category]
    with an element of at most 2 characters. Those hits are listed under `review` and the task stays in.
  - A list gold counts as visible when every element is found (context_audit.audit_text); `any` is kept in the audit.
  - `weak`: a number or list[number] gold made only of integers with |value| < 100 (appears in almost any text).
    A visible weak gold is listed for review and kept, like a short category gold.
  - A category or list[category] gold seen as a data value stays in the primary analysis (`strict_excluded` drops it).
  - Tasks in unwinnable.json (winnable_check.py) are excluded from every condition.
"""

import argparse
import random
import json
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]

import compare as cmp  # noqa: E402
import context_audit as CA  # noqa: E402
import run as R  # noqa: E402

CONDS = ("C0", "C0i", "C1", "C1p", "C2", "C3")
SHORT = 2

_G: dict = {}


def typed(raw, atype: str):
    """Task gold/naive strings -> the typed value context_audit expects, or None when not auditable."""
    if raw is None:
        return None
    try:
        if atype == "number":
            return cmp._to_float(raw)
        if atype == "category":
            return str(raw).strip(cmp.STRIP_CHARS)
        if atype == "boolean":
            return str(raw)
        items = [v.strip(cmp.STRIP_CHARS + "\t\n") for v in cmp._split_list(raw)]
        items = [v for v in items if v != ""]
        return [cmp._to_float(v) for v in items] if atype == "list[number]" else items
    except ValueError:
        return None


WEAK_INT = 100


def short_gold(g, atype: str) -> bool:
    if atype == "category":
        return len(CA._norm(g)) <= SHORT
    if atype == "list[category]":
        return any(len(CA._norm(x)) <= SHORT for x in g)
    return False


def weak_gold(g, atype: str) -> bool:
    vals = [g] if atype == "number" else g if atype == "list[number]" else []
    return bool(vals) and all(float(v).is_integer() and abs(v) < WEAK_INT for v in vals)


def _init(pool: list[dict], cards: dict) -> None:
    _G["pool"], _G["cards"] = pool, cards


def _adp_or_none(t: dict):
    """A task bojagi cannot build has no C2/C1p/C3 context to leak through; the run records it as adp_build."""
    from adp_cache import AdpBuildError, ensure_adp

    try:
        return ensure_adp(R.task_files(t), t["dataset"], adp=Path(t["adp"]) if t.get("adp") else None, selector=t.get("selector"))
    except AdpBuildError:
        return None


def _audit_one(t: dict) -> dict:
    from conditions import TaskMaterial, render_system

    pool, cards = _G["pool"], _G["cards"]
    mat = TaskMaterial(task=t, files=R.task_files(t))
    from adp_cache import ensure_adp

    mat.adp = _adp_or_none(t)
    donors = R.donors_for(t, pool, cards)
    ctx = CA.contexts(mat, donors)
    ctx["C0"] = {"files": render_system("C0", mat).context}
    ctx["C3"] = {"none": ""}
    at = t["answer_type"]
    out = {"task_id": t["task_id"], "stratum": t["stratum"], "kind": t["kind"], "answer_type": at}
    rng = random.Random(f"decoy-20261119-{t['task_id']}")
    others = [o for o in pool if o["answer_type"] == at and o["dataset"] != t["dataset"]]
    decoy = rng.choice(others)["gold"] if others else None
    for label, raw in (("gold", t["gold"]), ("naive", t.get("naive")), ("decoy", decoy)):
        v = typed(raw, at)
        per = {}
        for cond in CONDS:
            surf = ctx.get("C0" if cond == "C0i" else cond, {})
            res = {name: (CA.audit_text(text, v, at) if v is not None else {"auditable": False, "found": False, "detail": "unparsed"})
                   for name, text in surf.items()}
            per[cond] = {
                "visible": any(r["found"] for r in res.values()),
                "any": any(r.get("any", r["found"]) for r in res.values()),
                "surfaces": {n: r["found"] for n, r in res.items()},
            }
        out[label] = per
        out[f"{label}_value"] = v
    g = out["gold_value"]
    out["short_gold"] = bool(g is not None and short_gold(g, at))
    out["weak"] = bool(g is not None and weak_gold(g, at))
    out["auditable"] = at not in ("boolean", "label") and g is not None
    return out


def decide(r: dict) -> dict:
    vis = {c: r["gold"][c]["visible"] for c in CONDS}
    hit = any(vis.values())
    review, excluded, reasons = [], False, []
    strict = hit and not r["short_gold"] and not r["weak"]
    if hit and r["short_gold"]:
        review.append("short_category_gold_visible")
    elif hit and r["weak"]:
        review.append("small_integer_gold_visible")
    elif hit and r["answer_type"] in ("category", "list[category]"):
        # A category label shown as a data value does not say which label answers the question (design 25 2.5 v1.1);
        # these tasks stay in the primary analysis and leave in the strict sensitivity analysis.
        review.append("category_value_visible")
    elif hit:
        excluded = True
    if strict:
        reasons = [c for c, v in vis.items() if v]
    if r["answer_type"] == "boolean":
        review.append("boolean_not_auditable")
    return {
        "gold": vis,
        "naive": {c: r["naive"][c]["visible"] for c in CONDS},
        "excluded": excluded,
        "strict_excluded": strict,
        "reasons": reasons,
        "review": review,
        "weak": r["weak"],
        "auditable": r["auditable"],
    }


def supply_table(rows: list[dict]) -> str:
    """Post-exclusion supply: stratum x kind x answer type, tasks and dataset clusters, before -> after."""
    from collections import Counter

    kept = [r for r in rows if not r["leak"]["excluded"]]
    out = ["stratum  kind    answer type       before  after  (excluded)"]
    keyf = lambda r: (r["stratum"], r["kind"] + (">S" if r.get("moved_from") else ""), r["answer_type"])  # noqa: E731
    b, a = Counter(map(keyf, rows)), Counter(map(keyf, kept))
    for k in sorted(b):
        out.append(f"{k[0]:8} {k[1]:7} {k[2]:16} {b[k]:6} {a[k]:6}  ({b[k] - a[k]})")
    out.append("")
    for st in "AUSO":
        rs = [r for r in rows if r["stratum"] == st]
        ks = [r for r in kept if r["stratum"] == st]
        out.append(
            f"stratum {st}: tasks {len(rs)} -> {len(ks)}; dataset clusters {len({r['dataset'] for r in rs})} -> "
            f"{len({r['dataset'] for r in ks})}; questions {len({r['qid'] for r in ks})}; max tasks per cluster "
            f"{max(Counter(r['dataset'] for r in ks).values(), default=0)}"
        )
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    pool = R.load_tasks(args.tasks)
    from adp_cache import ensure_adp

    cards = {}
    for t in pool:
        a = _adp_or_none(t)
        if a:
            cards[t["task_id"]] = a.card
    with Pool(args.workers, initializer=_init, initargs=(pool, cards)) as p:
        rows = p.map(_audit_one, pool, chunksize=4)
    d = args.tasks.parent
    audit_p = d / ("leak_audit.jsonl" if args.tasks.stem == "tasks" else f"leak_audit_{args.tasks.stem.removeprefix('tasks_')}.jsonl")
    out_p = d / (args.tasks.stem + ".audited.jsonl")
    leak = {r["task_id"]: decide(r) for r in rows}
    unwin_p = d / "unwinnable.json"
    unwinnable = json.loads(unwin_p.read_text()) if unwin_p.exists() else {}
    for tid, v in leak.items():
        if tid in unwinnable:  # winnable_check.py: no answer can match the stored gold; out of every condition
            v.update(excluded=True, strict_excluded=True, reasons=[*v["reasons"], "unwinnable_gold"])
    audit_p.write_text("".join(json.dumps(r | {"decision": leak[r["task_id"]]}, ensure_ascii=False) + "\n" for r in rows))
    out_p.write_text("".join(json.dumps(t | {"leak": leak[t["task_id"]]}, ensure_ascii=False) + "\n" for t in pool))
    n_ex = sum(v["excluded"] for v in leak.values())
    for at in sorted({r["answer_type"] for r in rows}):
        sub = [r for r in rows if r["answer_type"] == at and r.get("decoy_value") is not None]
        if sub:
            real = sum(any(r["gold"][c]["visible"] for c in CONDS) for r in sub)
            fake = sum(any(r["decoy"][c]["visible"] for c in CONDS) for r in sub)
            print(f"chance control {at}: gold visible {real}/{len(sub)}, decoy gold from another dataset visible {fake}/{len(sub)}")
    print(f"{len(rows)} tasks, {n_ex} excluded -> {audit_p}, {out_p}")
    table = supply_table([t | {"leak": leak[t["task_id"]]} for t in pool])
    (d / f"supply_post_audit_{args.tasks.stem}.txt").write_text(table + "\n")
    print(table)


if __name__ == "__main__":
    main()
