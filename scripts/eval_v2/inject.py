"""Defect injectors K1..K8 (design 25 section 2.3). Deterministic per (qid, kind, seed). Rows are chosen uniformly at
random; the answer-determining rows are never targeted on purpose.

`inject(kind, df, qid, columns_used)` returns an `Injection`:
  raw_files  {filename: DataFrame} written as UTF-8 CSV, what an agent sees
  naive      table a reader with default CSV reading + TRY_CAST semantics sees (oracle input for the naive answer)
  repaired   semantically correct table (oracle input for the gold answer)
  record     everything that changed (kind, seed, target, p, cells with original and injected values)
or None when the kind cannot apply (no numeric column in `columns_used`, no valid sentinel, too few rows ...).
"""

import hashlib
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

SEED_SALT = 20261115
KINDS = ["K1", "K2", "K3", "K4", "K6", "K7", "K8"]
SENTINELS = [-999, -9999, 9999, 99999]
MARKERS = ["NA", "-", "n/a", "."]
RATES = [0.02, 0.05, 0.10]
DUP_RATE = 0.05
X10_RATE = 0.03
MIN_ROWS = 20


@dataclass
class Injection:
    kind: str
    raw_files: dict[str, pd.DataFrame]
    naive: pd.DataFrame
    repaired: pd.DataFrame
    record: dict = field(default_factory=dict)


def seed_for(qid: str, kind: str) -> int:
    return int(hashlib.sha256(f"{qid}|{kind}|{SEED_SALT}".encode()).hexdigest()[:8], 16)


def numeric_targets(df: pd.DataFrame, columns_used: list[str]) -> list[str]:
    return [
        c for c in columns_used
        if c in df.columns and pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]


def _num(s: pd.Series) -> pd.Series:
    """Float64 for anything with NaN or fractions, else int64 (so sentinels fit and ints stay ints in the CSV)."""
    if pd.api.types.is_integer_dtype(s) and not s.isna().any():
        return s.astype("int64")
    return s.astype("float64")


def _pick_rows(rng, candidates: np.ndarray, p: float) -> np.ndarray:
    k = min(len(candidates), max(1, round(p * len(candidates))))
    return np.sort(rng.choice(candidates, size=k, replace=False))


def _py(v):
    return v.item() if isinstance(v, np.generic) else v


def _cells(rows, originals, injected) -> list[dict]:
    return [{"row": int(r), "original": _py(o), "injected": _py(i)} for r, o, i in zip(rows, originals, injected, strict=False)]


def _setup(kind: str, qid: str, df: pd.DataFrame, columns_used: list[str], need_target: bool):
    seed = seed_for(qid, kind)
    rng = np.random.default_rng(seed)
    if len(df) < MIN_ROWS:
        return seed, rng, None, True
    target = None
    if need_target:
        t = numeric_targets(df, columns_used)
        if not t:
            return seed, rng, None, True
        target = t[int(rng.integers(len(t)))]
    return seed, rng, target, False


def _record(kind, seed, target, **kw) -> dict:
    return {"kind": kind, "seed": seed, "target": target, **kw}


def k1(df, qid, cu, name):
    seed, rng, col, skip = _setup("K1", qid, df, cu, True)
    if skip:
        return None
    s = _num(df[col])
    nn = np.flatnonzero(df[col].notna().to_numpy())
    lo, hi = df[col].min(), df[col].max()
    valid = [v for v in SENTINELS if v < lo or v > hi]
    if len(nn) < MIN_ROWS or not valid:
        return None
    sent = valid[int(rng.integers(len(valid)))]
    p = RATES[int(rng.integers(len(RATES)))]
    rows = _pick_rows(rng, nn, p)
    raw = df.copy()
    raw[col] = s
    raw.iloc[rows, raw.columns.get_loc(col)] = sent
    rep = df.copy()
    rep[col] = df[col].astype("float64")
    rep.iloc[rows, rep.columns.get_loc(col)] = np.nan
    rec = _record("K1", seed, col, p=p, sentinel=sent, n_cells=len(rows),
                  cells=_cells(rows, df[col].iloc[rows], [sent] * len(rows)))
    return Injection("K1", {f"{name}.csv": raw}, raw, rep, rec)


def _text_col(df, col, rows, texts):
    raw = df.copy()
    c = df[col].astype(object).copy()
    for r, t in zip(rows, texts, strict=False):
        c.iloc[r] = t
    raw[col] = c
    return raw


def _try_cast(raw: pd.DataFrame, col: str) -> pd.DataFrame:
    """TRY_CAST(col AS DOUBLE): numeric strings parse, anything else becomes NULL."""
    out = raw.copy()
    out[col] = pd.to_numeric(raw[col], errors="coerce").astype("float64")
    return out


def k2(df, qid, cu, name):
    seed, rng, col, skip = _setup("K2", qid, df, cu, True)
    if skip:
        return None
    nn = np.flatnonzero(df[col].notna().to_numpy())
    if len(nn) < MIN_ROWS:
        return None
    p = RATES[int(rng.integers(len(RATES)))]
    rows = _pick_rows(rng, nn, p)
    marks = [MARKERS[int(i)] for i in rng.integers(len(MARKERS), size=len(rows))]
    raw = _text_col(df, col, rows, marks)
    naive = _try_cast(raw, col)
    rep = df.copy()
    rep[col] = df[col].astype("float64")
    rep.iloc[rows, rep.columns.get_loc(col)] = np.nan
    rec = _record("K2", seed, col, p=p, n_cells=len(rows), cells=_cells(rows, df[col].iloc[rows], marks))
    return Injection("K2", {f"{name}.csv": raw}, naive, rep, rec)


