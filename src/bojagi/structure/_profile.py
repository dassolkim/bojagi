"""Structure knowledge: what a table looks like. Pure functions over an Arrow table; no I/O, no LLM.

Three products with three disclosure levels (ADR-003):
  Structure  (D1) names, kinds, null/distinct stats, null-marker candidates, value ranges
  Sample     (D2) raw rows. Only ever leaves this module through planning.Gate, which masks it.
  Fingerprint     a coarse bucket key. It indexes the plan cache; it is never the proof of a match.
"""

import re
from collections import Counter
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

import pyarrow as pa

from bojagi._arrow import count_nulls_or_empty
from bojagi._types import Frozen, KindId, StructureKey, digest

NUMERIC, TEXT, NULL, STRUCT = KindId("numeric"), KindId("text"), KindId("null"), KindId("nested")
_NUM = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


@runtime_checkable
class Recognizer(Protocol):
    """Domain-contributed column kind (chem.smiles, bio.chembl_id). Cheap and deterministic: it labels
    columns, it does not validate them. Validation is an invariant in the plan, checked at execution."""

    kind: KindId
    specificity: int  # higher wins when several score >= threshold
    high_precision: (
        bool  # only these may split or merge fingerprint buckets; heuristics label columns only
    )

    def score(self, values: Sequence[str]) -> float: ...


class ColumnProfile(Frozen):
    position: int
    name: str
    storage: KindId  # NUMERIC | TEXT | NULL | NESTED (what the cells parse as)
    kind: KindId  # most specific recognizer >= threshold, else storage
    precise: bool = (
        False  # kind came from a high-precision recognizer, so it may enter the Fingerprint
    )
    n_null: int
    n_distinct: int
    null_markers: tuple[
        str, ...
    ] = ()  # frequent non-numeric strings inside a numeric column ("해당 없음")
    is_integral: bool | None = (
        None  # facet, deliberately outside the fingerprint (TDC ames is int, herg float)
    )
    min: float | None = None
    max: float | None = None
    top_values: tuple[tuple[str, int], ...] = ()  # only when distinct <= 50


class Structure(Frozen):
    format: str
    ordered: bool
    n_rows: int
    columns: tuple[ColumnProfile, ...]


class Sample(Frozen):
    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]  # strided: head k + evenly spaced k; deterministic


class Profile(Frozen):
    structure: Structure
    sample: Sample


class Fingerprint(Frozen):
    key: StructureKey
    format: str
    shape: tuple[tuple[KindId, int], ...]  # sorted kind multiset

    @classmethod
    def of(cls, s: Structure) -> "Fingerprint":
        # Position, names and int/float facets are excluded on purpose: measured on the 5 real TDC files,
        # a named key gives 2 buckets (ld50_zhu has ID,X,Y), an int/float-faceted key gives 2 (ames is int),
        # this key gives 1. See evidence_fingerprint.txt.
        # Only high-precision recognizer kinds enter the key; a heuristic label falls back to storage.
        shape = tuple(
            sorted(Counter(c.kind if c.precise else c.storage for c in s.columns).items())
        )
        return cls(
            key=StructureKey(digest({"f": s.format, "s": shape})[:16]), format=s.format, shape=shape
        )


def _strided(n: int, m: int) -> list[int]:
    """m rows evenly spaced from the first to the last. Recognizer ratios are judged on this sample, so it must be
    unbiased: a file sorted by a column (train rows, then test rows) is seen in proportion, tail included."""
    if n <= m:
        return list(range(n))
    return [i * (n - 1) // (m - 1) for i in range(m)]


def profile(
    table: pa.Table,
    *,
    format: str,
    ordered: bool,
    recognizers: Sequence[Recognizer],
    threshold: float = 0.95,
    sample_k: int = 20,
    scan_cap: int = 5000,
) -> Profile:
    idx = _strided(table.num_rows, scan_cap)
    cols: list[ColumnProfile] = []
    for pos, name in enumerate(table.column_names):
        col = table.column(pos)
        if pa.types.is_nested(col.type):
            cols.append(
                ColumnProfile(
                    position=pos,
                    name=name,
                    storage=STRUCT,
                    kind=STRUCT,
                    n_null=col.null_count,
                    n_distinct=0,
                )
            )
            continue
        vals = [v for v in (col.take(idx).to_pylist()) if v is not None and v != ""]
        n_null = count_nulls_or_empty(col)
        svals = [str(v) for v in vals]
        numeric = [v for v in svals if _NUM.match(v)]
        marker_counts = Counter(v for v in svals if not _NUM.match(v))
        is_num = bool(svals) and len(numeric) / len(svals) >= threshold
        storage = (
            NULL
            if not svals
            else NUMERIC
            if (is_num or (pa.types.is_integer(col.type) or pa.types.is_floating(col.type)))
            else TEXT
        )
        kind, precise = storage, False
        if (
            storage == TEXT
        ):  # numeric is decided first: a number column is never offered to text recognizers
            hits = [
                (r.specificity, r.kind, r.high_precision)
                for r in recognizers
                if r.score(svals) >= threshold
            ]
            if hits:
                _, kind, precise = max(hits)
        nums = [float(v) for v in numeric]
        cols.append(
            ColumnProfile(
                position=pos,
                name=name,
                storage=storage,
                kind=kind,
                precise=precise,
                n_null=n_null,
                n_distinct=len(set(svals)),
                null_markers=tuple(m for m, c in marker_counts.most_common(5))
                if storage == NUMERIC
                else (),
                is_integral=all(float(v).is_integer() for v in numeric) if numeric else None,
                min=min(nums) if nums else None,
                max=max(nums) if nums else None,
                top_values=tuple(Counter(svals).most_common(8)) if len(set(svals)) <= 50 else (),
            )
        )
    st = Structure(format=format, ordered=ordered, n_rows=table.num_rows, columns=tuple(cols))
    rows = tuple(
        tuple(None if v is None else str(v) for v in r.values())
        for r in table.take(_strided(table.num_rows, sample_k)).to_pylist()
    )
    return Profile(structure=st, sample=Sample(columns=tuple(table.column_names), rows=rows))
