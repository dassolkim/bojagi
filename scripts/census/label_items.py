"""Blind labelling items for the census precision study. Input: results.jsonl (measure.py) + sample.jsonl.

    .venv/bin/python scripts/census/label_items.py [--per-type 25]

Candidate pool (fixed before labelling): every rule finding of a judgeable kind, plus `zero_in_column`, a relaxed
candidate the rules deliberately skip (a repeated 0 in a numeric column whose other values are all > 0), so a
triage method can be scored on recall too. `absent_in_resource` and `unit_in_header` are facts, not judgments,
and are left out.

Each item shows a labeller only what a careful person would open the file to see: dataset title, file, column,
the suspect value(s), stats of the other values and example rows with and without it. It does NOT show which rule
fired, the rule's detail or the mean shift (anchoring). Output beside --results: items.jsonl (+ items_key.jsonl, the
item -> finding map, which labellers must not read).
"""

import argparse
import json
import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa

from bojagi.formats import open_tables, read_table
from bojagi.intake import source_for
from bojagi.sources import resolve_local

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261111
_NUM = re.compile(r"^\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?\s*$")
TYPE = {
    "constant_in_resource": "value",
    "placeholder_value": "value",
    "zero_in_column": "value",
    "non_numeric_values": "text",
    "mixed_units": "units",
}
QUESTION = {
    "value": "Rows where `{column}` = {value}: is {value} a real recorded value, or a placeholder / fill-in for "
    "a value that was not recorded? Labels: placeholder | real | unclear.",
    "text": "`{column}` is otherwise numeric; the text entries below would become NULL when the column is read "
    "as numbers. Does that lose information (the entry carries a value, a range, a value plus a note) or is the "
    "entry only a missing-value marker, or is the row a header / unit line inside the data? Labels: loses_value | "
    "missing_marker | embedded_header | unclear.",
    "units": "`{column}` has a per-row unit field with the units below. Is this a real inconsistency (different "
    "units for one quantity, or a wrong unit) or equivalent spellings of one unit? Labels: inconsistent | "
    "equivalent | unclear.",
}


def _num(v: object) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int | float):
        return float(v) if v == v else None
    return float(v) if isinstance(v, str) and _NUM.match(v) else None


def _read(path: Path, selector: str | None) -> pa.Table:
    ds = resolve_local(path, source_for("zenodo", None, None))
    refs = open_tables(ds.resources[0])
    if selector:
        refs = [r for r in refs if r.selector == selector] or refs
    elif len(refs) > 1:
        refs = [r for r in refs if r.selector == "$"] or [
            max(refs, key=lambda x: int(x.layout.params.get("physical_rows", 0)))
        ]
    return read_table(refs[0])


def _rows(paths: list[Path], selector: str | None) -> list[dict]:
    out = []
    for p in paths:
        for r in _read(p, selector).to_pylist():
            out.append({"_source_file": p.name, **r})
    return out


def _cell(v: object) -> object:
    s = v if isinstance(v, int | float) or v is None else str(v)
    return s[:40] if isinstance(s, str) else s


def _view(rows: list[dict], column: str, cols: list[str]) -> list[dict]:
    keep = [c for c in cols if c != column][:7]
    return [{k: _cell(r.get(k)) for k in ["_source_file", column, *keep]} for r in rows]


def _zero_candidates(rows: list[dict], cols: list[str], flagged: set[str]) -> list[str]:
    out = []
    for c in cols:
        if c in flagged:
            continue
        vals = [_num(r.get(c)) for r in rows]
        nums = [v for v in vals if v is not None]
        zeros = sum(v == 0 for v in nums)
        if (
            len(nums) >= 10
            and zeros >= max(3, 0.02 * len(nums))
            and all(v > 0 for v in nums if v != 0)
            and len({v for v in nums if v != 0}) >= 2
        ):
            out.append(c)
    return out


def _draw(cands: list, n: int, cap: int, rng: random.Random) -> list:
    """Round-robin over files, at most `cap` items per file: one file with many columns must not fill the kind."""
    by_file: dict[str, list] = defaultdict(list)
    for c in cands:
        by_file[c[0]["slug"]].append(c)
    files = list(by_file)
    rng.shuffle(files)
    for f in files:
        rng.shuffle(by_file[f])
    out: list = []
    for r in range(cap):
        out += [by_file[f][r] for f in files if r < len(by_file[f])]
    return out[:n]


