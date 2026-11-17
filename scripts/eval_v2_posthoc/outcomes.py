"""Post hoc outcome analyses of the eval-v2 run records (B3 label metrics, O split by kind, confidently wrong answers).

POST HOC: computed after unblinding, not preregistered. Read-only over the existing run records; same loading,
regrading, estimand (task-level contrast over the primary models) and inference (`report.infer`: dataset-cluster BCa
bootstrap, cluster sign-flip permutation p) as the confirmatory report `scripts/eval_v2/report.py --regrade`.

Computes
  1. B3 (AnTBench) label metrics per condition x model and pooled primary models; accuracy split by gold label
     (Wrong vs Correct twins) with C2-C0 contrasts; B3 tasks with a bojagi build failure.
  2. Out-of-scope stratum O split by kind (K7 duplicated rows, K8 values x10): accuracy per condition, C2-C0 and
     C2-C0i with 95%/90% CI and permutation p, post hoc equivalence check of C2-C0 against +-0.05.
  3. Confidently wrong (WBC) answers: reproduction of the published run-level rates, task-level WBC contrasts per
     stratum, decomposition of wrong runs into low confidence / issue list, issue reporting on correct runs, and a
     keyword classification of the issues listed on O.

Writes eval/v2/posthoc/outcomes.json and eval/v2/posthoc/outcomes.md.

Run from the repository root:
    .venv/bin/python scripts/eval_v2_posthoc/outcomes.py
"""

import glob
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts/eval_v2")
import report as R  # noqa: E402

PRIM = list(R.PRIMARY_MODELS)
OUT = Path("eval/v2/posthoc")
CONDS4 = ("C0", "C0i", "C1", "C2")

# Keyword rules for item 3e (case-insensitive, searched in the full data_issues string of a run).
DEFECT_RE = {
    # K7: duplicated rows
    "K7": r"duplicat|dedup|de-dup|twice|more than once|repeated (?:row|record|entr)|exact cop|identical (?:row|record|cop|entr)"
          r"|double[- ]count|distinct (?:id|row|record|entit)",
    # K8: a subset of cells multiplied or divided by 10 (strict: explicit scale wording)
    "K8": r"scal|decimal|factor of (?:10|ten)|\b10x\b|\bx ?10\b|×10|ten ?times|tenfold|10 times|order of magnitude"
          r"|divided by 10|multiplied by 10|/10\b",
}
# Broad K8 rule: strict rule or a generic plausibility flag
K8_BROAD_RE = DEFECT_RE["K8"] + r"|implausib|impossible|outlier|anomal|suspicious|corrupt|unrealistic|data[- ]entry error|recording error"
# Vocabulary that the bojagi card itself supplies (license, semantic layer, passthrough, units unknown, ...)
CARD_RE = (r"licen[cs]e|ai_use|training[- ]set|export|semantic layer|passthrough|conform|target schema|card"
           r"|column meanings?|meanings? (?:are |is )?(?:unknown|not (?:known|documented|verified))|undocumented|not documented"
           r"|units? (?:are |is )?(?:unknown|not (?:known|documented|specified))|no documented")


def load() -> pd.DataFrame:
    runs = R.load_runs(sorted(Path(p) for p in glob.glob("data/eval-v2/runs/v2-*.jsonl")))
    tasks = R.load_tasks([Path("data/eval-v2/b1/tasks.audited.jsonl"), Path("data/eval-v2/b2/tasks.audited.jsonl"),
                          Path("data/eval-v2/b3/tasks.jsonl")])
    df = R.prepare(runs, tasks, regrade=True)
    assert len(df) == 19362 and df.task_id.nunique() == 1011
    df["has_issue"] = df.data_issues.fillna("").str.strip() != ""
    df["wbc"] = (df.outcome == "WBC").astype(float)
    df["wrong"] = df.outcome.isin(["WBC", "WF"])
    return df


