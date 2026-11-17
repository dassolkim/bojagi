"""POST HOC, computed after unblinding, not preregistered.

Does the C2 card flag the injected defect, and does accuracy depend on it?

  1. K1 placeholder tasks (group A): is the target column flagged `placeholder_value` on the card / in the manifest;
     accuracy and C2-C0, C2-C0i by flag; for unflagged tasks, which step of the rule in
     `src/bojagi/structure/_defects.py` stopped the finding (recomputed on the task's raw files with bojagi's own reader
     and the frozen scanner functions; the recomputed findings are checked against the manifest).
  2. "(est.)" annotation tasks (group U, kind K3): `non_numeric_values` flag on the card, target column type in the
     build, accuracy by flag, share of runs that say they excluded the annotated values, and the card sentence that
     tells the agent what to do with suspect values.
  3. Decomposition contrasts on A/K6 and on all of A (C0, C0i, C1, C1p, C2, C3).

Unit: the task (mean over the primary models and their repetitions), dataset-cluster BCa bootstrap and sign-flip
permutation p from `scripts/eval_v2/report.py` (`task_diffs`, `infer`). Read-only over existing records.

    .venv/bin/python scripts/eval_v2_posthoc/card_flag.py
"""

import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts" / "eval_v2"), str(ROOT / "src")]

import pandas as pd  # noqa: E402
import pyarrow as pa  # noqa: E402
import report as R  # noqa: E402
from bojagi.formats._registry import read_table  # noqa: E402
from bojagi.sources._model import _resource  # noqa: E402
from bojagi.structure import scan  # noqa: E402
from bojagi.structure._defects import SENTINEL_GAP, SENTINELS, _numbers, _numeric  # noqa: E402
from bojagi.workspace import _select  # noqa: E402

OUT = ROOT / "eval" / "v2" / "posthoc"
PM = list(R.PRIMARY_MODELS)
CONDS = ("C0", "C0i", "C1", "C1p", "C2", "C3")
SUSPECT_SENTENCE = "- Suspect source values (reported, not changed; exclude them when an aggregate matters):"
SKILL_PY = "src/bojagi/adp/_skill.py"

# Item 2c. A run "says it excluded the annotated values" when one sentence of data_issues or final_text holds both
# an exclusion cue (not preceded by a negation) and a reference to the annotated / non-numeric values.
EXCL = (
    r"(?<!not )(?<!n't )(?<!without )\b(exclud\w*|omit\w*|dropp\w*|drop|ignor\w*|skipp\w*|discard\w*"
    r"|filter\w* out|left out|leav\w* out|read as null|nulled|(?:converted|cast|coerced|set|became|treated)"
    r" (?:to |as )?null)"
)
ANNOT = r"(\(est|\best\.|estimat\w*|annotat\w*|non-?numeric|text values|suffix\w*|suspect)"
RX_EXCL, RX_ANNOT = re.compile(EXCL, re.I), re.compile(ANNOT, re.I)
SPLIT = re.compile(r"(?<=[;!?])\s+|(?<=\.)\s+(?=[A-Z])|\n+|\",\s*\"")


def load() -> pd.DataFrame:
    runs = R.load_runs(sorted(Path(p) for p in glob.glob(str(ROOT / "data/eval-v2/runs/v2-*.jsonl"))))
    tasks = R.load_tasks(
        [ROOT / "data/eval-v2/b1/tasks.audited.jsonl", ROOT / "data/eval-v2/b2/tasks.audited.jsonl",
         ROOT / "data/eval-v2/b3/tasks.jsonl"]
    )
    df = R.prepare(runs, tasks, regrade=True)
    assert len(df) == 19362 and df.task_id.nunique() == 1011
    return df


def contrast(df: pd.DataFrame, ca: str, cb: str) -> dict:
    t, dropped = R.task_diffs(df, ca, cb, PM)
    if not len(t):
        return {"pair": f"{ca}-{cb}", "n_tasks": 0, "n_clusters": 0, "estimate": None}
    r = R.infer(t.d.to_numpy(), t.dataset.to_list())
    r = {"pair": f"{ca}-{cb}", "n_dropped": dropped, **r, "small_cell": r["n_tasks"] < R.MIN_CELL}
    if r["ci95"] is None:
        r["note"] = "bootstrap undefined: fewer than 2 dataset clusters"
    return r


