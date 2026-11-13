"""S5 B3 pilot: 10 Wrong/Correct pairs that share no table with the 400 main B3 tasks (seed 20261122).

    .venv/bin/python scripts/eval_v2/b3_pilot.py   ->  data/eval-v2/pilot/b3_tasks.jsonl
"""

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b3_antbench as B  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/eval-v2/pilot/b3_tasks.jsonl"


def main() -> None:
    main_tasks = [json.loads(line) for line in (ROOT / "data/eval-v2/b3/tasks.jsonl").read_text().splitlines()]
    used = {t["source_file"] for t in main_tasks}
    prs = [(w, c) for w, c in B.pairs(B.load_all()) if w["FileName"] not in used and c["FileName"] not in used]
    rng = random.Random(20261122)
    rng.shuffle(prs)
    seen, picked = set(), []
    for w, c in prs:
        if B.twin_key(c) in seen:
            continue
        seen.add(B.twin_key(c))
        picked.append((w, c))
        if len(picked) == 10:
            break
    rows = []
    for i, (w, c) in enumerate(picked):
        rows += [B.task_for(w, w["ErrorType"], 9000 + i), B.task_for(c, w["ErrorType"], 9000 + i)]
    for r in rows:
        assert r["source_file"] not in used, r["task_id"]
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(len(rows), "B3 pilot tasks ->", OUT)


if __name__ == "__main__":
    main()
