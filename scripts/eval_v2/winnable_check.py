"""Tasks no answer can win (design 25 v1.2): run the oracle on the gold table, keep its raw output, and grade that
output against the stored gold. A stored gold is a flattened string, so a list item that holds a comma ("UK, USA")
splits into two and no list can match it. Writes data/eval-v2/b1/unwinnable.json; apply_leak_audit.py excludes those
tasks from every condition.

    PYTHONPATH=. .venv/bin/python scripts/eval_v2/winnable_check.py
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import compare as C  # noqa: E402

from scripts.eval_v2.spotcheck import rebuild  # noqa: E402

B1 = HERE.parents[1] / "data/eval-v2/b1"


def raw_output(code: str, df: pd.DataFrame):
    ns = {"pd": pd, "np": np}
    exec(code, ns)
    out = ns["answer"](df.copy())
    if isinstance(out, pd.Series | np.ndarray):
        out = list(out)
    if isinstance(out, list):
        out = [None if isinstance(v, float) and v != v else v if isinstance(v, int | float | str) else str(v) for v in out]
    return out


def main() -> None:
    oracle = {r["qid"]: r for r in map(json.loads, (B1 / "oracle.jsonl").read_text().splitlines())}
    bad, skipped = {}, 0
    for path in ("tasks.jsonl", "tasks_pilot.jsonl"):
        for t in map(json.loads, (B1 / path).read_text().splitlines()):
            if t["answer_type"] not in ("category", "list[category]"):
                continue  # numeric outputs on the CSV round trip differ for serialized-list columns (checked by hand)
            try:
                _, gold_t = rebuild(t)
                out = raw_output(oracle[t["qid"]]["code"], gold_t)
            except Exception:  # the CSV round trip loses dtypes some oracle code needs (e.g. .dt); not checkable here
                skipped += 1
                continue
            if not C.match(out, t["gold"], t["answer_type"]):
                bad[t["task_id"]] = {"oracle_output": str(out)[:300], "gold": str(t["gold"])[:300]}
    (B1 / "unwinnable.json").write_text(json.dumps(bad, indent=1, ensure_ascii=False))
    print(len(bad), "unwinnable tasks ->", B1 / "unwinnable.json", f"({skipped} not checkable)")
    for k, v in bad.items():
        print(" ", k, v["gold"][:80])


if __name__ == "__main__":
    main()