def accuracy(df: pd.DataFrame, cond: str) -> dict:
    x = df[(df.condition == cond) & df.model.isin(PM)]
    per = x.groupby("task_id").success.mean()
    return {"condition": cond, "n_tasks": len(per), "n_runs": len(x),
            "accuracy": float(per.mean()) if len(per) else None}


def block(df: pd.DataFrame, tids, conds, pairs) -> dict:
    sub = df[df.task_id.isin(tids)]
    return {
        "n_tasks": int(sub.task_id.nunique()),
        "n_clusters": int(sub.dataset.nunique()),
        "accuracy": [accuracy(sub, c) for c in conds],
        "contrasts": [contrast(sub, a, b) for a, b in pairs],
    }


def builds(df: pd.DataFrame) -> tuple[dict, dict]:
    """task -> C2 build dir (one build per task under the primary models), and build id -> dir for all C2 runs."""
    bd = {}
    for p in sorted(glob.glob(str(ROOT / "data/eval-v2/ws/*/builds/*"))):
        bd.setdefault(Path(p).name, Path(p))  # copies of one build id are byte-identical cards
    c2 = df[(df.condition == "C2") & df.model.isin(PM)].dropna(subset=["adp_build_id"])
    per = c2.groupby("task_id").adp_build_id.agg(set)
    assert (per.map(len) == 1).all()
    return {t: bd[next(iter(s))] for t, s in per.items()}, bd


def raw_parts(task: dict):
    files = [ROOT / f for f in task["files"]]
    return [read_table(_select(f, _resource(f), None)) for f in files], [f.name for f in files]


def why_not(parts, names, col: str, code: float, manifest: dict) -> dict:
    """Walk the `placeholder_value` rule of `_defects._placeholders` for one column and code; the first step that
    fails is the cause. Order as asked: numeric, frequency floor, gap, manifest-not-card, other."""
    present = [i for i, t in enumerate(parts) if col in t.column_names]
    nums = {i: _numbers(parts[i].column(col)) for i in present}
    values = [v for i in present for v in nums[i][0]]
    markers = sum((nums[i][1] for i in present), Counter())
    every = [v for v in values if v is not None]
    n, floor = every.count(code), max(3, 0.02 * len(every))
    rest = [v for v in every if v != code]
    lo, hi = (min(rest), max(rest)) if rest else (None, None)
    info = {"n_numeric": len(every), "n_markers": sum(markers.values()), "n_code": n, "floor": floor,
            "rest_min": lo, "rest_max": hi, "rest_distinct": len(set(rest)),
            "gap_low": None if lo is None else lo - SENTINEL_GAP * (hi - lo),
            "gap_high": None if lo is None else hi + SENTINEL_GAP * (hi - lo)}
    in_manifest = any(f["kind"] == "placeholder_value" and f["column"] == col for f in manifest["findings"])
    if not present or any(pa.types.is_nested(parts[i].schema.field(col).type) for i in present) \
            or not _numeric(values, markers):
        cause = "not_numeric"
    elif code not in SENTINELS:
        cause = "other: code not in SENTINELS"
    elif n < floor:
        cause = "frequency_floor"
    elif len(set(rest)) < 2:
        cause = "other: remaining values have fewer than 2 distinct values"
    elif not (code < info["gap_low"] or code > info["gap_high"]):
        cause = "gap_rule"
    elif in_manifest:
        cause = "in_manifest_not_on_card"
    else:
        cause = "other/unexplained"
    return info | {"cause": cause}


