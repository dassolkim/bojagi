"""B3 (design 25 section 4): AnTBench detection tasks, outside bojagi's scope. No LLM calls.

    .venv/bin/python scripts/eval_v2/b3_antbench.py [--check-airt] [--out data/eval-v2/b3/tasks.jsonl]

Data (Apache-2.0, https://github.com/Wei12097/AnTBench): data/ext/antbench/all.json + csv/<FileName>.csv (gitignored).
Pairing: every Wrong record has a Correct twin = same Question on the clean table (`employment-5-1` -> `employment-5`). Sample: `PER_TYPE` Wrong records per ErrorType (seed 20261118) + their twins.
`detection_scores` replicates evaluation/evaluate_results.py label mode (macro F1, Wrong recall, Correct F1, per type).
"""

import argparse
import hashlib
import json
import shutil
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

ANT = ROOT / "data/ext/antbench"
SEED = 20261118
# Wrong records per ErrorType. Equal-ish allocation (min 20 per type so each type reports), the rest to Calculation:
# 100 + 20*5 = 200. Proportional allocation would leave General Knowledge with 5.
PER_TYPE = {
    "Calculation": 100,
    "Statistics": 20,
    "Row/Col Duplicate": 20,
    "Rule Conflict": 20,
    "Row/Col Head Name Error": 20,
    "General Knowledge": 20,
}
DEFINITIONS = (
    "Anomaly types: Calculation error (derived values inconsistent with the values they come from, incl. totals and "
    "statistics); Knowledge conflict (table content contradicts established facts); Logical conflict (violates a "
    "deterministic rule, e.g. a value outside its valid range or contradictory fields); Header name error (a header "
    "does not match the values under it); Duplication error (duplicated identifiers or duplicated rows/columns)."
)
FRAME = (
    "Examine the table for anomalies that are relevant to the following question. {defs}\n\n"
    "Question: {q}\n\n"
    'Judge the table, not the question: answer "Wrong" if the table contains an anomaly relevant to this question '
    'that makes it unfit to answer it reliably, otherwise "Correct".'
)


def load_all(path: Path = ANT / "all.json") -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def twin_key(r: dict) -> tuple[str, str]:
    """(clean table name, Question). A Wrong table `employment-5-1` is a corrupted copy of the clean `employment-5`."""
    base = r["FileName"].rsplit("-", 1)[0] if r["Label"] == "Wrong" else r["FileName"]
    return base, r["Question"]


def pairs(records: list[dict]) -> list[tuple[dict, dict]]:
    """(Wrong, Correct twin): the Correct record with the same clean table and Question. Several Wrong records can
    share one twin (same base table + Question, different corruption); the twin is then the same Correct row, and
    `sample_pairs` never takes two Wrong records of one key. Wrong records whose file name is also a Correct file are skipped (the same table
    would carry both labels; 2 in AnTBench). Raises if another Wrong record has no twin."""
    twins: dict[tuple, dict] = {}
    clean_files = {r["FileName"] for r in records if r["Label"] == "Correct"}
    for r in sorted(records, key=lambda x: x["id"]):
        if r["Label"] == "Correct":
            twins.setdefault(twin_key(r), r)
    out = []
    for r in records:
        if r["Label"] != "Wrong" or r["FileName"] in clean_files:
            continue  # a Wrong record whose file is also a Correct file (AnTBench ids 264, ...) is label-ambiguous
        t = twins.get(twin_key(r))
        if t is None:
            raise ValueError(f"no Correct twin for id {r['id']}")
        out.append((r, t))
    return out


def sample_pairs(
    prs: list[tuple[dict, dict]], seed: int = SEED, per_type: dict[str, int] = PER_TYPE
) -> list[tuple[dict, dict]]:
    """Per ErrorType, a seeded draw of Wrong records whose twin key has not been used yet (so every Correct twin is a
    distinct task); types are drawn in sorted order, so the result is deterministic per seed."""
    by_type: dict[str, list] = defaultdict(list)
    for w, c in prs:
        by_type[w["ErrorType"]].append((w, c))
    rng = random.Random(seed)
    used: set[tuple] = set()
    out = []
    for et in sorted(per_type):
        pool = sorted(by_type.get(et, []), key=lambda p: p[0]["id"])
        rng.shuffle(pool)
        got = []
        for w, c in pool:
            k = twin_key(c)
            if k not in used:
                used.add(k)
                got.append((w, c))
            if len(got) == per_type[et]:
                break
        if len(got) < per_type[et]:
            raise ValueError(f"{et}: only {len(got)} usable Wrong records")
        out += got
    return sorted(out, key=lambda p: p[0]["id"])


NEUTRAL = ROOT / "data/eval-v2/b3/files"


def neutral_copy(file_name: str) -> Path:
    """AnTBench names a corrupted copy `<base>-<k>` and the clean table `<base>`, so the file name alone gives the
    label away. Every condition gets the same table under a name that carries no label (`t_<hash>.csv`)."""
    src = ANT / "csv" / f"{file_name}.csv"
    dst = NEUTRAL / f"t_{hashlib.sha256(f'b3-neutral|{file_name}'.encode()).hexdigest()[:10]}.csv"
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    return dst


