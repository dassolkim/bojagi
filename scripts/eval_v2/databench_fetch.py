"""Download DataBench `all.parquet` for datasets with number-column questions and pick the pilot datasets.

    .venv/bin/python scripts/eval_v2/databench_fetch.py

Stores data/ext/databench/data/<ds>/all.parquet (first 50,000 rows if larger; recorded in fetch_log.json),
writes data/eval-v2/b1/pilot_datasets.json (5 datasets, seed 20261113; excluded from the main pool).
"""

import json
import random
import urllib.request

import pandas as pd
from scripts.eval_v2.common import B1, DB_DIR, MAX_ROWS, PILOT_SEED, candidates, load_questions

URL = "https://huggingface.co/datasets/cardiffnlp/databench/resolve/main/data/{ds}/all.parquet"


def fetch(ds: str) -> dict:
    dest = DB_DIR / ds / "all.parquet"
    if not dest.exists():
        req = urllib.request.Request(URL.format(ds=ds), headers={"User-Agent": "airt-research/0.1"})
        with urllib.request.urlopen(req, timeout=300) as r:
            dest.write_bytes(r.read())
    full = dest.with_name("all_full.parquet")  # untouched copy: oracle code is validated against DataBench answers on it
    if full.exists():
        df = pd.read_parquet(full)
    else:
        df = pd.read_parquet(dest)
        if len(df) > MAX_ROWS:
            dest.replace(full)
    n = len(df)
    truncated = n > MAX_ROWS
    if truncated:
        df.iloc[:MAX_ROWS].to_parquet(dest, index=False)
    return {"dataset": ds, "rows_original": n, "rows_kept": min(n, MAX_ROWS), "truncated": truncated, "cols": df.shape[1]}


def main() -> None:
    B1.mkdir(parents=True, exist_ok=True)
    cand = candidates(load_questions())
    dss = sorted(cand.dataset.unique())
    log_path = B1 / "fetch_log.json"
    log = {r["dataset"]: r for r in json.loads(log_path.read_text())} if log_path.exists() else {}
    for ds in dss:
        if ds not in log:
            log[ds] = fetch(ds)
            print(log[ds], flush=True)
            log_path.write_text(json.dumps(list(log.values()), indent=1))
    pilot = sorted(random.Random(PILOT_SEED).sample(dss, 5))
    (B1 / "pilot_datasets.json").write_text(
        json.dumps({"seed": PILOT_SEED, "datasets": pilot, "pool": len(dss)}, indent=1)
    )
    print("pilot", pilot, "truncated", [d for d, r in log.items() if r["truncated"]])


if __name__ == "__main__":
    main()