def _item(
    kind: str, unit: dict, column: str, value: str | None, rows: list[dict], rng: random.Random
) -> dict:
    cols = list(rows[0].keys()) if rows else []
    t = TYPE[kind]
    item = {
        "type": t,
        "dataset_title": unit.get("title", ""),
        "files": unit["files"],
        "column": column,
        "n_rows": len(rows),
        "other_columns": [c for c in cols if c not in ("_source_file", column)][:30],
    }
    if t == "value":
        v = float(value) if value is not None else 0.0
        hit = [r for r in rows if _num(r.get(column)) == v]
        rest = [x for x in (_num(r.get(column)) for r in rows) if x is not None and x != v]
        item |= {
            "suspect_value": value,
            "suspect_rows": len(hit),
            "other_values": {
                "n": len(rest),
                "min": min(rest) if rest else None,
                "median": statistics.median(rest) if rest else None,
                "max": max(rest) if rest else None,
                "distinct": len(set(rest)),
            },
            "rows_with_value": _view(rng.sample(hit, min(6, len(hit))), column, cols),
            "rows_without_value": _view(
                rng.sample([r for r in rows if r not in hit], min(6, len(rows) - len(hit))),
                column,
                cols,
            ),
        }
    elif t == "text":
        texts = defaultdict(int)
        for r in rows:
            v = r.get(column)
            if isinstance(v, str) and v.strip() and _num(v) is None:
                texts[v.strip()[:80]] += 1
        nums = [x for x in (_num(r.get(column)) for r in rows) if x is not None]
        item |= {
            "text_entries": sorted(texts.items(), key=lambda kv: -kv[1])[:8],
            "numeric_values": {
                "n": len(nums),
                "min": min(nums) if nums else None,
                "max": max(nums) if nums else None,
            },
            "rows_with_text": _view(
                [r for r in rows if isinstance(r.get(column), str) and _num(r.get(column)) is None][
                    :6
                ],
                column,
                cols,
            ),
        }
    else:
        ucol = f"{column}.unit"
        by_unit = defaultdict(list)
        for r in rows:
            if (u := r.get(ucol)) not in (None, ""):
                by_unit[str(u)].append(_cell(r.get(column)))
        item |= {
            "units": {u: {"rows": len(vs), "example_values": vs[:5]} for u, vs in by_unit.items()}
        }
    item["question"] = QUESTION[t].format(column=column, value=value)
    return item


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=ROOT / "data/census/results.jsonl")
    ap.add_argument("--sample", type=Path, default=ROOT / "data/census/sample.jsonl")
    ap.add_argument("--per-type", type=int, default=25)
    ap.add_argument("--per-file", type=int, default=3)
    args = ap.parse_args()
    rng = random.Random(SEED)
    sample = [json.loads(x) for x in args.sample.read_text().splitlines() if x.strip()]
    where = {
        (str(s["record_id"]), Path(s["path"]).name): ROOT / s["path"]
        for s in sample
        if s.get("path")
    }
    titles = {str(s["record_id"]): s.get("title", "") for s in sample}
    results = [json.loads(x) for x in args.results.read_text().splitlines() if x.strip()]
    pool: dict[str, list[tuple[dict, str, str | None]]] = defaultdict(list)
    for u in results:
        if u["outcome"] not in ("built", "needs_selector"):
            continue
        u["title"] = titles.get(str(u["record_id"]), "")
        flagged = set()
        for f in u["findings"]:
            if f["kind"] in TYPE:
                pool[f["kind"]].append((u, f["column"], f["value"]))
                flagged.add(f["column"])
        if u["unit"] == "file":
            paths = [where[(str(u["record_id"]), n)] for n in u["files"]]
            try:
                rows = _rows(paths, u.get("selector"))
            except Exception:
                continue
            cols = [c for c in (rows[0].keys() if rows else []) if c != "_source_file"]
            for c in _zero_candidates(rows, cols, flagged):
                pool["zero_in_column"].append((u, c, "0"))
    drawn = []
    for kind in sorted(pool):
        for u, column, value in _draw(pool[kind], args.per_type, args.per_file, rng):
            paths = [where[(str(u["record_id"]), n)] for n in u["files"]]
            item = _item(kind, u, column, value, _rows(paths, u.get("selector")), rng)
            drawn.append(
                (
                    item,
                    {
                        "kind": kind,
                        "slug": u["slug"],
                        "unit": u["unit"],
                        "column": column,
                        "value": value,
                    },
                )
            )
    rng.shuffle(
        drawn
    )  # ids are given after the shuffle: neither order nor id reveals which rule fired
    out = args.results.parent
    with (out / "items.jsonl").open("w") as fi, (out / "items_key.jsonl").open("w") as fk:
        for n, (item, k) in enumerate(drawn, 1):
            iid = f"I{n:03d}"
            fi.write(json.dumps({"id": iid, **item}, ensure_ascii=False, default=str) + "\n")
            fk.write(json.dumps({"id": iid, **k}, ensure_ascii=False) + "\n")
    print(
        dict(Counter(k["kind"] for _, k in drawn)),
        "pool:",
        {k: len(v) for k, v in pool.items()},
    )


if __name__ == "__main__":
    main()
