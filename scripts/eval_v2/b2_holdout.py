"""B2b (design 25 section 3.2): tasks from the census holdout's labelled defect items. No LLM calls, no re-labelling.

The 7 holdout `placeholder_value` items (data/census-holdout/items_key.jsonl; all 6 labellers and the panel say
`placeholder`; summary: 3 files) are the "defect records". Two more items whose panel/user label in review.csv is
`placeholder` (I049, I051: zeros standing in for missing) are added as sub-arm `B2b-zero`; filter them out if only the 7 are wanted.
The gold treats the labelled value as missing; the question names file, sheet (xlsx/xls) and column. One task per item (template drawn with seed 20261117) from the
templates where naive != gold by > 1% (mean-type statistics often fail this for -999 in 146-ish values; min/count do not).
"""

import json
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from scripts.eval_v2 import b2_tasks  # noqa: E402

SEED = 20261117
H = ROOT / "data/census-holdout"
# item id -> (record dir, file, sheet, header row (0-based), column label, positional index or None, code, sub)
SPECS = {
    "I005": (
        "15751464",
        "WORLD_education_06_26_2025.xls",
        "Sheet1",
        0,
        "integ_upsec",
        None,
        999,
        "B2b",
    ),
    "I028": (
        "15751464",
        "WORLD_education_06_26_2025.xls",
        "Sheet1",
        0,
        "sh_edu_def",
        None,
        999,
        "B2b",
    ),
    "I044": (
        "15751464",
        "WORLD_education_06_26_2025.xls",
        "Sheet1",
        0,
        "integ_lowsec",
        None,
        999,
        "B2b",
    ),
    "I019": (
        "4671187",
        "TGDR400_Genotype_SSR_Spreadsheet_1.csv",
        None,
        0,
        "column_5",
        4,
        -999,
        "B2b",
    ),
    "I026": (
        "4671187",
        "TGDR400_Genotype_SSR_Spreadsheet_1.csv",
        None,
        0,
        "M7a",
        None,
        -999,
        "B2b",
    ),
    "I032": (
        "4671187",
        "TGDR400_Genotype_SSR_Spreadsheet_1.csv",
        None,
        0,
        "PMS3",
        None,
        -999,
        "B2b",
    ),
    "I047": (
        "13710305",
        "Meta_regression_analysis_table.xlsx",
        "table_final",
        1,
        "max_age_kid",
        None,
        99,
        "B2b",
    ),
    "I049": (
        "8116913",
        "Suppl_file_2_phosphoproteomics.xlsx",
        "NO-treatment",
        0,
        "Intensity",
        None,
        0,
        "B2b-zero",
    ),
    "I051": (
        "6941420",
        "META_data.xlsx",
        "Sheet1",
        0,
        "Root phrosphorus standard error",
        None,
        0,
        "B2b-zero",
    ),
}


def read_item(rec_dir: str, fname: str, sheet: str | None, header: int) -> pd.DataFrame:
    p = H / "files" / rec_dir / fname
    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
    else:
        df = pd.read_excel(p, sheet_name=sheet, header=header, dtype=str, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def build(per_item: int = 1) -> list[dict]:
    lic = {}
    for x in (H / "sample.jsonl").read_text().splitlines():
        r = json.loads(x)
        lic[str(r["record_id"])] = (r.get("license"), r.get("doi"))
    reasons: dict[str, list[str]] = {i: [] for i in SPECS}
    for n in ("claude", "gemini", "grok", "qwen"):
        for x in (H / f"labels_{n}.jsonl").read_text().splitlines():
            r = json.loads(x)
            if r["id"] in reasons:
                reasons[r["id"]].append(f"{n}: {r['label']} ({r['reason']})")
    out = []
    for iid, (rec, fname, sheet, hdr, colname, pos, code, sub) in SPECS.items():
        df = read_item(rec, fname, sheet, hdr)
        col = df.columns[pos] if pos is not None else colname
        if col not in df.columns:
            raise KeyError(f"{iid}: column {colname} not found")
        # a duplicated header can map to several columns; the item's own column is the first
        series = df[col] if isinstance(df[col], pd.Series) else df[col].iloc[:, 0]
        df2 = df.copy()
        df2["__c"] = series
        where_col = (
            f"column `{colname}`"
            if pos is None
            else f"column number {pos + 1} (counting from 1; its header "
            f"cell is empty, it is the second allele column of `{df.columns[pos - 1]}`)"
        )
        cand = b2_tasks.make_tasks(df2, fname, "__c", code)
        if per_item and cand:  # one task per item, template drawn with the seed
            cand = [
                random.Random(f"{SEED}-{iid}").choice(sorted(cand, key=lambda c: c["template"]))
            ][:per_item]
        for t in cand:
            q = t["question"].replace("column `__c`", where_col)
            if sheet is not None and fname.lower().endswith((".xls", ".xlsx")):
                q = q.replace(
                    f"In the file `{fname}`,", f"In the file `{fname}`, sheet `{sheet}`,", 1
                )
            license_, doi = lic.get(rec, (None, f"10.5281/zenodo.{rec}"))
            out.append(
                {
                    "task_id": f"b2b-{iid}-{t['template']}",
                    "arm": "B2",
                    "stratum": "natural",
                    "kind": "census_placeholder" if sub == "B2b" else "census_zero_placeholder",
                    "dataset": f"zenodo-{rec}",
                    "question": q,
                    "answer_type": "number",
                    "gold": t["gold"],
                    "naive": t["naive"],
                    "files": [f"data/census-holdout/files/{rec}/{fname}"],
                    "selector": f"sheet:{sheet}" if sheet is not None and fname.lower().endswith((".xls", ".xlsx")) else None,
                    "sub": sub,
                    "template": t["template"],
                    "column": colname,
                    "code": b2_tasks.fmt(code),
                    "n_code_rows": int((b2_tasks.numeric(series) == code).sum()),
                    "n_numeric_rows": int(b2_tasks.numeric(series).notna().sum()),
                    "rel_diff": t["rel_diff"],
                    "record_id": rec,
                    "doi": doi,
                    "license": license_,
                    "doc_source": f"census-holdout item {iid}",
                    "doc_sentence": "; ".join(reasons[iid])
                    if reasons[iid]
                    else "user label `placeholder` (review.csv)",
                    "scope": "named",
                    "item_id": iid,
                }
            )
    return out
