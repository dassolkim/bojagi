"""Census measurement: onboard every sampled file through the generic layer only (no LLM, no domain recipe
for these sources) and record what happened. Input: data/census/sample.jsonl from sample_zenodo.py.

    .venv/bin/python scripts/census/measure.py [--sample data/census/sample.jsonl] [--out data/census/results.jsonl]

Units of analysis (fixed before looking at results):
  file    each downloaded tabular file on its own
  record  the files of one record with the same extension, onboarded together, when there are >= 2 and they
          share at least half their columns (multi-file merge is where absent/constant-block findings can occur)
One JSON line per unit: outcome, ARL, shape, findings (kind, column, rows, shift), seconds. Re-running rebuilds
nothing that is already built (BuildId is content-addressed) but rewrites the results file.
"""

import argparse
import json
import shutil
import tempfile
import time
import traceback
from collections import defaultdict
from pathlib import Path

from bojagi.adp import open_adp
from bojagi.domains.bio import PACK
from bojagi.formats import UnsupportedFormat, open_tables, read_table
from bojagi.intake import source_for
from bojagi.sources import DatasetMeta, resolve_local
from bojagi.workspace import Workspace

ROOT = Path(__file__).resolve().parents[2]
OUTCOMES = ("built", "unsupported_format", "needs_selector", "empty", "error")


def _local(r: dict) -> str | None:
    return r.get("local_path") or r.get("path")


def _path(r: dict) -> Path:
    p = Path(str(_local(r)))
    return p if p.is_absolute() else ROOT / p


def _columns(path: Path) -> set[str] | None:
    try:
        ds = resolve_local(path, source_for("zenodo", None, None))
        refs = open_tables(ds.resources[0])
        return set(read_table(refs[0]).column_names) if len(refs) == 1 else None
    except Exception:
        return None


def _units(rows: list[dict]) -> list[tuple[str, list[Path], dict]]:
    out: list[tuple[str, list[Path], dict]] = []
    by_record: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("status") not in ("downloaded", "verified", "ok", "cached") or not _local(r):
            continue
        p = _path(r)
        out.append(("file", [p], r))
        by_record[(str(r["record_id"]), r.get("extension", p.suffix).lower())].append(r)
    for (_rid, _ext), rs in sorted(by_record.items()):
        if len(rs) < 2:
            continue
        paths = [_path(r) for r in rs]
        cols = [_columns(p) for p in paths]
        if any(c is None for c in cols):
            continue
        union, inter = set().union(*cols), set.intersection(*cols)  # type: ignore[arg-type]
        if union and len(inter) / len(union) >= 0.5:
            out.append(("record", paths, rs[0]))
    return out


def _onboard(ws: Workspace, kind: str, paths: list[Path], rec: dict, n: int) -> dict:
    src = source_for("zenodo", rec.get("license"), None)
    slug = f"{rec['record_id']}-{kind[0]}{n}"
    meta = DatasetMeta(
        title=rec.get("title") or slug, identifiers=tuple(x for x in [rec.get("doi")] if x)
    )
    if kind == "record":  # a directory view of exactly these files
        d = Path(tempfile.mkdtemp(prefix="census-"))
        for p in paths:
            (d / p.name).symlink_to(p)
        target = d
    else:
        target = paths[0]
    t0 = time.perf_counter()
    base = {
        "unit": kind,
        "record_id": rec["record_id"],
        "files": [p.name for p in paths],
        "slug": slug,
    }
    try:
        try:
            r = ws.onboard(target, source=src, slug=slug, meta=meta)
            sel = None
        except ValueError as e:
            if "pass selector" not in str(e):
                raise
            ds = resolve_local(target, src)
            refs = open_tables(ds.resources[0])
            if not refs:
                raise UnsupportedFormat(f"{target.name}: no table found") from e
            sel = max(refs, key=lambda x: int(x.layout.params.get("physical_rows", 0))).selector
            r = ws.onboard(target, source=src, slug=slug, meta=meta, selector=sel)
        adp = open_adp(ws.store.build_dir(r.build_id))
        t = adp.tables[0]
        return base | {
            "outcome": "needs_selector" if sel else "built",
            "selector": sel,
            "arl": r.arl,
            "rows": t.rows,
            "columns": len(t.columns),
            "numeric_columns": sum(c.dtype == "double" for c in t.columns),
            "header_units": sum(f.kind == "unit_in_header" for f in adp.findings),
            "findings": [
                {
                    "kind": f.kind,
                    "column": f.column,
                    "rows": f.rows,
                    "value": f.value,
                    "shift": f.shift,
                    "detail": f.detail,
                }
                for f in adp.findings
                if f.kind != "unit_in_header"
            ],
            "seconds": round(time.perf_counter() - t0, 2),
        }
    except UnsupportedFormat as e:
        return base | {"outcome": "unsupported_format", "error": str(e)[:300]}
    except Exception as e:
        empty = "no columns" in str(e).lower() or "empty" in str(e).lower()
        return base | {
            "outcome": "empty" if empty else "error",
            "error": f"{type(e).__name__}: {str(e)[:300]}",
            "trace": traceback.format_exc(limit=3)[-600:],
        }
    finally:
        if kind == "record":
            shutil.rmtree(target, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=Path, default=ROOT / "data/census/sample.jsonl")
    ap.add_argument("--out", type=Path, default=ROOT / "data/census/results.jsonl")
    ap.add_argument("--workspace", type=Path, default=ROOT / "data/census/ws")
    args = ap.parse_args()
    rows = [json.loads(line) for line in args.sample.read_text().splitlines() if line.strip()]
    ws = Workspace(args.workspace, PACK)
    units = _units(rows)
    with args.out.open("w") as f:
        for n, (kind, paths, rec) in enumerate(units):
            res = _onboard(ws, kind, paths, rec, n)
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{n + 1}/{len(units)} {kind:6} {res['outcome']:18} {res['slug']}")


if __name__ == "__main__":
    main()