def task_for(rec: dict, error_type: str, pair_id: int) -> dict:
    wrong = rec["Label"] == "Wrong"
    csv = neutral_copy(rec["FileName"])
    return {
        "task_id": f"b3-{rec['id']}-{'W' if wrong else 'C'}",
        "arm": "B3",
        "stratum": error_type,  # a Correct twin carries its Wrong partner's ErrorType (per-type false-alarm rate)
        "kind": error_type if wrong else "none",
        "dataset": twin_key(rec)[0],  # cluster = the clean base table a Wrong copy and its twin share
        "source_file": rec["FileName"],
        "question": FRAME.format(defs=DEFINITIONS, q=rec["Question"]),
        "raw_question": rec["Question"],
        "answer_type": "label",
        "gold": rec["Label"],
        "naive": None,
        "files": [str(csv.relative_to(ROOT))],
        "antbench_id": rec["id"],
        "pair_id": pair_id,
        "error_type": rec["ErrorType"],
        "error_location": rec["ErrorLocation"],
        "source": "AnTBench (Apache-2.0) data/all.json",
    }


def build_tasks(seed: int = SEED) -> list[dict]:
    chosen = sample_pairs(pairs(load_all()), seed)
    tasks = []
    for w, c in chosen:
        tasks.append(task_for(w, w["ErrorType"], c["id"]))
        tasks.append(task_for(c, w["ErrorType"], w["id"]))
    return tasks


# ---- scoring: replicates AnTBench evaluation/evaluate_results.py (label mode) ----------------------------------
def _norm(v) -> str | None:
    """Same as scripts/eval_v2/answer.norm_label."""
    import re

    return {"correct": "Correct", "wrong": "Wrong"}.get(re.sub(r"[^a-z]", "", str(v).lower()))


def _prf(true: list[str], pred: list[str], label: str) -> tuple[float, float, float]:
    tp = sum(t == label and p == label for t, p in zip(true, pred, strict=True))
    fp = sum(t != label and p == label for t, p in zip(true, pred, strict=True))
    fn = sum(t == label and p != label for t, p in zip(true, pred, strict=True))
    pr = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    return pr, rc, (2 * pr * rc / (pr + rc) if pr + rc else 0.0)


def detection_scores(rows: list[dict]) -> dict:
    """rows: {gold|label, pred|answer (anything or None), error_type|kind|stratum}. AnTBench rule: a prediction that is
    neither Correct nor Wrong counts as the opposite of the true label (always an error). ErrorType 'Statistics' is
    merged into 'Calculation' for the per-type F1, as in evaluate_results.py. All values in percent, like the original.
    The per-type F1 is the AnTBench one (Wrong-class F1 inside the type, with the type's Correct rows as negatives)."""
    true, pred, et = [], [], []
    for r in rows:
        t = _norm(r.get("gold", r.get("label")))
        if t is None:
            continue
        p = _norm(r.get("pred", r.get("answer")))
        if p is None:
            p = "Correct" if t == "Wrong" else "Wrong"
        true.append(t)
        pred.append(p)
        et.append(r.get("error_type") or r.get("stratum") or "")
    if not true:
        return {}
    wp, wr, wf = _prf(true, pred, "Wrong")
    _, _, cf = _prf(true, pred, "Correct")
    groups: dict[str, list[int]] = defaultdict(list)
    for i, e in enumerate(et):
        groups[("Calculation" if e == "Statistics" else e)].append(i)
    typed = {}
    for g, idx in groups.items():
        if g == "":
            continue
        _, _, f = _prf([true[i] for i in idx], [pred[i] for i in idx], "Wrong")
        typed[g] = 100 * f
    wrong_recall_by_type = {}
    for g, idx in groups.items():
        ws = [i for i in idx if true[i] == "Wrong"]
        if g and ws:
            wrong_recall_by_type[g] = 100 * sum(pred[i] == "Wrong" for i in ws) / len(ws)
    return {
        "n": len(true),
        "mean_em": 100 * sum(t == p for t, p in zip(true, pred, strict=True)) / len(true),
        "wrong_precision": 100 * wp,
        "wrong_recall": 100 * wr,
        "wrong_f1": 100 * wf,
        "correct_f1": 100 * cf,
        "macro_f1": 100 * (wf + cf) / 2,
        "false_alarm_rate": 100
        * sum(t == "Correct" and p == "Wrong" for t, p in zip(true, pred, strict=True))
        / max(1, sum(t == "Correct" for t in true)),
        "type_specific_f1": typed,
        "wrong_recall_by_type": wrong_recall_by_type,
    }


# ---- bojagi onboarding check ----------------------------------------------------------------------------------
def check_airt(tasks: list[dict], limit: int | None = None) -> dict:
    """Onboard each distinct CSV with the frozen Workspace.onboard (rule-only, no LLM) via adp_cache.ensure_adp."""
    from scripts.eval_v2.adp_cache import AdpBuildError, ensure_adp

    files = sorted({t["files"][0] for t in tasks})[:limit]
    ok, fail = [], []
    for f in files:
        try:
            info = ensure_adp([ROOT / f], Path(f).stem)
            ok.append((f, info.arl))
        except AdpBuildError as e:
            fail.append({"file": f, "error": str(e)[:200]})
        except Exception as e:
            fail.append({"file": f, "error": f"{type(e).__name__}: {str(e)[:200]}"})
    return {
        "files": len(files),
        "built": len(ok),
        "failed": len(fail),
        "arl": dict(Counter(a for _, a in ok)),
        "failures": fail,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "data/eval-v2/b3/tasks.jsonl")
    ap.add_argument("--check-airt", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    tasks = build_tasks()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks))
    print(f"{len(tasks)} tasks -> {a.out}")
    print(Counter((t["gold"], t["stratum"]) for t in tasks))
    missing = [t["files"][0] for t in tasks if not (ROOT / t["files"][0]).is_file()]
    print("missing csv:", len(missing))
    if a.check_airt:
        rep = check_airt(tasks, a.limit)
        (a.out.parent / "airt_check.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
        print({k: v for k, v in rep.items() if k != "failures"})
        for f in rep["failures"][:15]:
            print("FAIL", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