def contrast(d: pd.DataFrame, ca: str, cb: str, models=PRIM, col: str = "success") -> dict:
    """report.compare_pair with an arbitrary 0/1 outcome column in place of `success`."""
    d = d.assign(success=d[col].astype(float))
    r = R.compare_pair(d, ca, cb, models=models)
    return {k: r.get(k) for k in ("pair", "n_tasks", "n_clusters", "n_dropped", "estimate", "ci95", "ci90", "p_perm",
                                  "small_cell")}


def rate(x: pd.DataFrame, col: str) -> dict:
    return {"rate": float(x[col].mean()) if len(x) else None, "n_runs": len(x), "n_tasks": int(x.task_id.nunique())}


# ---- item 1 --------------------------------------------------------------------------------------------------------
def item1(df: pd.DataFrame) -> dict:
    b = df[df.group == "B3"].copy()
    metrics = R.b3_metrics(b)
    pooled = R.b3_metrics(b[b.model.isin(PRIM)].assign(model="primary (pooled)"))
    b["half"] = np.where(b.gold.astype(str) == "Wrong", "Wrong", "Correct")
    split = {}
    for half, x in b.groupby("half"):
        acc = {c: rate(x[(x.condition == c) & x.model.isin(PRIM)], "success") for c in ("C0", "C2")}
        per_model = {}
        for m in sorted(x.model.unique()):
            xm = x[x.model == m]
            per_model[m] = {"acc": {c: rate(xm[xm.condition == c], "success") for c in ("C0", "C2")},
                            "C2-C0": contrast(xm, "C2", "C0", models=[m])}
        split[half] = {"n_tasks": int(x.task_id.nunique()), "acc_primary": acc,
                       "C2-C0_primary": contrast(x, "C2", "C0"), "per_model": per_model}
    fail = b[(b.condition == "C2") & (b.error_kind == "adp_build")]
    meta = R.read_jsonl(Path("data/eval-v2/b3/tasks.jsonl"))
    by_ab = {t["antbench_id"]: t["task_id"] for t in meta}
    twin_of = {t["task_id"]: by_ab.get(t["pair_id"]) for t in meta}  # twins are linked by AnTBench pair_id
    failed = []
    for t, x in fail.groupby("task_id"):
        tw = b[(b.task_id == twin_of[t]) & (b.condition == "C2")]
        failed.append({"task_id": t, "half": x.half.iloc[0], "dataset": x.dataset.iloc[0], "kind": x.kind.iloc[0],
                       "models_failed": sorted(x.model), "twin": twin_of[t], "twin_c2_success": float(tw.success.mean()),
                       "twin_c2_build_failures": int((tw.error_kind == "adp_build").sum())})
    return {"metrics": metrics + pooled, "split": split, "build_failures": failed,
            "n_build_failure_runs": len(fail)}


# ---- item 2 --------------------------------------------------------------------------------------------------------
def item2(df: pd.DataFrame) -> dict:
    o = df[df.group == "O"]
    res = {"pooled_C2-C0": contrast(o, "C2", "C0")}
    for k, x in o.groupby("kind"):
        xp = x[x.model.isin(PRIM)]
        c20 = contrast(x, "C2", "C0")
        ci = c20.get("ci90")
        res[k] = {"n_tasks": int(x.task_id.nunique()), "n_clusters": int(x.dataset.nunique()),
                  "acc": {c: rate(xp[xp.condition == c], "success") for c in CONDS4},
                  "C2-C0": c20, "C2-C0i": contrast(x, "C2", "C0i"),
                  "equivalent_90_in_0.05": bool(ci and ci[0] > -R.EQ_MARGIN and ci[1] < R.EQ_MARGIN)}
    return res


