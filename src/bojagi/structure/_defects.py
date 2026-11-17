"""Suspect values a generic transformation would carry through silently. Pure functions over the per-resource
Arrow tables, before they are concatenated; no domain knowledge, no LLM.

A finding is a report, never a rewrite: the value may be real. The point is that an aggregate over the column
changes if it is not, and the reader of the data product should know by how much (`mean_with`, `mean_without`).

  placeholder_value      a sentinel (-1, -999, 9999, ...) repeated and far below/above every other value. Not 0:
                         a 0 inside one column is as often real as filled in, so only a domain rule can tell
  constant_in_resource   one source file holds a single value the other files never contain (a filled-in block)
  absent_in_resource     a column missing from some files: after the merge its NULL means "not recorded there"
  non_numeric_values     text inside a numeric column ("NaN", "-", "0.4~0.8"): the cast reads it as NULL
  unit_in_header         a unit written in the column name ("Temp. (°C)")
  mixed_units            a `<column>.unit` field (flattened {value, unit} records) that names several units
"""

import re
from collections import Counter
from collections.abc import Sequence
from typing import Literal

import pyarrow as pa

from bojagi._types import Frozen

FindingKind = Literal[
    "placeholder_value",
    "constant_in_resource",
    "absent_in_resource",
    "non_numeric_values",
    "unit_in_header",
    "mixed_units",
]

SENTINEL_GAP = 0.5  # -999 among 10..60: the gap to the other values, in units of their span
SENTINELS = (0.0, -1.0, -9.0, -99.0, -999.0, -9999.0, 99.0, 999.0, 9999.0, 99999.0)
_NUM = re.compile(r"^\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?\s*$")
_HEADER_UNIT = re.compile(r"^(?P<name>.*?\S)\s*[\(\[](?P<unit>[^()\[\]]{1,16})[\)\]]\s*$")
_LABEL = re.compile(
    r"^[A-Za-z]?\d+(\.\d+)?$"
)  # 'A1', '2', '3.5': a sample label or index, not a unit
_UNITISH = re.compile(r"^[%‰°µμΩÅa-zA-Z0-9/·.\-\^²³⁻¹ ]+$")
_UNIT_TOKEN = re.compile(
    r"%|°|/|\^|²|³|⁻|µ|μ|Å|\b(?:[kmnpµμ]?(?:g|m|l|L|s|M|mol|Pa|bar|V|A|W|J|K|Hz|eV|h|min|nm|ppm|ppb|rpm|wt|at|mbar|torr|Torr|sccm)\d?)\b"
)


class Finding(Frozen):
    kind: FindingKind
    column: str
    rows: int  # rows the finding concerns
    value: str | None = None  # the suspect value, marker list or unit
    resources: tuple[str, ...] = ()  # source files involved, by name
    mean_with: float | None = None  # mean over the column as the merge leaves it
    mean_without: float | None = None  # mean excluding the suspect rows
    detail: str = ""

    @property
    def shift(self) -> float | None:
        """Relative change of the column mean if the suspect rows are not real values."""
        if self.mean_with is None or not self.mean_without:
            return None
        return (self.mean_with - self.mean_without) / abs(self.mean_without)


def header_unit(name: str) -> tuple[str, str] | None:
    """'Temp. (°C)' -> ('Temp.', '°C'). None when the bracket does not look like a unit ('Sample (A1)' is kept
    only if it names a unit token)."""
    m = _HEADER_UNIT.match(name)
    if not m:
        return None
    unit = m["unit"].strip()
    if not unit or _LABEL.match(unit) or not _UNITISH.match(unit):
        return None
    if not _UNIT_TOKEN.search(unit):
        return None
    return m["name"], unit


def _numbers(col: pa.ChunkedArray | pa.Array) -> tuple[list[float | None], Counter[str]]:
    """Per row: the float value, or None. Non-numeric non-empty strings are counted as markers."""
    out: list[float | None] = []
    markers: Counter[str] = Counter()
    for v in col.to_pylist():
        if v is None or isinstance(v, bool):
            out.append(None)
        elif isinstance(v, int | float):
            out.append(float(v) if v == v else None)
        elif isinstance(v, str) and v.strip():
            if _NUM.match(v):
                out.append(float(v))
            else:
                out.append(None)
                markers[v.strip()] += 1
        else:
            out.append(None)
    return out, markers


def _units(tables: Sequence[pa.Table], present: Sequence[int], col: str) -> Counter[str]:
    return Counter(
        str(v).strip()
        for i in present
        for v in tables[i].column(col).to_pylist()
        if v is not None and str(v).strip()
    )


