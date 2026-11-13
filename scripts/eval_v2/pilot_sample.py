"""S5 pilot task sample (design 25 section 8): the held-out pilot datasets only, leak-excluded tasks dropped.

    .venv/bin/python scripts/eval_v2/pilot_sample.py [--seed 20261121]

Per stratum quota, round-robin over (kind, answer type) cells in seeded order, so a small quota still spans kinds; writes data/eval-v2/pilot/tasks.jsonl.
"""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data/eval-v2/b1/tasks_pilot.audited.jsonl"
OUT = ROOT / "data/eval-v2/pilot/tasks.jsonl"
QUOTA = {"A": 30, "S": 15, "O": 7, "U": 8}


def sample(tasks: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed)
    keep = [t for t in tasks if not t["leak"]["excluded"]]
    out = []
    for stratum, n in QUOTA.items():
        cells = defaultdict(list)
        for t in keep:
            if t["stratum"] == stratum:
                cells[(t["kind"], t["answer_type"])].append(t)
        for c in cells.values():
            rng.shuffle(c)
        order = sorted(cells)
        rng.shuffle(order)
        picked = []
        while len(picked) < n and any(cells.values()):
            for k in order:
                if cells[k] and len(picked) < n:
                    picked.append(cells[k].pop())
        out += picked
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261121)
    args = ap.parse_args()
    tasks = [json.loads(line) for line in SRC.read_text().splitlines()]
    picked = sample(tasks, args.seed)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in picked))
    by = defaultdict(int)
    for t in picked:
        by[t["stratum"], t["kind"]] += 1
    print(f"{len(picked)} pilot tasks -> {OUT}")
    for k in sorted(by):
        print(*k, by[k])


if __name__ == "__main__":
    main()
