"""Build the bojagi ADP of every task's raw files (frozen bojagi, rule-only onboarding, no LLM, no network).

    .venv/bin/python scripts/eval_v2/build_adps.py --tasks data/eval-v2/b1/tasks.jsonl [--workers 8]

Network is disabled in each worker (socket.connect raises), so any hidden network call would show up as a failure.
One result row per task -> <tasks stem>.adp_build.jsonl next to the task file. Identical file contents share a build.
"""

import argparse
import json
import socket
import sys
import time
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]


def _no_net() -> None:
    def deny(*a, **k):
        raise OSError("network disabled for the ADP build audit")

    socket.socket.connect = deny  # type: ignore[method-assign]
    socket.socket.connect_ex = deny  # type: ignore[method-assign]


def _one(t: dict) -> dict:
    from adp_cache import AdpBuildError, ensure_adp
    from run import task_files

    t0 = time.monotonic()
    row = {"task_id": t["task_id"], "kind": t["kind"], "stratum": t["stratum"], "dataset": t["dataset"]}
    try:
        info = ensure_adp(task_files(t), t["dataset"], selector=t.get("selector"))
        return row | {"ok": True, "arl": info.arl, "build_id": info.build_id, "error": None, "s": round(time.monotonic() - t0, 2)}
    except AdpBuildError as e:
        return row | {"ok": False, "error": str(e), "s": round(time.monotonic() - t0, 2)}
    except Exception as e:
        return row | {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}", "s": round(time.monotonic() - t0, 2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    tasks = [json.loads(x) for x in args.tasks.read_text().splitlines() if x.strip()]
    out = args.tasks.with_suffix(".adp_build.jsonl")
    with Pool(args.workers, initializer=_no_net) as pool, out.open("w") as f:
        for i, r in enumerate(pool.imap_unordered(_one, tasks, chunksize=2), 1):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            if i % 50 == 0:
                print(i, "/", len(tasks), flush=True)
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    # tasks with identical file contents share one workspace; builds racing on it can fail spuriously: retry serially
    retry = {r["task_id"] for r in rows if not r["ok"]}
    if retry:
        _no_net()
        again = {r["task_id"]: r for r in map(_one, [t for t in tasks if t["task_id"] in retry])}
        rows = [again.get(r["task_id"], r) for r in rows]
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{sum(r['ok'] for r in rows)}/{len(rows)} built -> {out}")


if __name__ == "__main__":
    main()
