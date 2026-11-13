"""B2 task templates and gold/naive computation (design 25 section 3.1 step 4). Pure functions, no network.

A task asks for one statistic of one numeric column. `gold` treats the documented missing-value `code` as missing;
`naive` keeps it as a number. Only tasks with |naive - gold| > 1% relative are kept (`answer_changing`).
Templates (design 23 T01-T03): mean, median, extreme (min for a code <= 0, max for a positive one),
count beyond a threshold (below for a code <= 0, above for a positive one), and a grouped mean.
"""

import io
import itertools
import math
import re
from collections import Counter
from pathlib import Path

import pandas as pd

REL_TOL = 0.01
MIN_CLEAN = 10
TEMPLATES = ("mean", "median", "extreme", "count", "grouped_mean")


def _cells(ln: str, sep: str) -> list[str]:
    return re.split(r"\s+", ln.strip()) if sep == " " else ln.split(sep)


def _num_frac(cells: list[str]) -> float:
    ok = sum(
        bool(re.fullmatch(r"[-+\u2212]?\d+([.,]\d+)?([eE][-+]?\d+)?", c.strip())) for c in cells
    )
    return ok / max(1, len(cells))


def sniff(lines: list[str]) -> tuple[str | None, int]:
    """(separator, header line index): the separator whose column count is most common over the first lines (needs >= 2
    columns). The header is the last line before the first data-like line (one with numeric cells) among the lines of
    that column count, so metadata preambles (`nodata=-9999;;`) are skipped."""
    best = (None, 0, 0)
    for sep in (",", ";", "\t", "|", " "):
        counts = [len(_cells(ln, sep)) for ln in lines if ln.strip()]
        if not counts:
            continue
        mode, k = Counter(counts).most_common(1)[0]
        if mode < 2 or k * (mode - 1) <= best[2]:
            continue
        idx = [i for i, ln in enumerate(lines) if ln.strip() and len(_cells(ln, sep)) == mode]
        hdr = idx[0]
        for a, b in itertools.pairwise(idx):
            if _num_frac(_cells(lines[b], sep)) >= 0.3 and _num_frac(_cells(lines[a], sep)) < 0.3:
                hdr = a
                break
        best = (sep, hdr, k * (mode - 1))
    return best[0], best[1]


def read_table(path: Path) -> pd.DataFrame:
    """Everything as text (no NA parsing) so that the code and its spelling survive; numbers via `numeric`."""
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    lines = text.splitlines()[:40]
    sep, hdr = sniff(lines)
    if sep is None:
        sep = ","
    kw = {
        "sep": r"\s+" if sep == " " else sep,
        "dtype": str,
        "keep_default_na": False,
        "na_values": [],
        "on_bad_lines": "skip",
        "skiprows": hdr,
        "engine": "python" if sep == " " else "c",
    }
    if sep == ";" and any(
        re.search(r"^-?\d+,\d+$", c.strip())
        for ln in lines[hdr + 1 : hdr + 20]
        for c in ln.split(";")
    ):
        kw["decimal"] = ","
    df = pd.read_csv(io.StringIO(text), **kw)
    df.columns = [str(c).strip() for c in df.columns]
    if kw.get("decimal") == ",":  # normalise so that numeric() sees a point
        df = df.apply(lambda s: s.str.replace(r"^(-?\d+),(\d+)$", r"\1.\2", regex=True))
    return df


def numeric(s: pd.Series) -> pd.Series:
    """Text to float; empty or non-numeric text becomes NaN (it is missing for both gold and naive)."""
    return pd.to_numeric(
        s.astype(str).str.strip().str.replace("\u2212", "-", regex=False), errors="coerce"
    )


def is_numeric_column(s: pd.Series, min_frac: float = 0.9) -> bool:
    nonempty = s.astype(str).str.strip().ne("")
    if nonempty.sum() < MIN_CLEAN:
        return False
    return bool(numeric(s)[nonempty].notna().mean() >= min_frac)


def code_rows(s: pd.Series, code: float) -> pd.Series:
    return numeric(s) == code


def clean(x: pd.Series, code: float) -> pd.Series:
    return x[x.notna() & (x != code)]


def rel_diff(naive: float, gold: float) -> float:
    if gold == naive:
        return 0.0
    return abs(naive - gold) / abs(gold) if gold != 0 else math.inf


def answer_changing(naive: float, gold: float) -> bool:
    return rel_diff(naive, gold) > REL_TOL


def fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(float(f"{v:.10g}"))


