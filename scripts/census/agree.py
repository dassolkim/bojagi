"""Reference labels from a panel of independent model families, a short review sheet for a person, and the scores.

    .venv/bin/python scripts/census/agree.py --dir data/census-holdout            # agreement + review.csv
    .venv/bin/python scripts/census/agree.py --dir data/census-holdout --score    # scores.json

Panel (default claude, gemini, grok, qwen: four families, none from the triage arm's vendor). An item's reference is
the label at least --min panel members gave. Items without such a majority go to review.csv with every panel
reason; so does a seeded audit of AUDIT majority items. A person fills `user_label` (optional: unfilled splits stay
unresolved). Rule precision is reported three ways: majority only, with the person's labels, and conservative
(an unresolved item counts against the rule). Items cluster in files, so each kind also reports files. The triage
arm (labels_<triage>) and the extra labeller (sol, same vendor as the triage arm) are scored against the panel.
"""

import argparse
import csv
import itertools
import json
import random
from collections import Counter
from pathlib import Path

SEED = 20261112
AUDIT = 10
POSITIVE = {"placeholder", "loses_value", "embedded_header", "inconsistent"}
RULE_KINDS = {"placeholder_value", "non_numeric_values", "constant_in_resource", "mixed_units"}


def _jsonl(p: Path) -> dict[str, dict]:
    return {(r := json.loads(x))["id"]: r for x in p.read_text().splitlines() if x.strip()}


def _evidence(item: dict) -> str:
    if item["type"] == "value":
        o = item["other_values"]
        return (
            f"value {item['suspect_value']} in {item['suspect_rows']} rows; "
            f"others n={o['n']} min={o['min']} median={o['median']} max={o['max']}"
        )
    if item["type"] == "text":
        return "texts " + "; ".join(f"{t!r} x{n}" for t, n in item["text_entries"])
    return "units " + ", ".join(f"{u} x{v['rows']}" for u, v in item["units"].items())


def _kappa(a: dict, b: dict, ids: list[str]) -> float:
    po = sum(a[i]["label"] == b[i]["label"] for i in ids) / len(ids)
    ca, cb = Counter(a[i]["label"] for i in ids), Counter(b[i]["label"] for i in ids)
    pe = sum(ca[x] * cb[x] for x in ca) / len(ids) ** 2
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def _majority(labels: list[str], k: int) -> str | None:
    top, n = Counter(labels).most_common(1)[0]
    return top if n >= k else None


def _precision(labels: list[str]) -> dict:
    pos = sum(x in POSITIVE for x in labels)
    neg = sum(x not in POSITIVE and x != "unclear" for x in labels)
    return {
        "defect": pos,
        "not_defect": neg,
        "unclear": labels.count("unclear"),
        "precision": round(pos / (pos + neg), 3) if pos + neg else None,
    }


def _arm(rows: list[tuple[bool, bool]]) -> dict:
    c = Counter(rows)
    tp, fp, fn = c[(True, True)], c[(True, False)], c[(False, True)]
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(tp / (tp + fp), 3) if tp + fp else None,
        "recall": round(tp / (tp + fn), 3) if tp + fn else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--panel", default="claude,gemini,grok,qwen")
    ap.add_argument("--min", type=int, default=3)
    ap.add_argument("--triage", default="luna")
    ap.add_argument("--extra", default="sol")
    ap.add_argument("--score", action="store_true")
    args = ap.parse_args()
    d = args.dir
    items, key = _jsonl(d / "items.jsonl"), _jsonl(d / "items_key.jsonl")
    panel = {m: _jsonl(d / f"labels_{m}.jsonl") for m in args.panel.split(",")}
    others = {m: _jsonl(d / f"labels_{m}.jsonl") for m in (args.triage, args.extra) if m}
    ids = sorted(items)
    if missing := [(m, i) for m, labs in (panel | others).items() for i in ids if i not in labs]:
        raise SystemExit(f"labels missing: {missing[:5]}")
    major = {i: _majority([p[i]["label"] for p in panel.values()], args.min) for i in ids}
    split = [i for i in ids if major[i] is None]
    sheet = d / "review.csv"

    if not args.score:
        audit = sorted(random.Random(SEED).sample([i for i in ids if major[i]], AUDIT))
        names = list(panel)
        with sheet.open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(
                [
                    "id",
                    "why",
                    "type",
                    "dataset",
                    "files",
                    "column",
                    "evidence",
                    "question",
                    "panel_majority",
                ]
                + [f"{m}:{x}" for m in names for x in ("label", "reason")]
                + ["user_label", "note"]
            )
            for i in sorted(split + audit):
                it = items[i]
                w.writerow(
                    [i, "split" if i in split else "audit", it["type"], it["dataset_title"],
                     ";".join(it["files"]), it["column"], _evidence(it), it["question"], major[i] or ""]
                    + [panel[m][i][x] for m in names for x in ("label", "reason")]
                    + ["", ""]
                )  # fmt: skip
        everyone = panel | others
        kappas = {
            f"{a}-{b}": _kappa(everyone[a], everyone[b], ids)
            for a, b in itertools.combinations(everyone, 2)
        }
        print("kappa", kappas)
        print(
            f"majority {len(ids) - len(split)}/{len(ids)}, split {len(split)}, audit {len(audit)} -> {sheet}"
        )
        return

    review = {r["id"]: r for r in csv.DictReader(sheet.open())} if sheet.exists() else {}
    audited = [r for r in review.values() if r["why"] == "audit" and r["user_label"]]
    ref = {i: major[i] or review.get(i, {}).get("user_label") or None for i in ids}
    out: dict = {
        "panel": list(panel),
        "min": args.min,
        "split": len(split),
        "audit": {
            "checked": len(audited),
            "wrong": sum(r["user_label"] != major[r["id"]] for r in audited),
        },
    }
    for kind in sorted({k["kind"] for k in key.values()}):
        kid = [i for i in ids if key[i]["kind"] == kind]
        files: dict[str, list[str]] = {}
        for i in kid:
            if ref[i]:
                files.setdefault(key[i]["slug"], []).append(ref[i])
        out[kind] = {
            "items": len(kid),
            "files": len({key[i]["slug"] for i in kid}),
            "files_with_a_defect": sum(any(x in POSITIVE for x in v) for v in files.values()),
            "majority_only": _precision([major[i] for i in kid if major[i]]),
            "with_user": _precision([ref[i] for i in kid if ref[i]]),
            "conservative": _precision([major[i] or "real" for i in kid]),
        }
    gold = [i for i in ids if ref[i] and ref[i] != "unclear"]
    arms = {"rules": _arm([(key[i]["kind"] in RULE_KINDS, ref[i] in POSITIVE) for i in gold])}
    for m, labs in others.items():
        hit = {i: labs[i]["label"] in POSITIVE for i in gold}
        arms[f"rules+{m}"] = _arm(
            [(key[i]["kind"] in RULE_KINDS and hit[i], ref[i] in POSITIVE) for i in gold]
        )
        arms[f"{m}_all_candidates"] = _arm([(hit[i], ref[i] in POSITIVE) for i in gold])
    out["arms"] = arms
    (d / "scores.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
