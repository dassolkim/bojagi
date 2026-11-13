"""Answer comparator (design 25 section 2.6), one rule for oracle validation, layer moves and agent scoring.

Semantics follow the official DataBench evaluator (`databench_eval.Evaluator.default_compare`, MIT licence,
github.com/jorses/databench_eval, src/databench_eval/eval.py): same null handling, boolean synonyms, category
string/date equality, list parsing by comma, number cleaning to digits, '.', '-'. The one deliberate change is
the number rule: the official one truncates to two decimals, ours is relative tolerance 1% with absolute 1e-9
near zero (design section 2.6 and 23). List order is ignored, as in the official rule (see INTERPRETATIONS in
the build report: the design's "order if the question requires it" cannot be detected from DataBench items).
"""

import math
import re
from collections.abc import Iterable

import numpy as np
import pandas as pd

REL_TOL = 0.01
ABS_TOL = 1e-9
STRIP_CHARS = "[]'\" "
NULLS = {None, "nan", "", " ", "np.nan", "None", "NaN", "NaT", "<NA>"}
TRUE = {"true", "yes", "y"}
FALSE = {"false", "no", "n"}


def _is_null(x) -> bool:
    if x is None:
        return True
    if isinstance(x, float) and math.isnan(x):
        return True
    return str(x).strip(STRIP_CHARS) in NULLS


def _to_float(x) -> float:
    if isinstance(x, (int, float, np.integer, np.floating)) and not isinstance(x, bool):
        return float(x)
    s = str(x).strip(STRIP_CHARS + "\t\n")
    try:
        return float(s.replace(",", "")) if "," in s and s.replace(",", "").lstrip("-").replace(".", "", 1).isdigit() else float(s)
    except ValueError:
        cleaned = "".join(c for c in s if c.isdigit() or c in ".-")
        return float(cleaned)


def numbers_close(a: float, b: float, rel: float = REL_TOL, abs_: float = ABS_TOL) -> bool:
    if math.isnan(a) or math.isnan(b):
        return False
    return math.isclose(a, b, rel_tol=rel, abs_tol=abs_)


def _split_list(x) -> list[str]:
    if isinstance(x, (list, tuple, np.ndarray, pd.Series)):
        return [str(v) for v in x]
    return [v for v in str(x).strip().strip("[]").split(",")]


_DATEISH = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{2,4}")


def _dates_equal(a: list[str], b: list[str]) -> bool | None:
    # The official rule tries to_datetime on any string (so "-9999" parses as a year); only date-looking text counts here.
    if not all(_DATEISH.search(i) for i in a + b):
        return None
    try:
        da = [pd.to_datetime(i).date() for i in a]
        db = [pd.to_datetime(i).date() for i in b]
    except (ValueError, TypeError, OverflowError, NotImplementedError):
        return None
    return set(da) == set(db)


def _same_number(a: str, b: str) -> bool:
    """"1" and "1.0" are one category: a NaN injected into an integer column turns the oracle's output into a float."""
    try:
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12)
    except ValueError:
        return False


def _canon(s: str) -> str:
    try:
        f = float(s)
    except ValueError:
        return s
    return repr(f) if f == f else s


def _num_list(x) -> list[float]:
    vals = [float("nan") if str(v).strip(STRIP_CHARS) in NULLS else _to_float(v) for v in _split_list(x) if str(v).strip()]
    return sorted(vals, key=lambda v: (math.isnan(v), v))


def compare(value, truth, semantic: str, rel: float = REL_TOL) -> bool:
    """True when `value` (agent/oracle output) matches `truth` (DataBench answer) for the answer type."""
    semantic = semantic.strip()
    vn, tn = _is_null(value), _is_null(truth)
    if vn and tn:
        return True
    if vn or tn:
        return False
    vs, ts = str(value).strip(STRIP_CHARS), str(truth).strip(STRIP_CHARS)
    if semantic == "boolean":
        return (vs.lower() in TRUE and ts.lower() in TRUE) or (vs.lower() in FALSE and ts.lower() in FALSE)
    if semantic == "category":
        if vs == ts or _same_number(vs, ts):
            return True
        d = _dates_equal([vs], [ts])
        return bool(d) if d is not None else False
    if semantic == "number":
        try:
            return numbers_close(_to_float(value), _to_float(truth), rel)
        except (ValueError, TypeError):
            return False
    if semantic == "list[category]":
        vl = [s.strip(STRIP_CHARS) for s in _split_list(value)]
        tl = [s.strip(STRIP_CHARS) for s in _split_list(truth)]
        vl = ["" if s in NULLS else s for s in vl]
        tl = ["" if s in NULLS else s for s in tl]
        if len(vl) != len(tl):
            return False
        d = _dates_equal(vl, tl)
        if d is not None:
            return d
        return set(map(_canon, vl)) == set(map(_canon, tl))
    if semantic == "list[number]":
        try:
            vl = _num_list(value)
            tl = _num_list(truth)
        except (ValueError, TypeError):
            return False
        # a missing element (NaN in a gold, null in an answer) matches only a missing element
        return len(vl) == len(tl) and all(
            (math.isnan(a) and math.isnan(b)) or numbers_close(a, b, rel) for a, b in zip(vl, tl, strict=True)
        )
    raise ValueError(f"semantic not supported: {semantic}")


def _scalar(x):
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, pd.Timestamp):
        return x.date().isoformat() if x == x.normalize() else x.isoformat()
    return x


def normalize_output(x) -> str:
    """Turn an `answer(df)` return value into the string form `compare` reads (lists as '[a, b]')."""
    if isinstance(x, pd.DataFrame):
        x = x.iloc[:, 0] if x.shape[1] == 1 else x.to_numpy().ravel()
    if isinstance(x, pd.Index):
        x = list(x)
    if isinstance(x, (pd.Series, np.ndarray, set, frozenset)):
        x = list(x.tolist() if hasattr(x, "tolist") else x)
    if isinstance(x, Iterable) and not isinstance(x, (str, bytes, dict)):
        return "[" + ", ".join(_fmt(_scalar(v)) for v in x) + "]"
    return _fmt(_scalar(x))


def _fmt(v) -> str:
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        return repr(v)
    return str(v)


def match(pred, gold, answer_type: str) -> bool:
    """Grader hook used by answer.grade: an unparseable prediction is wrong, not an error."""
    try:
        return compare(pred, gold, answer_type)
    except ValueError:
        return False