def threshold(x_clean: pd.Series) -> float:
    """Median of the clean values, rounded to 3 significant digits (a threshold a person might write)."""
    m = float(x_clean.median())
    return float(f"{m:.3g}") if m != 0 else 0.0


def stat(template: str, x: pd.Series, code: float, thr: float | None = None) -> tuple[float, float]:
    """(gold, naive) of a template on the numeric series x. gold drops the code, naive keeps it."""
    g, n = clean(x, code), x[x.notna()]
    if template == "mean" or template == "grouped_mean":
        return float(g.mean()), float(n.mean())
    if template == "median":
        return float(g.median()), float(n.median())
    if template == "extreme":
        return (float(g.min()), float(n.min())) if code <= 0 else (float(g.max()), float(n.max()))
    if template == "count":
        assert thr is not None
        return (
            (float((g < thr).sum()), float((n < thr).sum()))
            if code <= 0
            else (float((g > thr).sum()), float((n > thr).sum()))
        )
    raise ValueError(template)


def question(
    template: str,
    fname: str,
    col: str,
    code: float,
    thr: float | None = None,
    group: tuple[str, str] | None = None,
) -> str:
    base = f"In the file `{fname}`, column `{col}`"
    if template == "mean":
        return f"{base}: what is the mean value? Give a single number."
    if template == "median":
        return f"{base}: what is the median value? Give a single number."
    if template == "extreme":
        word = "smallest" if code <= 0 else "largest"
        return f"{base}: what is the {word} value? Give a single number."
    if template == "count":
        rel = "below" if code <= 0 else "above"
        return f"{base}: how many rows have a value {rel} {fmt(thr)}? Give a single number."
    if template == "grouped_mean":
        assert group
        return f'{base}: what is the mean value among the rows where `{group[0]}` is "{group[1]}"? Give a single number.'
    raise ValueError(template)


MISSING_TEXT = {"", "-", ".", "na", "n/a", "nan", "null", "none", "missing", "unknown"}
SENTINELS = {-99999, -9999, -999, -99, -9, 9, 99, 999, 9999, 99999}


def pick_group(
    df: pd.DataFrame, col: str, code: float, min_rows: int = 5
) -> tuple[str, str] | None:
    """A grouping column (2..12 distinct non-empty levels, not `col`, mostly non-numeric) and the level with the most
    code rows. A level that is itself a number from a common missing-code set is never used (it would be a question about
    the missing group)."""
    is_code = code_rows(df[col], code)
    best = None
    for gc in df.columns:
        if gc == col:
            continue
        v = df[gc].astype(str).str.strip()
        lv = v[v.ne("")].unique()
        if not 2 <= len(lv) <= 12 or numeric(pd.Series(lv)).notna().mean() > 0.5:
            continue
        cnt = v[is_code].value_counts()
        for level, k in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])):
            if level.lower() in MISSING_TEXT or (v == level).sum() < min_rows:
                continue
            if numeric(pd.Series([level])).iloc[0] in SENTINELS:
                continue
            cand = (k, gc, level)
            if (
                best is None
                or cand[0] > best[0]
                or (cand[0] == best[0] and (cand[1], cand[2]) < (best[1], best[2]))
            ):
                best = cand
            break
    return None if best is None else (best[1], best[2])


def make_tasks(df: pd.DataFrame, fname: str, col: str, code: float) -> list[dict]:
    """All answer-changing tasks (one per template) for one (file, column, code). Each dict: template, question,
    gold, naive, rel_diff (+ group, threshold)."""
    x = numeric(df[col])
    if clean(x, code).size < MIN_CLEAN or not (x == code).any():
        return []
    out = []
    for t in TEMPLATES:
        thr = threshold(clean(x, code)) if t == "count" else None
        group = None
        xs = x
        if t == "grouped_mean":
            group = pick_group(df, col, code)
            if group is None:
                continue
            xs = x[df[group[0]].astype(str).str.strip() == group[1]]
            if clean(xs, code).size < 3:
                continue
        gold, naive = stat(t, xs, code, thr)
        if any(math.isnan(v) for v in (gold, naive)) or not answer_changing(naive, gold):
            continue
        if (
            t == "count" and gold == 0
        ):  # a count that is 0 once the code is dropped says nothing about the column
            continue
        out.append(
            {
                "template": t,
                "question": question(t, fname, col, code, thr, group),
                "gold": fmt(gold),
                "naive": fmt(naive),
                "rel_diff": rel_diff(naive, gold),
                "group": group,
                "threshold": thr,
            }
        )
    return out
