"""Leak audit (design 25 2.5): does the gold value already stand in a condition's context?

    .venv/bin/python scripts/eval_v2/context_audit.py --tasks data/eval-v2/harness_fixture/tasks.jsonl [--task-id T]

For each task it renders, per condition, the text an agent can read without computing anything and reports whether
the gold appears:
  C2   the eager card (SKILL.md) and the full describe_dataset output (an agent may call it; the examples, top values,
       min/max and suspect_values are in it)
  C1   the profile block
  C1p  the unrelated card
Numbers match within 1% relative, on whole-number-token boundaries ("27.93" is not found inside "127.931"; a leading
minus sign belongs to the token). Strings are casefolded, punctuation and whitespace normalised, and matched on word
boundaries. A list gold reports per element plus any/all. boolean and label gold are not auditable by value.
"""

import argparse
import contextlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

NUM_TOKEN = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?(?![\w]|\.\d)")
REL = 0.01


MIN_SIG = 3


def _sig(raw: str) -> int:
    mant = re.split(r"[eE]", raw)[0]
    return len(re.sub(r"\D", "", mant).lstrip("0"))


def numbers_in(text: str) -> list[tuple[float, int]]:
    """(value, significant digits shown) for every number token."""
    out = []
    for m in NUM_TOKEN.finditer(text):
        raw = m.group(0)
        with contextlib.suppress(ValueError):
            out.append((float(raw.replace(",", "")), _sig(raw)))
        if "," in raw:  # "1,234" may be a list separator rather than a thousands mark: keep both readings
            for part in raw.split(","):
                with contextlib.suppress(ValueError):
                    out.append((float(part), _sig(part)))
    return out


def num_hits(text: str, gold: float) -> list[float]:
    """Within 1%, from a token showing at least MIN_SIG significant digits; an exact match always counts.

    A coarse token such as "28" or "0.3" lies within 1% of many golds by chance (v1.1 of design 25 2.5).
    """
    tol = REL * abs(gold) if gold else 0.0
    return sorted({n for n, sig in numbers_in(text) if n == gold or (sig >= MIN_SIG and abs(n - gold) <= tol)})


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(s).casefold())).strip()


def str_hit(text: str, gold: str) -> bool:
    g = _norm(gold)
    return bool(g) and re.search(rf"(?<!\w){re.escape(g)}(?!\w)", _norm(text)) is not None


def audit_text(text: str, gold, answer_type: str) -> dict:
    """{auditable, found, detail}. For lists, `found` means every element appears; `any` is also given."""
    if answer_type in ("boolean", "label"):
        return {"auditable": False, "found": False, "detail": "not checkable by value"}
    if answer_type == "number":
        h = num_hits(text, float(gold))
        return {"auditable": True, "found": bool(h), "detail": h[:5]}
    if answer_type == "category":
        return {"auditable": True, "found": str_hit(text, gold), "detail": []}
    if answer_type == "list[number]":
        per = [bool(num_hits(text, float(g))) for g in gold]
    else:
        per = [str_hit(text, g) for g in gold]
    return {"auditable": True, "found": bool(per) and all(per), "any": any(per), "detail": per}


def contexts(mat, dataset_donors) -> dict[str, dict[str, str]]:
    """condition -> {surface name: text}."""
    import conditions as C

    from bojagi.domains.bio import PACK
    from bojagi.workspace import Workspace

    out: dict[str, dict[str, str]] = {}
    mat.donors = dataset_donors
    out["C1"] = {"profile": C.render_system("C1", mat).context}
    if mat.adp:
        cat = Workspace(mat.adp.root, PACK).catalog()
        dd = cat.describe_dataset(mat.adp.dataset_id)
        out["C2"] = {
            "card": C.c2_card_block(mat),
            "describe_dataset": dd.model_dump_json(),
        }
        if dataset_donors:
            out["C1p"] = {"c1p_block": C.render_system("C1p", mat, cat).context}
    return out


def audit_task(mat, donors, gold=None) -> dict:
    t = mat.task
    gold = t["gold"] if gold is None else gold
    res = {}
    for cond, surfaces in contexts(mat, donors).items():
        res[cond] = {name: audit_text(text, gold, t["answer_type"]) for name, text in surfaces.items()}
        res[cond]["leak"] = any(v["found"] for v in res[cond].values() if isinstance(v, dict))
    return {"task_id": t["task_id"], "answer_type": t["answer_type"], "audit": res}


def main() -> None:
    import run as R
    from adp_cache import DEFAULT_CACHE
    from conditions import TaskMaterial

    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=Path, required=True)
    ap.add_argument("--task-id")
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = ap.parse_args()
    pool = R.load_tasks(args.tasks)
    mats = R.prepare(pool, True, args.cache)
    cards = {k: v.adp.card for k, v in mats.items() if v.adp}
    n = leaks = 0
    for t in pool:
        if args.task_id and t["task_id"] != args.task_id:
            continue
        m: TaskMaterial = mats[t["task_id"]]
        r = audit_task(m, R.donors_for(t, pool, cards))
        n += 1
        leaks += any(v.get("leak") for v in r["audit"].values())
        print(json.dumps(r, ensure_ascii=False))
    print(f"# {n} tasks audited, {leaks} with gold visible in some context", file=sys.stderr)


if __name__ == "__main__":
    main()