def _mean(xs: Sequence[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def _numeric(values: Sequence[float | None], markers: Counter[str], threshold: float = 0.9) -> bool:
    n = sum(v is not None for v in values)
    total = n + sum(markers.values())
    return n >= 3 and n / total >= threshold


def scan(tables: Sequence[pa.Table], names: Sequence[str]) -> tuple[Finding, ...]:
    """`tables[i]` was read from the file called `names[i]`; they are about to be merged into one table."""
    out: list[Finding] = []
    columns: dict[str, None] = {}
    for t in tables:
        columns.update(dict.fromkeys(t.column_names))
    for col in columns:
        present = [i for i, t in enumerate(tables) if col in t.column_names]
        if len(present) < len(tables):
            missing = [i for i in range(len(tables)) if i not in present]
            out.append(
                Finding(
                    kind="absent_in_resource",
                    column=col,
                    rows=sum(tables[i].num_rows for i in missing),
                    resources=tuple(names[i] for i in missing),
                    detail=f"absent from {len(missing)} of {len(tables)} files; NULL there means not recorded",
                )
            )
        if hu := header_unit(col):
            out.append(Finding(kind="unit_in_header", column=col, rows=0, value=hu[1]))
        if col.endswith(".unit") and (units := _units(tables, present, col)) and len(units) > 1:
            out.append(
                Finding(
                    kind="mixed_units",
                    column=col.removesuffix(".unit"),
                    rows=sum(units.values()),
                    value=", ".join(units),
                    detail=f"one column, {len(units)} units: {', '.join(f'{u!r} x{n}' for u, n in units.most_common(4))}",
                )
            )
        if any(pa.types.is_nested(tables[i].schema.field(col).type) for i in present):
            continue
        parts = {i: _numbers(tables[i].column(col)) for i in present}
        values = [v for i in present for v in parts[i][0]]
        markers: Counter[str] = sum((parts[i][1] for i in present), Counter())
        if not _numeric(values, markers):
            continue
        if markers:
            out.append(
                Finding(
                    kind="non_numeric_values",
                    column=col,
                    rows=sum(markers.values()),
                    value=", ".join(f"{m!r} x{n}" for m, n in markers.most_common(5)),
                    detail=f"text in a numeric column, read as NULL: {', '.join(f'{m!r} x{n}' for m, n in markers.most_common(4))}",
                )
            )
        out.extend(_placeholders(col, present, parts, names))
    return tuple(out)


def _placeholders(
    col: str,
    present: Sequence[int],
    parts: dict[int, tuple[list[float | None], Counter[str]]],
    names: Sequence[str],
) -> list[Finding]:
    every = [v for i in present for v in parts[i][0] if v is not None]
    mean_all = _mean(every)
    found: list[Finding] = []
    flagged: set[float] = set()
    if len(present) > 1:
        for i in present:
            vals = [v for v in parts[i][0] if v is not None]
            if len(vals) < 3 or len(set(vals)) != 1:
                continue
            c = vals[0]
            others = [v for j in present if j != i for v in parts[j][0] if v is not None]
            if len(set(others)) < 2 or min(others) <= c <= max(others):
                continue
            if (
                c not in SENTINELS
                and min(others) - c < (max(others) - min(others))
                and c - max(others) < (max(others) - min(others))
            ):
                continue  # just outside the others' range: a different regime, not a filled block
            found.append(
                Finding(
                    kind="constant_in_resource",
                    column=col,
                    rows=len(vals),
                    value=_fmt(c),
                    resources=(names[i],),
                    mean_with=mean_all,
                    mean_without=_mean([v for v in every if v != c]),
                    detail=f"every row of {names[i]} is {_fmt(c)}; other files range {_fmt(min(others))}..{_fmt(max(others))}",
                )
            )
            flagged.add(c)
    counts = Counter(every)
    for c in SENTINELS:
        if (
            c == 0
        ):  # within one column a 0 is as often real (no dopant) as filled in: a domain rule decides
            continue
        n = counts.get(c, 0)
        if c in flagged or n < max(3, 0.02 * len(every)):
            continue
        rest = [v for v in every if v != c]
        if len(set(rest)) < 2:
            continue
        lo, hi = min(rest), max(rest)
        span = hi - lo
        if not (c < lo - SENTINEL_GAP * span or c > hi + SENTINEL_GAP * span):
            continue
        found.append(
            Finding(
                kind="placeholder_value",
                column=col,
                rows=n,
                value=_fmt(c),
                resources=tuple(names[i] for i in present if c in parts[i][0]),
                mean_with=mean_all,
                mean_without=_mean(rest),
                detail=f"{n} rows are {_fmt(c)}; all other values lie in {_fmt(lo)}..{_fmt(hi)}",
            )
        )
    return found


def _fmt(x: float) -> str:
    return str(int(x)) if x.is_integer() else f"{x:g}"