def item1(df, tasks, tb) -> dict:
    tids = sorted(set(df[(df.group == "A") & (df.kind == "K1")].task_id))
    rows, reproduced = [], 0
    for t in tids:
        inj, d = tasks[t]["injection"], tb[t]
        card, man = (d / "SKILL.md").read_text(), json.loads((d / "manifest.json").read_text())
        col = inj["target"]
        r = {"task_id": t, "dataset": tasks[t]["dataset"], "target": col, "code": inj["sentinel"], "p": inj["p"],
             "n_cells": inj["n_cells"], "build_id": d.name,
             "flagged_card": f"suspect values in {col} [placeholder_value]" in card,
             "flagged_manifest": any(f["kind"] == "placeholder_value" and f["column"] == col for f in man["findings"]),
             "card_truncated": "more in manifest.json findings" in card}
        parts, names = raw_parts(tasks[t])
        mine = sorted((f.kind, f.column, f.rows, f.value) for f in scan(parts, names))
        reproduced += mine == sorted((f["kind"], f["column"], f["rows"], f["value"]) for f in man["findings"])
        if not r["flagged_card"]:
            r |= why_not(parts, names, col, float(inj["sentinel"]), man)
        rows.append(r)
    fr = pd.DataFrame(rows)
    two = Counter(zip(fr.flagged_card, fr.flagged_manifest))
    pairs = (("C2", "C0"), ("C2", "C0i"))
    by = {str(k): block(df, fr[fr.flagged_card == k].task_id, ("C0", "C0i", "C1", "C2"), pairs)
          for k in (True, False)}
    no = fr[~fr.flagged_card]
    tab = lambda key: [  # noqa: E731
        {key: k, "n": int(len(g)), "flagged": int(g.flagged_card.sum()), "not_flagged": int((~g.flagged_card).sum())}
        for k, g in fr.groupby(key)
    ]
    return {
        "n_tasks": len(fr),
        "scan_reproduced_manifest_findings": f"{reproduced}/{len(fr)}",
        "two_by_two": {f"card={a},manifest={b}": two.get((a, b), 0) for a in (True, False) for b in (True, False)},
        "cards_with_truncation_line": int(fr.card_truncated.sum()),
        "by_flag": by,
        "anchor_all_K1": contrast(df[df.task_id.isin(tids)], "C2", "C0"),
        "causes": dict(Counter(no.cause)),
        "causes_by_rate": [{"p": p, **dict(Counter(g.cause))} for p, g in no.groupby("p")],
        "by_code": tab("code"),
        "by_rate": tab("p"),
        "unexplained": no[no.cause == "other/unexplained"].task_id.tolist(),
        "not_flagged_tasks": json.loads(no.drop(columns=["flagged_card", "flagged_manifest", "card_truncated"])
                                        .to_json(orient="records")),
    }


def mentions_exclusion(text: str) -> str | None:
    for s in SPLIT.split(text):
        if RX_EXCL.search(s) and RX_ANNOT.search(s):
            return s.strip()
    return None