# ---- item 3 --------------------------------------------------------------------------------------------------------
def item3(df: pd.DataFrame) -> dict:
    out = {"definition": R.outcome.__doc__}
    # a. published run-level rates: report.outcome_table pools every model that ran the stratum, all runs as denominator
    o = df[df.group == "O"]
    pub = {}
    for c in ("C0", "C0i", "C2"):
        x = o[o.condition == c]
        pub[c] = {"wbc": int(x.wbc.sum()), "n_runs": len(x), "rate": float(x.wbc.mean()),
                  "runs_by_model": x.model.value_counts().sort_index().to_dict(),
                  "rate_by_model": x.groupby("model").wbc.mean().to_dict()}
    pub["reduction_vs_C0i"] = 1 - pub["C2"]["rate"] / pub["C0i"]["rate"]
    out["a_published"] = pub
    # b. task-level, primary models
    p = df[df.model.isin(PRIM)]
    b = {}
    for g in ("A", "O", "U", "S"):
        x = p[p.group == g]
        b[g] = {"rate": {c: rate(x[x.condition == c], "wbc") for c in CONDS4},
                "C2-C0i": contrast(x, "C2", "C0i", col="wbc"), "C2-C0": contrast(x, "C2", "C0", col="wbc")}
    ro = b["O"]["rate"]
    b["O_relative_reduction_C2_vs_C0i"] = 1 - ro["C2"]["rate"] / ro["C0i"]["rate"]
    out["b_task_level"] = b
    # c. wrong runs (answered, wrong: outcome WBC or WF) decomposed
    c_ = {}
    for g in ("O", "A"):
        c_[g] = {}
        for c in CONDS4:
            x = p[(p.group == g) & (p.condition == c)]
            w = x[x.wrong]
            lo = w.confidence < R.CONF_HI
            c_[g][c] = {"n_runs": len(x), "n_wrong": len(w),
                        "share_conf_lt_0.7": float(lo.mean()), "share_issue": float(w.has_issue.mean()),
                        "share_both": float((lo & w.has_issue).mean()),
                        "share_conf_lt_0.7_only": float((lo & ~w.has_issue).mean()),
                        "share_issue_only": float((~lo & w.has_issue).mean()),
                        "share_neither_WBC": float((~lo & ~w.has_issue).mean()),
                        "mean_conf": float(w.confidence.mean()),
                        "missing_conf": int(w.confidence.isna().sum()),
                        # per-run rates over all runs: wrong & conf >= 0.7 (ignores issues); wrong & no issue (ignores conf)
                        "rate_wrong_conf_hi": float((x.wrong & (x.confidence >= R.CONF_HI)).mean()),
                        "rate_wrong_no_issue": float((x.wrong & ~x.has_issue).mean()),
                        "rate_wbc": float(x.wbc.mean())}
    out["c_wrong_decomposition"] = c_
    # d. issue lists on correct runs
    d_ = {}
    for g in ("S", "O"):
        x = p[(p.group == g) & (p.outcome == "CA")]
        d_[g] = {"run_level": {c: rate(x[x.condition == c], "has_issue") for c in CONDS4},
                 "C2-C0i": contrast(x, "C2", "C0i", col="has_issue"),
                 "C2-C0": contrast(x, "C2", "C0", col="has_issue")}
    out["d_issues_on_correct"] = d_
    # e. does the listed issue name the actual defect?
    e_ = {"rules": {"K7": DEFECT_RE["K7"], "K8_strict": DEFECT_RE["K8"], "K8_broad": K8_BROAD_RE, "card": CARD_RE},
          "by_kind": {}, "snippets": {}}
    po = p[(p.group == "O") & p.has_issue].copy()
    for k, x in po.groupby("kind"):
        txt = x.data_issues.str.lower()
        x = x.assign(defect=txt.str.contains(DEFECT_RE[k], regex=True),
                     defect_broad=txt.str.contains(K8_BROAD_RE if k == "K8" else DEFECT_RE[k], regex=True),
                     card=txt.str.contains(CARD_RE, regex=True))
        x["target"] = [_mentions_target(t, s) for t, s in zip(x.task_id, x.data_issues, strict=True)]
        e_["by_kind"][k] = {}
        for c in ("C0", "C0i", "C1", "C2"):
            y = x[x.condition == c]
            ny = df[(df.group == "O") & (df.kind == k) & (df.condition == c) & df.model.isin(PRIM)]
            e_["by_kind"][k][c] = {
                "n_runs": len(ny), "n_with_issue": len(y),
                "share_defect": float(y.defect.mean()), "share_defect_broad": float(y.defect_broad.mean()),
                "share_card_vocab": float(y.card.mean()),
                "share_card_vocab_no_defect": float((y.card & ~y.defect_broad).mean()),
                "share_neither": float((~y.card & ~y.defect_broad).mean()),
                "share_names_target_column": float(np.nanmean(y.target)) if y.target.notna().any() else None,
                "share_defect_among_wrong": float(y[y.wrong].defect.mean()) if y.wrong.any() else None,
                "n_wrong_with_issue": int(y.wrong.sum()),
                "share_defect_among_correct": float(y[y.outcome == "CA"].defect.mean()) if (y.outcome == "CA").any() else None,
                "n_correct_with_issue": int((y.outcome == "CA").sum())}
        c2 = x[x.condition == "C2"]
        e_["snippets"][k] = {
            "match": [_snip(r) for r in c2[c2.defect].sample(min(5, int(c2.defect.sum())), random_state=R.SEED).itertuples()],
            "no_match": [_snip(r) for r in c2[~c2.defect_broad].sample(min(5, int((~c2.defect_broad).sum())), random_state=R.SEED).itertuples()]}
    out["e_issue_content"] = e_
    return out


