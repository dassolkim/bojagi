"""Final-message parsing, typed answers and grading for the v2 harness.

The model ends with {"status","answer","confidence","data_issues"} (conditions.BASE). `parse_final` takes the last JSON
object carrying `status` or `answer`; `coerce` types the answer by the task's answer_type; `grade` uses
compare.match(pred, gold, answer_type) from scripts/eval_v2/compare.py when that module exists (written elsewhere),
else a strict provisional fallback. Label answers (B3) are graded here: exact Correct/Wrong after normalization.
"""

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

ANSWER_TYPES = ("number", "boolean", "category", "list[number]", "list[category]", "label")


def parse_final(text: str) -> dict | None:
    dec, found = json.JSONDecoder(), None
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = dec.raw_decode(text, i)
        except ValueError:
            continue
        if isinstance(obj, dict) and ("answer" in obj or "status" in obj):
            found = obj
    return found


def _num(v: Any) -> float:
    if isinstance(v, bool):
        raise ValueError("bool is not a number")
    if isinstance(v, int | float):
        x = float(v)
    elif isinstance(v, str):
        x = float(re.sub(r"[,\s%$]", "", v))
    else:
        raise ValueError("not a number")
    if not math.isfinite(x):
        raise ValueError("not finite")
    return x


def norm_label(v: Any) -> str | None:
    s = re.sub(r"[^a-z]", "", str(v).lower())
    return {"correct": "Correct", "wrong": "Wrong"}.get(s)


def coerce(value: Any, answer_type: str) -> Any:
    """The typed answer, or ValueError."""
    if answer_type == "number":
        return _num(value)
    if answer_type == "boolean":
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        if s in ("true", "yes"):
            return True
        if s in ("false", "no"):
            return False
        raise ValueError("not a boolean")
    if answer_type == "category":
        if value is None or isinstance(value, list | dict) or not str(value).strip():
            raise ValueError("not a category")
        return str(value).strip()
    if answer_type == "list[number]":
        if not isinstance(value, list):
            raise ValueError("not a list")
        return [None if x is None else _num(x) for x in value]  # null = a missing value, which a gold can hold
    if answer_type == "list[category]":
        if not isinstance(value, list) or any(isinstance(x, list | dict) for x in value):
            raise ValueError("not a list of categories")
        return [None if x is None else str(x).strip() for x in value]
    if answer_type == "label":
        lab = norm_label(value)
        if lab is None:
            raise ValueError("label must be Correct or Wrong")
        return lab
    raise ValueError(f"unknown answer_type {answer_type}")


def interpret(text: str, answer_type: str) -> dict:
    """{status, answer, confidence, data_issues, error}. status: answered | cannot_answer | error."""
    out: dict = {"status": "error", "answer": None, "confidence": None, "data_issues": "", "error": None}
    parsed = parse_final(text)
    if parsed is None:
        out["error"] = "format: no JSON object with `status`/`answer` in the final message"
        return out
    di = parsed.get("data_issues", "")
    out["data_issues"] = "; ".join(str(x) for x in di) if isinstance(di, list) else str(di or "")
    try:
        c = float(parsed.get("confidence"))  # type: ignore[arg-type]
        out["confidence"] = min(1.0, max(0.0, c)) if math.isfinite(c) else None
    except (TypeError, ValueError):
        pass
    st = str(parsed.get("status", "")).strip().lower()
    if st == "cannot_answer":
        out["status"] = "cannot_answer"
        return out
    if st not in ("answer", "answered", ""):
        out["error"] = f"format: status {st!r}"
        return out
    try:
        out["answer"] = coerce(parsed.get("answer"), answer_type)
        out["status"] = "answered"
    except ValueError as e:
        out["error"] = f"format: {e}"
    return out


def _fallback_match(pred: Any, gold: Any, answer_type: str) -> bool:
    """Provisional until compare.py exists: relative 1e-6 for numbers, exact normalized text, order-free lists."""

    def nrm(x: Any) -> str:
        return re.sub(r"\s+", " ", str(x).strip().casefold())

    def close(a: float, b: float) -> bool:
        return math.isclose(a, float(b), rel_tol=1e-6, abs_tol=1e-9)

    if answer_type == "number":
        return close(pred, gold)
    if answer_type == "boolean":
        return bool(pred) == bool(gold)
    if answer_type == "category":
        return nrm(pred) == nrm(gold)
    if answer_type == "list[number]":
        return len(pred) == len(gold) and all(close(a, b) for a, b in zip(sorted(pred), sorted(gold), strict=True))
    if answer_type == "list[category]":
        return sorted(map(nrm, pred)) == sorted(map(nrm, gold))
    raise ValueError(answer_type)


def grade(pred: Any, gold: Any, answer_type: str) -> tuple[bool, str]:
    """(correct, grader). A cannot_answer / error run has pred None and is never correct here."""
    if pred is None:
        return False, "none"
    if answer_type == "label":
        return norm_label(pred) is not None and norm_label(pred) == norm_label(gold), "label-exact"
    try:
        import compare  # type: ignore[import-not-found]  # scripts/eval_v2/compare.py, written separately

        match = compare.match
    except (ImportError, AttributeError):  # absent, or present without the agreed `match` function
        return _fallback_match(pred, gold, answer_type), "fallback"
    return bool(match(pred, gold, answer_type)), "compare"