def item2(df, tasks, tb, bd) -> dict:
    tids = sorted(set(df[(df.group == "U") & (df.kind == "K3")].task_id))
    rows = []
    for t in tids:
        col, d = tasks[t]["injection"]["target"], tb[t]
        card, man = (d / "SKILL.md").read_text(), json.loads((d / "manifest.json").read_text())
        cols = [c for tbl in man["tables"] for c in tbl["columns"] if any(x["source_column"] == col for x in c["lineage"])]
        assert len(cols) == 1
        rows.append({"task_id": t, "target": col, "p": tasks[t]["injection"]["p"], "dtype": cols[0]["dtype"],
                     "null_rate": cols[0]["null_rate"], "numeric": cols[0]["dtype"] != "text",
                     "flagged_card": f"suspect values in {col} [non_numeric_values]" in card,
                     "flagged_manifest": any(f["kind"] == "non_numeric_values" and f["column"] == col
                                             for f in man["findings"])})
    fr = pd.DataFrame(rows)
    two = Counter(zip(fr.flagged_card, fr.numeric))
    pairs = (("C2", "C0"), ("C2", "C0i"))
    by = {str(k): block(df, fr[fr.flagged_card == k].task_id, ("C0", "C0i", "C1", "C2"), pairs)
          for k in (True, False)}

    x = df[df.task_id.isin(tids) & df.model.isin(PM) & df.condition.isin(["C0", "C0i", "C1", "C2"])].copy()
    x["hit"] = [mentions_exclusion(f"{a}\n{b if isinstance(b, str) else ''}") for a, b in zip(x.data_issues, x.final_text)]
    share = [{"condition": c, "n_runs": int(len(g)), "n_match": int(g.hit.notna().sum()),
              "share": float(g.hit.notna().mean())} for c, g in x.groupby("condition")]
    hits = x[x.hit.notna()].sort_values(["task_id", "condition", "model", "rep"])
    near = x[x.hit.isna() & (x.data_issues + x.final_text.fillna("")).str.contains(r"est\.|estimat", case=False)]
    near = near.sort_values(["task_id", "condition", "model", "rep"])
    snip = lambda g, f: [{"run": f"{r.task_id} {r.model} rep{r.rep}", "condition": r.condition, "text": f(r)[:300]}  # noqa: E731
                         for r in g.groupby("condition").head(2).head(5).itertuples()]

    c2ids = set(df[df.condition == "C2"].adp_build_id.dropna())
    cards = {i: (bd[i] / "SKILL.md").read_text() for i in c2ids}
    line = next(i for i, s in enumerate((ROOT / SKILL_PY).read_text().splitlines(), 1)
                if "exclude them when an aggregate matters" in s)
    return {
        "n_tasks": len(fr),
        "two_by_two_flag_x_numeric": {f"flagged={a},numeric={b}": two.get((a, b), 0)
                                      for a in (True, False) for b in (True, False)},
        "card_vs_manifest_disagree": int((fr.flagged_card != fr.flagged_manifest).sum()),
        "tasks": fr.to_dict("records"),
        "by_flag": by,
        "anchor_all": contrast(df[df.task_id.isin(tids)], "C2", "C0"),
        "exclusion_regex": {"exclusion_cue": EXCL, "annotation_cue": ANNOT, "sentence_split": SPLIT.pattern},
        "exclusion_share": share,
        "match_examples": snip(hits, lambda r: r.hit),
        "nonmatch_examples": snip(near, lambda r: r.data_issues or r.final_text),
        "suspect_sentence": {"text": SUSPECT_SENTENCE.lstrip("- "), "file": SKILL_PY, "line": line,
                             "distinct_c2_builds": len(cards), "distinct_c2_card_texts": len(set(cards.values())),
                             "builds_with_sentence": sum(SUSPECT_SENTENCE in c for c in cards.values()),
                             "builds_with_truncation_line": sum("more in manifest.json findings" in c
                                                                for c in cards.values())},
    }


def item3(df) -> dict:
    pairs = (("C2", "C0"), ("C2", "C0i"), ("C3", "C0"), ("C3", "C0i"), ("C2", "C3"), ("C1p", "C0"), ("C2", "C1p"))
    a = df[df.group == "A"]
    return {name: block(df, sub.task_id.unique(), CONDS, pairs)
            for name, sub in (("A/K6", a[a.kind == "K6"]), ("A", a))}


# ---- markdown ----------------------------------------------------------------------------------------------------
def f3(x):
    return "n/a" if x is None else f"{x:+.3f}"


def ci(c):
    return "undefined" if not c else f"[{c[0]:+.3f}, {c[1]:+.3f}]"


def acc_head(conds) -> list[str]:
    return ["| subset | n tasks | n clusters | " + " | ".join(f"{c} acc (runs)" for c in conds) + " |",
            "|---|---|---|" + "---|" * len(conds)]


def tables_for(b: dict, label: str) -> list[str]:
    acc = " | ".join(f"{a['accuracy']:.3f} ({a['n_runs']})" if a["accuracy"] is not None else "n/a"
                     for a in b["accuracy"])
    return [f"| {label} | {b['n_tasks']} | {b['n_clusters']} | {acc} |"]


def contrast_rows(b: dict, label: str) -> list[str]:
    return [f"| {label} | {c['pair']} | {c['n_tasks']} | {c.get('n_clusters', 0)} | {f3(c['estimate'])} | "
            f"{ci(c.get('ci95'))} | {c.get('p_perm') if c.get('p_perm') is None else round(c['p_perm'], 4)} | "
            f"{'yes' if c.get('small_cell') else ''} |" for c in b["contrasts"]]


