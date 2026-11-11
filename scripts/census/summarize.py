"""Census summary + labelling sheet. Input: data/census/results.jsonl from measure.py.

    .venv/bin/python scripts/census/summarize.py [--results ...] [--labels data/census/labels.csv] [--per-kind 20]

Prints (and writes summary.json beside the results):
  outcomes per unit kind, ARL distribution, per finding kind: units with >= 1 finding (prevalence), median rows,
  and units where the column mean moves by >= 5% if the suspect rows are not real (aggregate distortion).
The labelling sheet is a seeded stratified sample of findings (up to --per-kind per kind) with an empty `label`
column: a person marks each `defect` / `real` / `unclear` by opening the file. Precision = defect / (defect+real).
"""

import argparse
import csv
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261111
DISTORTION = 0.05


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=ROOT / "data/census/results.jsonl")
    ap.add_argument("--labels", type=Path, default=ROOT / "data/census/labels.csv")
    ap.add_argument("--per-kind", type=int, default=20)
    args = ap.parse_args()
    rows = [json.loads(x) for x in args.results.read_text().splitlines() if x.strip()]
    summary: dict = {}
    for unit in ("file", "record"):
        rs = [r for r in rows if r["unit"] == unit]
        built = [r for r in rs if r["outcome"] in ("built", "needs_selector")]
        kinds: dict[str, list[dict]] = defaultdict(list)
        for r in built:
            for f in r["findings"]:
                kinds[f["kind"]].append(f | {"slug": r["slug"]})
        per_kind = {}
        for k, fs in sorted(kinds.items()):
            units_with = {f["slug"] for f in fs}
            distorting = {
                f["slug"] for f in fs if f["shift"] is not None and abs(f["shift"]) >= DISTORTION
            }
            per_kind[k] = {
                "findings": len(fs),
                "units_with": len(units_with),
                "prevalence": round(len(units_with) / len(built), 3) if built else None,
                "median_rows": statistics.median(f["rows"] for f in fs),
                "units_mean_shift_ge_5pct": len(distorting),
            }
        summary[unit] = {
            "units": len(rs),
            "outcomes": dict(Counter(r["outcome"] for r in rs)),
            "arl": dict(sorted(Counter(r["arl"] for r in built).items())),
            "any_suspect": sum(
                any(f["kind"] != "absent_in_resource" for f in r["findings"]) for r in built
            ),
            "header_units": sum(r.get("header_units", 0) > 0 for r in built),
            "kinds": per_kind,
            "errors": dict(
                Counter(r.get("error", "").split(":")[0] for r in rs if r["outcome"] == "error")
            ),
        }
    out = args.results.with_name("summary.json")
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    rng = random.Random(SEED)
    pool: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        for f in r.get("findings", []):
            pool[f["kind"]].append(
                f | {"slug": r["slug"], "unit": r["unit"], "files": ";".join(r["files"])}
            )
    with args.labels.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(
            [
                "kind",
                "unit",
                "slug",
                "files",
                "column",
                "value",
                "rows",
                "shift",
                "detail",
                "label",
                "note",
            ]
        )
        for k in sorted(pool):
            for f in rng.sample(pool[k], min(args.per_kind, len(pool[k]))):
                w.writerow(
                    [
                        k,
                        f["unit"],
                        f["slug"],
                        f["files"],
                        f["column"],
                        f["value"],
                        f["rows"],
                        f["shift"],
                        f["detail"],
                        "",
                        "",
                    ]
                )
    print(f"labelling sheet: {args.labels}")


if __name__ == "__main__":
    main()