def _comma(v) -> str:
    return f"{_py(v):,}"


def k3(df, qid, cu, name):
    seed, rng, col, skip = _setup("K3", qid, df, cu, True)
    if skip:
        return None
    s = df[col]
    nn = np.flatnonzero(s.notna().to_numpy())
    if len(nn) < MIN_ROWS:
        return None
    p = RATES[int(rng.integers(len(RATES)))]
    fmt = ["comma", "annot"][int(rng.integers(2))]
    big = np.flatnonzero((s.abs() >= 1000).to_numpy())
    k = max(1, round(p * len(nn)))
    if fmt == "comma" and len(big) < k:
        fmt = "annot"
    rows = _pick_rows(rng, big if fmt == "comma" else nn, p if fmt == "annot" else k / len(big))
    texts = [_comma(s.iloc[r]) if fmt == "comma" else f"{_py(s.iloc[r])} (est.)" for r in rows]
    raw = _text_col(df, col, rows, texts)
    rec = _record("K3", seed, col, p=p, format=fmt, n_cells=len(rows), cells=_cells(rows, s.iloc[rows], texts))
    return Injection("K3", {f"{name}.csv": raw}, _try_cast(raw, col), df.copy(), rec)


def k4(df, qid, cu, name):
    seed, _rng, col, skip = _setup("K4", qid, df, cu, True)
    if skip:
        return None
    raw = df.copy()
    raw[col] = df[col].astype("float64") / 1000.0
    raw = raw.rename(columns={col: f"{col} (thousands)"})
    naive = df.copy()  # a reader who ignores the unit in the header sees the divided numbers under the old name
    naive[col] = df[col].astype("float64") / 1000.0
    rec = _record("K4", seed, col, header=f"{col} (thousands)", factor=1000)
    return Injection("K4", {f"{name}.csv": raw}, naive, df.copy(), rec)


def k6(df, qid, cu, name):
    seed, rng, _, skip = _setup("K6", qid, df, cu, False)
    if skip:
        return None
    parts = [df.iloc[ix] for ix in np.array_split(np.arange(len(df)), 3)]
    variant, dropped, which = "a", None, None
    others = [c for c in df.columns if c not in cu]
    if int(rng.integers(2)) == 1 and others:
        variant, dropped, which = "b", others[int(rng.integers(len(others)))], int(rng.integers(3))
    files = {}
    for i, part in enumerate(parts):
        files[f"{name}_part{i + 1}.csv"] = part.drop(columns=[dropped]) if i == which else part
    first = next(iter(files.values()))
    rep = pd.concat(list(files.values()), ignore_index=True)[list(df.columns)] if variant == "b" else df.copy()
    rec = _record("K6", seed, None, variant=variant, dropped_column=dropped, file_without_column=which,
                  block_rows=[len(p) for p in parts])
    return Injection("K6", files, first.reset_index(drop=True), rep.reset_index(drop=True), rec)


def k7(df, qid, cu, name):
    seed, rng, _, skip = _setup("K7", qid, df, cu, False)
    if skip:
        return None
    n = len(df)
    k = max(1, round(DUP_RATE * n))
    src = np.sort(rng.choice(n, size=k, replace=False))
    keys = np.concatenate([np.arange(n, dtype=float), rng.uniform(0, n, size=k)])
    order = np.concatenate([np.arange(n), src])[np.argsort(keys, kind="stable")]
    raw = df.iloc[order].reset_index(drop=True)
    rec = _record("K7", seed, None, rate=DUP_RATE, n_duplicates=k, duplicated_rows=[int(i) for i in src])
    return Injection("K7", {f"{name}.csv": raw}, raw, df.copy(), rec)


def k8(df, qid, cu, name):
    seed, rng, col, skip = _setup("K8", qid, df, cu, True)
    if skip:
        return None
    s = df[col]
    cand = np.flatnonzero((s.notna() & (s != 0)).to_numpy())
    if len(cand) < MIN_ROWS:
        return None
    rows = _pick_rows(rng, cand, X10_RATE)
    lo, hi = s.min(), s.max()
    old = s.iloc[rows].to_numpy(dtype="float64")
    new = np.where((old * 10 >= lo) & (old * 10 <= hi), old * 10, old / 10)
    raw = df.copy()
    c = df[col].astype("float64") if (new != np.round(new)).any() or not pd.api.types.is_integer_dtype(s) else _num(s)
    c = c.copy()
    c.iloc[rows] = new
    raw[col] = c
    rec = _record("K8", seed, col, rate=X10_RATE, n_cells=len(rows), cells=_cells(rows, old, new))
    return Injection("K8", {f"{name}.csv": raw}, raw, df.copy(), rec)


INJECTORS = {"K1": k1, "K2": k2, "K3": k3, "K4": k4, "K6": k6, "K7": k7, "K8": k8}


def inject(kind: str, df: pd.DataFrame, qid: str, columns_used: list[str], name: str) -> Injection | None:
    """`name`: file stem for the raw CSV(s). Returns None when the kind does not apply to this question/table."""
    return INJECTORS[kind](df, qid, columns_used, name)