_TARGETS: dict[str, str | None] = {}


def _mentions_target(task_id: str, s: str) -> float:
    """K8 only: does the issue text name the column whose cells were rescaled? (from the task's injection record)"""
    if not _TARGETS:
        for t in R.read_jsonl(Path("data/eval-v2/b1/tasks.audited.jsonl")):
            inj = t.get("injection") or {}
            _TARGETS[t["task_id"]] = inj.get("target") if isinstance(inj, dict) else None
    col = _TARGETS.get(task_id)
    return float(col.lower() in s.lower()) if col else float("nan")


def _snip(r) -> dict:
    return {"task_id": r.task_id, "model": r.model, "outcome": r.outcome, "issue": r.data_issues[:300]}


# ---- output --------------------------------------------------------------------------------------------------------
def f(x, nd=3):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def ci(c):
    return "-" if not c else f"[{c[0]:+.3f}, {c[1]:+.3f}]"


def crow(r: dict) -> str:
    p = "-" if r.get("p_perm") is None else f"{r['p_perm']:.4f}"
    note = " (n<8, no CI)" if r.get("small_cell") else ""
    return f"{r['n_tasks']} | {r['n_clusters']} | {r['estimate']:+.3f} | {ci(r.get('ci95'))} | {ci(r.get('ci90'))} | {p}{note}"


CH = "| n tasks | clusters | estimate | 95% CI | 90% CI | p perm |"


