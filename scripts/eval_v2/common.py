"""Shared paths and helpers for the eval v2 B1 pipeline."""

import ast
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DB_DIR = ROOT / "data/ext/databench/data"
B1 = ROOT / "data/eval-v2/b1"
MAX_ROWS = 50_000
PILOT_SEED = 20261113
SAMPLE_SEED = 20261115


def load_questions() -> pd.DataFrame:
    """All DataBench QA rows with parsed lists and a stable `qid` (dataset#index in the dataset's qa file)."""
    frames = []
    for d in sorted(DB_DIR.glob("*/qa.parquet")):
        q = pd.read_parquet(d).reset_index(drop=True)
        q["qid"] = [f"{d.parent.name}#{i:03d}" for i in range(len(q))]
        frames.append(q)
    q = pd.concat(frames, ignore_index=True)
    q["columns_used_l"] = q.columns_used.map(_parse_list)
    q["column_types_l"] = q.column_types.map(_parse_list)
    return q


def _parse_list(s) -> list[str]:
    """DataBench list fields are sometimes unquoted or malformed; fall back to a bracket split."""
    if not isinstance(s, str):
        return []
    try:
        return [str(x) for x in ast.literal_eval(s)]
    except (ValueError, SyntaxError):
        return [x.strip().strip("'\"") for x in s.strip().strip("[]").split(", ") if x.strip()]


def candidates(q: pd.DataFrame) -> pd.DataFrame:
    return q[q.column_types.fillna("").str.contains("number")].reset_index(drop=True)


def load_table(ds: str) -> pd.DataFrame:
    """The (possibly truncated) clean table for a dataset."""
    df = pd.read_parquet(DB_DIR / ds / "all.parquet")
    return df.iloc[:MAX_ROWS].reset_index(drop=True)


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
