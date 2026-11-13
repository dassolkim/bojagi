"""Raw CSV sanity (no LLM): columns that hold serialized collections, or that the C0 reader (DuckDB read_csv) or pandas
reads differently from the original DataBench parquet, beyond the injected target column.

    .venv/bin/python scripts/eval_v2/csv_sanity.py --tasks data/eval-v2/b1/tasks.jsonl [--out FILE]

Per (task, column): `collection` (parquet cell is list/dict/ndarray, or a string that looks like a serialized one),
`dtype` (parquet family -> DuckDB family, families num/bool/time/str), `values` (n cells that differ by value in
the common family), `leading_zero_cells_lost`, `pandas_family` (pandas default read differs in family from parquet). K7 (row duplication) is compared by dtype only.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1])]
from scripts.eval_v2.common import DB_DIR, ROOT  # noqa: E402

COLL = re.compile(r"^\s*[\[{(]|^<")


def csv_family(typ: str) -> str:
    t = typ.upper()
    if t == "BOOLEAN":
        return "bool"
    if t.startswith(("TIMESTAMP", "DATE", "TIME")):
        return "time"
    if t == "VARCHAR":
        return "str"
    return "num"


def pq_family(s: pd.Series) -> str:
    """Family of the parquet column; object columns are classified by their values."""
    d = str(s.dtype).lower()
    if "bool" in d:
        return "bool"
    if "datetime" in d:
        return "time"
    if any(k in d for k in ("int", "float", "decimal")):
        return "num"
    v = s.dropna()
    if v.empty:
        return "str"
    h = v.iloc[:200]
    if all(isinstance(x, bool) for x in h):
        return "bool"
    if any(isinstance(x, (list, dict, tuple, np.ndarray)) for x in h):
        return "coll"
    if all(isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, bool) for x in h):
        return "num"
    return "str"


def is_collection(s: pd.Series) -> str | None:
    if pq_family(s) == "coll":
        return "native"
    v = s.dropna()
    if not v.empty and v.iloc[:200].map(lambda x: isinstance(x, str) and bool(COLL.match(x))).mean() > 0.5:
        return "string"
    return None


def diff_cells(a: pd.Series, b: pd.Series, fa: str, fb: str) -> int:
    """a: parquet, b: DuckDB-read CSV; compared by value in the common family, 0 when not comparable."""
    n = min(len(a), len(b))
    a, b = a.iloc[:n].reset_index(drop=True), b.iloc[:n].reset_index(drop=True)
    na = a.isna() | b.isna()
    if "time" in (fa, fb):
        x, y = pd.to_datetime(a, utc=True, errors="coerce"), pd.to_datetime(b, utc=True, errors="coerce")
        return int((~na & (x != y)).sum())
    if "num" in (fa, fb):
        x, y = pd.to_numeric(a, errors="coerce").to_numpy(float), pd.to_numeric(b, errors="coerce").to_numpy(float)
        return int((~na.to_numpy() & ~np.isclose(x, y, rtol=1e-9, equal_nan=False)).sum())
    if "bool" in (fa, fb):
        return int((~na & (a.astype(str).str.lower() != b.astype(str).str.lower())).sum())
    return int((~na & (a.astype(str) != b.astype(str))).sum())


def leading_zero_cells(s: pd.Series) -> int:
    v = s.dropna()
    return int(v.map(lambda x: isinstance(x, str) and bool(re.match(r"^[+-]?0\d", x))).sum()) if pq_family(s) == "str" else 0


def check_task(t: dict, parquets: dict) -> list[dict]:
    ds = t["dataset"]
    if ds not in parquets:
        df = pd.read_parquet(DB_DIR / ds / "all.parquet").iloc[:50_000].reset_index(drop=True)
        for c in df.columns[df.dtypes.astype(str) == "category"]:
            df[c] = df[c].astype(object)
        parquets[ds] = df
    pq = parquets[ds]
    inj = t.get("injection") or {}
    skip = {inj.get("target"), inj.get("dropped_column")}
    files = [ROOT / f for f in t["files"]]
    con = duckdb.connect(":memory:")
    parts, pparts, dtypes = [], [], {}
    for f in files:
        p = str(f).replace("'", "''")
        try:
            parts.append(con.execute(f"SELECT * FROM read_csv('{p}')").df())
            rows = con.execute(f"DESCRIBE SELECT * FROM read_csv('{p}')").fetchall()
        except duckdb.Error:
            parts.append(con.execute(f"SELECT * FROM read_csv('{p}', all_varchar=true)").df())
            rows = con.execute(f"DESCRIBE SELECT * FROM read_csv('{p}', all_varchar=true)").fetchall()
        dtypes |= {name: typ for name, typ, *_ in rows}
        pparts.append(pd.read_csv(f, low_memory=False))
    d = pd.concat(parts, ignore_index=True) if len(parts) > 1 else parts[0]
    pd_ = pd.concat(pparts, ignore_index=True) if len(pparts) > 1 else pparts[0]
    dup = t["kind"] == "K7"
    out = []
    for c in pq.columns:
        if c in skip or c not in d.columns:
            continue
        issues = {}
        coll = is_collection(pq[c])
        if coll:
            issues["collection"] = coll
        fp, fd = pq_family(pq[c]), csv_family(dtypes.get(c, "VARCHAR"))
        if fp != fd and fp != "coll":
            issues["dtype"] = f"{fp}->{fd}"  # parquet family -> DuckDB CSV family
            if fp == "str" and fd == "num":
                lz = leading_zero_cells(pq[c])
                if lz:
                    issues["leading_zero_cells_lost"] = lz
        if c in pd_.columns and fp not in ("coll",) and pq_family(pd_[c]) != fp and not (fp == "bool" and pq_family(pd_[c]) == "bool"):
            issues["pandas_family"] = f"{fp}->{pq_family(pd_[c])}"
        if not dup and len(d) == len(pq) and fp != "coll":
            n = diff_cells(pq[c], d[c], fp, fd)
            if n:
                issues["values"] = n
        if issues:
            out.append({"task_id": t["task_id"], "kind": t["kind"], "dataset": ds, "column": c,
                        "used": c in (t.get("columns_used") or []), **issues})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    tasks = [json.loads(x) for x in args.tasks.read_text().splitlines() if x.strip()]
    from scripts.eval_v2.common import load_questions

    q = load_questions().set_index("qid")
    parquets: dict = {}
    rows = []
    for t in tasks:
        t["columns_used"] = q.loc[t["qid"], "columns_used_l"]
        rows += check_task(t, parquets)
    out = args.out or args.tasks.with_suffix(".csv_sanity.jsonl")
    out.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows))
    print(f"{len(rows)} (task, column) issues -> {out}")


if __name__ == "__main__":
    main()