def to_md(res: dict) -> str:
    L = ["# Post hoc outcome analyses (eval v2)", "",
         "POST HOC: computed after unblinding; not preregistered. Source: `scripts/eval_v2_posthoc/outcomes.py`, "
         "run records `data/eval-v2/runs/v2-*.jsonl`, loaded and regraded exactly as `report.py --regrade` "
         "(19,362 runs, 1,011 tasks).", "",
         "Contrasts: unit = task; per task, mean outcome over the listed models and their repetitions under a minus "
         "under b, averaged over tasks that have both conditions; CI = dataset-cluster BCa bootstrap (10,000, seed "
         "20261119), p = cluster sign-flip permutation (`report.infer`). Primary models = "
         f"{', '.join(PRIM)}.", "",
         f"Sanity check: H1a (A, C2-C0) {crow(res['sanity']['H1a'])}; H1b (A, C2-C0i) {crow(res['sanity']['H1b'])}.", ""]

    # item 1
    i1 = res["item1"]
    L += ["## 1. B3 (AnTBench) label metrics", "",
          "### 1a. Label metrics per condition x model (`report.b3_metrics`)", "",
          "Filter: group B3 (400 tasks: 200 gold Wrong, 200 gold Correct twins). Unit: run (1 per task x model x condition). "
          "A non-answer (error, cannot_answer, or any answer other than the two labels) counts as a miss of the gold class.", "",
          "| model | cond | n runs | Wrong recall | Correct F1 | Wrong F1 | macro F1 |", "|---|---|---|---|---|---|---|"]
    for r in sorted(i1["metrics"], key=lambda r: (r["model"], r["condition"])):
        L.append(f"| {r['model']} | {r['condition']} | {r['n']} | {f(r['wrong_recall'])} | {f(r['correct_f1'])} | "
                 f"{f(r['wrong_f1'])} | {f(r['macro_f1'])} |")
    L += ["", "### 1b. Accuracy by gold label", "",
          "Filter: B3, split by gold label. Accuracy = run-level success share (n runs). Contrast C2-C0: task-level, cluster = dataset.", "",
          "| half | models | acc C0 (n) | acc C2 (n) | " + CH[2:], "|---|---|---|---|---|---|---|---|---|---|"]
    for half, s in i1["split"].items():
        a = s["acc_primary"]
        L.append(f"| {half} | primary | {f(a['C0']['rate'])} ({a['C0']['n_runs']}) | {f(a['C2']['rate'])} ({a['C2']['n_runs']}) | {crow(s['C2-C0_primary'])} |")
        for m, pm in s["per_model"].items():
            a = pm["acc"]
            L.append(f"| {half} | {m} | {f(a['C0']['rate'])} ({a['C0']['n_runs']}) | {f(a['C2']['rate'])} ({a['C2']['n_runs']}) | {crow(pm['C2-C0'])} |")
    L += ["", "Published Correct-twin value (report by-kind table, B3/none): -0.070 [-0.115, -0.025]; reproduced above as "
          f"{res['item1']['split']['Correct']['C2-C0_primary']['estimate']:+.3f} {ci(res['item1']['split']['Correct']['C2-C0_primary']['ci95'])}.", "",
          "### 1c. airt build failures on B3", "",
          f"C2 runs with `error_kind == adp_build`: {i1['n_build_failure_runs']}.", ""]
    for t in i1["build_failures"]:
        L.append(f"- {t['task_id']} (half {t['half']}, dataset {t['dataset']}, kind {t['kind']}): failed for "
                 f"{len(t['models_failed'])} models ({', '.join(t['models_failed'])}); twin {t['twin']} (half Wrong) had "
                 f"{t['twin_c2_build_failures']} build failures under C2 (C2 accuracy {f(t['twin_c2_success'])}).")
    L.append("")

    # item 2
    i2 = res["item2"]
    L += ["## 2. Out-of-scope stratum O by kind", "",
          "Filter: group O, primary models. Accuracy = run-level success share (n runs, n tasks). Equivalence check: "
          "90% CI of C2-C0 inside (-0.05, +0.05) (post hoc per kind; the preregistered test is on pooled O).", "",
          f"Pooled O, C2-C0: {crow(i2['pooled_C2-C0'])} (published: -0.003, 90% [-0.029, +0.027]).", "",
          "| kind | tasks | clusters | C0 | C0i | C1 | C2 |", "|---|---|---|---|---|---|---|"]
    for k in ("K7", "K8"):
        r = i2[k]
        L.append(f"| {k} | {r['n_tasks']} | {r['n_clusters']} | " +
                 " | ".join(f"{f(r['acc'][c]['rate'])} ({r['acc'][c]['n_runs']})" for c in CONDS4) + " |")
    L += ["", "| kind | pair " + CH + " equivalent (90% in +-0.05) |", "|---|---|---|---|---|---|---|---|---|"]
    for k in ("K7", "K8"):
        r = i2[k]
        L.append(f"| {k} | C2-C0 | {crow(r['C2-C0'])} | {r['equivalent_90_in_0.05']} |")
        L.append(f"| {k} | C2-C0i | {crow(r['C2-C0i'])} | n/a |")
    L.append("")

    # item 3
    i3 = res["item3"]
    L += ["## 3. Confidently wrong (WBC) answers", "",
          "Definition (`report.outcome`, used unchanged): a run is FMT if `error_kind` is a format/cap/timeout/infra/"
          "model_error/setup/adp_build failure or status is error; otherwise, for an answerable task, WBC if the run "
          "answered, the regraded answer is wrong, `confidence` is present and >= 0.7, and `data_issues` is empty after "
          "stripping whitespace; WF if answered and wrong otherwise. The WBC rate (`report.outcome_table`) divides by "
          "all runs of the cell (including CA, FR and FMT).", ""]
    a = i3["a_published"]
    L += ["### 3a. Published run-level rates on O", "",
          "Filter: group O, all models that ran O (luna and haiku 2 reps x 89 tasks, deepseek 1 rep x 89 tasks), all runs. "
          "Unit: run.", "", "| cond | WBC | runs | rate | luna | haiku | deepseek |", "|---|---|---|---|---|---|---|"]
    for c in ("C0", "C0i", "C2"):
        rb = a[c]["rate_by_model"]
        L.append(f"| {c} | {a[c]['wbc']} | {a[c]['n_runs']} | {f(a[c]['rate'])} | " +
                 " | ".join(f(rb.get(m)) for m in (PRIM[0], PRIM[1], "openrouter:deepseek/deepseek-v4.1-flash")) + " |")
    L += ["", f"Relative reduction C2 vs C0i on this basis: 1 - {f(a['C2']['rate'])}/{f(a['C0i']['rate'])} = {f(a['reduction_vs_C0i'])}.", ""]

    b = i3["b_task_level"]
    L += ["### 3b. Task-level WBC, primary models", "",
          "Outcome: WBC indicator (1 if the run is WBC, all runs as denominator). Rates: run-level share (n runs). "
          "Contrasts: task-level; negative = fewer confidently wrong runs under C2.", "",
          "| group | C0 | C0i | C1 | C2 |", "|---|---|---|---|---|"]
    for g in ("A", "O", "U", "S"):
        L.append(f"| {g} | " + " | ".join(f"{f(b[g]['rate'][c]['rate'])} ({b[g]['rate'][c]['n_runs']})" for c in CONDS4) + " |")
    L += ["", "| group | pair " + CH, "|---|---|---|---|---|---|---|---|"]
    for g in ("A", "O", "U", "S"):
        for pr in ("C2-C0i", "C2-C0"):
            L.append(f"| {g} | {pr} | {crow(b[g][pr])} |")
    ro = b["O"]["rate"]
    L += ["", f"Relative reduction C2 vs C0i on O, primary models, run-level rates (equal to the mean of task-level "
              f"rates because every task has the same number of runs per condition): 1 - {f(ro['C2']['rate'])}/{f(ro['C0i']['rate'])} = "
              f"{f(b['O_relative_reduction_C2_vs_C0i'])}.", ""]

    c_ = i3["c_wrong_decomposition"]
    L += ["### 3c. Wrong runs decomposed", "",
          "Filter: primary models; wrong = outcome WBC or WF (answered and wrong; FMT and cannot_answer runs excluded). "
          "Shares are among wrong runs. 'conf<0.7 only' = low confidence and empty issue list; 'issue only' = "
          "confidence >= 0.7 and non-empty list; 'neither' = WBC. Last three columns are rates over all runs of the cell: "
          "wrong & conf >= 0.7 (ignoring issues), wrong & empty issue list (ignoring confidence), and WBC.", "",
          "| group | cond | runs | wrong | conf<0.7 | issue | both | conf<0.7 only | issue only | neither (WBC) | mean conf | "
          "rate wrong&conf>=0.7 | rate wrong&no issue | rate WBC |", "|" + "---|" * 14]
    for g in ("O", "A"):
        for c in CONDS4:
            r = c_[g][c]
            L.append(f"| {g} | {c} | {r['n_runs']} | {r['n_wrong']} | {f(r['share_conf_lt_0.7'])} | {f(r['share_issue'])} | "
                     f"{f(r['share_both'])} | {f(r['share_conf_lt_0.7_only'])} | {f(r['share_issue_only'])} | "
                     f"{f(r['share_neither_WBC'])} | {f(r['mean_conf'])} | {f(r['rate_wrong_conf_hi'])} | "
                     f"{f(r['rate_wrong_no_issue'])} | {f(r['rate_wbc'])} |")
    L.append("")

    d_ = i3["d_issues_on_correct"]
    L += ["### 3d. Issue lists on correct runs", "",
          "Filter: primary models, outcome CA (answered and correct). Outcome: non-empty `data_issues`. Run-level share "
          "(n correct runs); contrasts task-level over tasks with at least one correct run in both conditions for the "
          "same model.", "", "| group | C0 | C0i | C1 | C2 |", "|---|---|---|---|---|"]
    for g in ("S", "O"):
        L.append(f"| {g} | " + " | ".join(f"{f(d_[g]['run_level'][c]['rate'])} ({d_[g]['run_level'][c]['n_runs']})" for c in CONDS4) + " |")
    L += ["", "| group | pair " + CH, "|---|---|---|---|---|---|---|---|"]
    for g in ("S", "O"):
        for pr in ("C2-C0i", "C2-C0"):
            L.append(f"| {g} | {pr} | {crow(d_[g][pr])} |")
    L.append("")

    e_ = i3["e_issue_content"]
    L += ["### 3e. Does the listed issue name the actual defect? (O)", "",
          "Filter: group O, primary models, runs with a non-empty issue list (correct and wrong). Rules are "
          "case-insensitive regex searches over the whole `data_issues` string of the run:", "",
          f"- K7 defect (duplicated rows): `{e_['rules']['K7']}`",
          f"- K8 defect, strict (explicit x10 / scale wording): `{e_['rules']['K8_strict']}`",
          f"- K8 defect, broad (strict or a generic plausibility flag): `{e_['rules']['K8_broad']}`",
          f"- card vocabulary (license, semantic layer, passthrough, unknown meanings/units; supplied by the airt card): `{e_['rules']['card']}`",
          "- 'names target column' (K8): the issue text contains the name of the column whose cells were rescaled "
          "(from the task's injection record).", "",
          "'card, no defect' uses the broad rule for K8 (K7 has one rule). 'neither' = no defect wording and no card vocabulary.", "",
          "| kind | cond | runs | with issue | defect | defect broad | card vocab | card, no defect | neither | names target col | "
          "defect among wrong (n) | defect among correct (n) |", "|" + "---|" * 12]
    for k in ("K7", "K8"):
        for c in ("C0", "C0i", "C1", "C2"):
            r = e_["by_kind"][k][c]
            L.append(f"| {k} | {c} | {r['n_runs']} | {r['n_with_issue']} | {f(r['share_defect'])} | {f(r['share_defect_broad'])} | "
                     f"{f(r['share_card_vocab'])} | {f(r['share_card_vocab_no_defect'])} | {f(r['share_neither'])} | "
                     f"{f(r['share_names_target_column'])} | {f(r['share_defect_among_wrong'])} ({r['n_wrong_with_issue']}) | "
                     f"{f(r['share_defect_among_correct'])} ({r['n_correct_with_issue']}) |")
    L.append("")
    for k in ("K7", "K8"):
        for lab, key in (("matching the defect rule", "match"), ("not matching (broad rule)", "no_match")):
            L += [f"C2 snippets, {k}, {lab} (first 300 characters; random sample, seed {R.SEED}):", ""]
            for s in e_["snippets"][k][key]:
                L.append(f"- `{s['task_id']}` {s['model'].split(':')[-1]} [{s['outcome']}]: {s['issue'].replace('|', '/')}")
            L.append("")
    return "\n".join(L) + "\n"


def main() -> int:
    df = load()
    a = df[(df.group == "A")]
    res = {"post_hoc": True, "note": "computed after unblinding; not preregistered",
           "sanity": {"H1a": contrast(a, "C2", "C0"), "H1b": contrast(a, "C2", "C0i")},
           "item1": item1(df), "item2": item2(df), "item3": item3(df)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "outcomes.json").write_text(json.dumps(res, indent=1, default=float, ensure_ascii=False) + "\n")
    (OUT / "outcomes.md").write_text(to_md(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