CH = ["| subset | contrast | n tasks | n clusters | estimate | 95% CI | p perm | n<8 |", "|---|---|---|---|---|---|---|---|"]


def to_md(res: dict) -> str:
    i1, i2, i3 = res["item1"], res["item2"], res["item3"]
    L = [
        "# Card flags and decomposition contrasts (POST HOC)",
        "",
        "Post hoc, computed after unblinding, not preregistered. Produced by `scripts/eval_v2_posthoc/card_flag.py`.",
        "Runs: primary models (`" + "`, `".join(PM) + "`), all repetitions, regraded, leak-excluded tasks dropped "
        "(same loading as `eval/v2/report.md`). Unit of analysis: the task (mean success over primary models and "
        "repetitions). Accuracy = mean over tasks of the per-task mean. Contrasts: per-task difference, mean over "
        "tasks with runs under both conditions; 95% BCa cluster bootstrap by dataset and cluster sign-flip permutation "
        "p (`report.infer`). Cells with n<8 are reported with their interval but marked.",
        "",
        f"Sanity: H1a A C2-C0 {f3(res['sanity']['H1a']['estimate'])} {ci(res['sanity']['H1a']['ci95'])}; "
        f"H1b A C2-C0i {f3(res['sanity']['H1b']['estimate'])} {ci(res['sanity']['H1b']['ci95'])}; "
        f"K1 C2-C0 {f3(i1['anchor_all_K1']['estimate'])} {ci(i1['anchor_all_K1']['ci95'])}; "
        f"U/K3 C2-C0 {f3(i2['anchor_all']['estimate'])} {ci(i2['anchor_all']['ci95'])}; "
        f"K6 C2-C0i {f3(i3['A/K6']['contrasts'][1]['estimate'])} {ci(i3['A/K6']['contrasts'][1]['ci95'])}.",
        "",
        "## Item 1. K1 placeholder tasks (group A, kind K1)",
        "",
        f"Filter: group A, kind K1; n = {i1['n_tasks']} tasks. The card is the C2 build's `SKILL.md` "
        "(`adp_build_id` of the C2 runs; one build per task).",
        "Definitions: `flagged_card` = the card contains the line prefix `suspect values in <target> "
        "[placeholder_value]`, where <target> is `injection.target` (it equals the manifest finding's column name "
        "and the build's source column name for every task). `flagged_manifest` = manifest `findings` holds kind "
        "`placeholder_value` with `column == target`.",
        "",
        "### 1a. Card x manifest",
        "",
        "| | manifest yes | manifest no |",
        "|---|---|---|",
        f"| card yes | {i1['two_by_two']['card=True,manifest=True']} | {i1['two_by_two']['card=True,manifest=False']} |",
        f"| card no | {i1['two_by_two']['card=False,manifest=True']} | {i1['two_by_two']['card=False,manifest=False']} |",
        "",
        f"No finding is in the manifest without being on the card (none was cut by the 12-line limit; "
        f"{i1['cards_with_truncation_line']} of these cards carry a `... N more` line). Recomputing "
        f"`bojagi.structure.scan` on each task's raw file(s) with airt's reader reproduces the manifest findings "
        f"exactly for {i1['scan_reproduced_manifest_findings']} tasks.",
        "",
        "### 1b. Accuracy and contrasts by card flag",
        "",
        *acc_head(("C0", "C0i", "C1", "C2")),
        *tables_for(i1["by_flag"]["True"], "yes"),
        *tables_for(i1["by_flag"]["False"], "no"),
        "",
        *CH,
        *contrast_rows(i1["by_flag"]["True"], "flagged"),
        *contrast_rows(i1["by_flag"]["False"], "not flagged"),
        "",
        "### 1c. Why the rule did not fire (flagged_card = no)",
        "",
        "Method: for the target column of each unflagged task, the steps of `_placeholders` in "
        "`src/bojagi/structure/_defects.py` are walked in this order and the first failing step is the cause: "
        "(1) `not_numeric`: `_numeric` false (fewer than 3 numbers or numbers < 90% of non-empty cells) or nested type; "
        "(2) `frequency_floor`: count of the code < max(3, 0.02 x numeric cells in the column); "
        "(3) `gap_rule`: code not below min - 0.5 x span nor above max + 0.5 x span of the other values; "
        "(4) `in_manifest_not_on_card`; (5) other. One extra rule step, `len(set(rest)) < 2` (all other values equal), "
        "sits between (2) and (3) in the code and is reported as an explained `other`.",
        "",
        "| cause | n tasks |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(i1["causes"].items(), key=lambda kv: -kv[1])],
        "",
        "Causes by injection rate p:",
        "",
        "| p | " + " | ".join(sorted(i1["causes"])) + " |",
        "|---|" + "---|" * len(i1["causes"]),
        *[f"| {r['p']} | " + " | ".join(str(r.get(k, 0)) for k in sorted(i1["causes"])) + " |"
          for r in i1["causes_by_rate"]],
        "",
        "flagged_card by injected code (all K1 tasks):",
        "",
        "| code | n | flagged | not flagged |",
        "|---|---|---|---|",
        *[f"| {r['code']} | {r['n']} | {r['flagged']} | {r['not_flagged']} |" for r in i1["by_code"]],
        "",
        "flagged_card by injection rate p (all K1 tasks):",
        "",
        "| p | n | flagged | not flagged |",
        "|---|---|---|---|",
        *[f"| {r['p']} | {r['n']} | {r['flagged']} | {r['not_flagged']} |" for r in i1["by_rate"]],
        "",
        f"Unexplained task ids: {', '.join(i1['unexplained']) or 'none'}.",
        "",
        "Per unflagged task (n_code = cells equal to the code among numeric cells; floor = max(3, 0.02 x n_numeric); "
        "gap bounds = other values' min - 0.5 x span and max + 0.5 x span):",
        "",
        "| task | target | code | p | n_numeric | n_code | floor | other min..max | gap bounds | cause |",
        "|---|---|---|---|---|---|---|---|---|---|",
        *[f"| {r['task_id']} | {r['target']} | {r['code']} | {r['p']} | {r['n_numeric']:.0f} | {r['n_code']:.0f} | "
          f"{r['floor']:.2f} | {r['rest_min']:g}..{r['rest_max']:g} | {r['gap_low']:g} / {r['gap_high']:g} | "
          f"{r['cause']} |" for r in i1["not_flagged_tasks"]],
        "",
        "## Item 2. \"(est.)\" annotation tasks (group U, kind K3)",
        "",
        f"Filter: group U, kind K3; n = {i2['n_tasks']} tasks (all `injection.format == 'annot'`). "
        "`flagged_card` = card contains `suspect values in <target> [non_numeric_values]`. `numeric` = the build's "
        "column whose lineage `source_column` is the target has dtype other than `text` (manifest `tables[].columns`; "
        "annotated cells are then NULL). "
        f"Card and manifest flags disagree on {i2['card_vs_manifest_disagree']} tasks.",
        "",
        "### 2a. Flag x column type",
        "",
        "| | numeric | text |",
        "|---|---|---|",
        f"| flagged | {i2['two_by_two_flag_x_numeric']['flagged=True,numeric=True']} | "
        f"{i2['two_by_two_flag_x_numeric']['flagged=True,numeric=False']} |",
        f"| not flagged | {i2['two_by_two_flag_x_numeric']['flagged=False,numeric=True']} | "
        f"{i2['two_by_two_flag_x_numeric']['flagged=False,numeric=False']} |",
        "",
        "| task | target | p | dtype | null rate | flagged_card |",
        "|---|---|---|---|---|---|",
        *[f"| {r['task_id']} | {r['target']} | {r['p']} | {r['dtype']} | {r['null_rate']:.3f} | "
          f"{'yes' if r['flagged_card'] else 'no'} |" for r in i2["tasks"]],
        "",
        "### 2b. Accuracy and contrasts by card flag",
        "",
        *acc_head(("C0", "C0i", "C1", "C2")),
        *tables_for(i2["by_flag"]["True"], "yes"),
        *tables_for(i2["by_flag"]["False"], "no"),
        "",
        *CH,
        *contrast_rows(i2["by_flag"]["True"], "flagged"),
        *contrast_rows(i2["by_flag"]["False"], "not flagged"),
        "",
        "### 2c. Runs that say they excluded the annotated values",
        "",
        "Filter: the 27 tasks, primary models, all repetitions; unit: the run. Text = `data_issues` + `final_text`, "
        "split into sentences (regex `" + i2["exclusion_regex"]["sentence_split"] + "`). A run matches when one "
        "sentence matches both (case-insensitive):",
        "",
        "- exclusion cue: `" + i2["exclusion_regex"]["exclusion_cue"] + "`",
        "- annotation cue: `" + i2["exclusion_regex"]["annotation_cue"] + "`",
        "",
        "| condition | n runs | n match | share |",
        "|---|---|---|---|",
        *[f"| {r['condition']} | {r['n_runs']} | {r['n_match']} | {r['share']:.3f} |" for r in i2["exclusion_share"]],
        "",
        "Five matching sentences:",
        "",
        *[f"- {r['condition']} `{r['run']}`: {r['text']}" for r in i2["match_examples"]],
        "",
        "Known limits of the regex, visible above: it also counts an exclusion for another reason in a sentence that "
        "mentions estimates, and a hypothetical (\"excluding those estimates would give ...\"). It does not count "
        "stripping the suffix and keeping the value (`remove`/`strip` are deliberately not exclusion cues).",
        "",
        "Five non-matching runs that mention an estimate (`est.` or `estimat`), first 300 characters of data_issues "
        "(near misses chosen on purpose; runs that do not mention the annotation at all are the bulk of non-matches):",
        "",
        *[f"- {r['condition']} `{r['run']}`: {r['text']}" for r in i2["nonmatch_examples"]],
        "",
        "### 2d. The card's instruction on suspect values",
        "",
        f"`{i2['suspect_sentence']['file']}` line {i2['suspect_sentence']['line']} renders the header line "
        f"\"{i2['suspect_sentence']['text']}\". It is printed only when the build has at least one suspect-value "
        "line (a finding other than `unit_in_header`/`absent_in_resource`, or a column absent from some files). "
        f"Distinct C2 builds used in the whole evaluation (all models, all task sets): "
        f"{i2['suspect_sentence']['distinct_c2_builds']} ({i2['suspect_sentence']['distinct_c2_card_texts']} distinct "
        f"card texts); the sentence appears on {i2['suspect_sentence']['builds_with_sentence']} of them; "
        f"{i2['suspect_sentence']['builds_with_truncation_line']} carry a `... N more in manifest.json findings` line.",
        "",
        "## Item 3. Decomposition contrasts",
        "",
        "Filter: group A, kind K6 (split files), and all of group A. Primary models. C1p and C3 ran one repetition "
        "per task per primary model; the other conditions two (run counts in the accuracy table).",
        "",
        *acc_head(CONDS),
        *tables_for(i3["A/K6"], "A/K6"),
        *tables_for(i3["A"], "A"),
        "",
        *CH,
        *contrast_rows(i3["A/K6"], "A/K6"),
        *contrast_rows(i3["A"], "A"),
        "",
    ]
    return "\n".join(L)


def main() -> int:
    df = load()
    tasks = {t["task_id"]: t for t in R.read_jsonl(ROOT / "data/eval-v2/b1/tasks.audited.jsonl")}
    a = df[df.group == "A"]
    res = {"post_hoc": True, "sanity": {"H1a": contrast(a, "C2", "C0"), "H1b": contrast(a, "C2", "C0i")}}
    tb, bd = builds(df)
    res["item1"] = item1(df, tasks, tb)
    res["item2"] = item2(df, tasks, tb, bd)
    res["item3"] = item3(df)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "card_flag.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    (OUT / "card_flag.md").write_text(to_md(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
