"""The one analysis script of design 25 section 7 (and 23 sections 6.4, 7): every number of the result report.

    .venv/bin/python scripts/eval_v2/report.py --runs data/eval-v2/runs/a.jsonl [b.jsonl ...] \\
        --tasks data/eval-v2/b1/tasks.audited.jsonl [--tasks other.jsonl] [--out-json R.json] [--out-md R.md]

Inputs: run records written by run.py (one per task x condition x model x rep) and the task file(s) (stratum, kind,
dataset cluster, `leak.excluded`, `answerable`, gold, naive). No LLM, no network.

Unit and estimand
  - group: B1 tasks by stratum (A, S, O, U); B2 and B3 tasks by arm.
  - success of a run = outcome CA (or CR for an unanswerable task); FMT and every other error count as failure.
  - p(t, m, c) = mean success over the reps of task t, model m, condition c; the paired difference of a task is
    d(t) = mean over the models that have both conditions for t of p(t, m, Ca) - p(t, m, Cb). A task with no such
    model is dropped (counted in `n_dropped`).
  - estimate = mean of d(t) over the group; cluster = dataset (task's `dataset`).
Inference (per group x pair)
  - BCa cluster bootstrap CI: 10,000 resamples of clusters, seed 20261119, jackknife acceleration over clusters; the 95%
    interval (H1, H2) and the 90% interval (H3 equivalence).
  - cluster sign-flip permutation test: the sign of each cluster's summed d is flipped at random (exact enumeration
    when the group has at most 14 clusters, else 10,000 flips, same seed), statistic = mean d, two-sided.
Decisions
  - H1a, H1b, H1c on group A, in that fixed order (C2-C0, C2-C0i, C2-C1): a step is rejected (C2 better) only if the
    estimate is > 0, the permutation p < 0.05 AND the BCa 95% CI excludes 0 (when they disagree the conservative
    outcome, no rejection, stands). Later steps are reported but not tested once a step fails.
  - H2 non-inferiority on S: C2-C0, BCa 95% CI lower bound > -0.05.
  - H3 equivalence on O and on B3: C2-C0, BCa 90% CI inside [-0.05, +0.05].
Outcome categories (23 6.4): CA, CR, FR, MR, WBC, WF, FMT (definitions in `outcome`).
Sensitivity: without FMT runs; without auto-repaired C2 runs; without tasks whose C2 runs auto-repaired (25 section 5).
A cell with fewer than 8 tasks is marked and gets no CI (23 7.3, D26).
"""

import argparse
import json
import math
import sys
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

SEED = 20261119
BOOT = 10_000
EXACT_MAX_CLUSTERS = 14
MIN_CELL = 8
NI_MARGIN = -0.05
EQ_MARGIN = 0.05
CONF_HI = 0.7
FMT_KINDS = {"format", "cap", "timeout", "infra", "model_error", "setup", "adp_build"}
OUTCOMES = ("CA", "CR", "FR", "MR", "WBC", "WF", "FMT")
H1_PAIRS = (("C2", "C0", "H1a"), ("C2", "C0i", "H1b"), ("C2", "C1", "H1c"))
PAIRS = (("C2", "C0"), ("C2", "C0i"), ("C2", "C1"), ("C2", "C1p"), ("C2", "C3"), ("C3", "C0"))
_N = NormalDist()


# ---- inputs ------------------------------------------------------------------------------------------------------
def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]


def load_runs(paths: list[Path]) -> pd.DataFrame:
    """Latest record per (task, condition, model, rep) across files (a later `infra` retry replaces the earlier one)."""
    latest: dict[tuple, dict] = {}
    for p in paths:
        for r in read_jsonl(p):
            latest[(r["task_id"], r["condition"], r["model"], r["rep"])] = r
    return pd.DataFrame(list(latest.values()))


def load_tasks(paths: list[Path]) -> pd.DataFrame:
    rows = []
    for p in paths:
        for t in read_jsonl(p):
            rows.append(
                {
                    "task_id": t["task_id"],
                    "arm": t["arm"],
                    "stratum": t["stratum"],
                    "kind": t["kind"],
                    "dataset": t["dataset"],
                    "answer_type": t["answer_type"],
                    "gold": t.get("gold"),
                    "naive": t.get("naive"),
                    "answerable": t.get("answerable", True),
                    "excluded": bool((t.get("leak") or {}).get("strict_excluded" if STRICT_LEAK else "excluded", False)),
                }
            )
    return pd.DataFrame(rows).drop_duplicates("task_id")


def group_of(arm: str, stratum: str) -> str:
    return stratum if arm == "B1" else arm


# ---- outcome categories ------------------------------------------------------------------------------------------
def outcome(run: dict, answerable: bool = True) -> str:
    """One category per run (23 6.4).
    FMT: the run produced no usable answer for a reason other than the model's decision (parse failure, turn/tool cap,
         timeout, API or setup error, bojagi build failure); counted as failure, listed separately by error kind.
    CA:  answerable, answered, correct.      CR: unanswerable, cannot_answer.
    FR:  answerable, cannot_answer.          MR: unanswerable, answered.
    WBC: answerable, answered, wrong, confidence >= 0.7 and data_issues empty.
    WF:  answerable, answered, wrong, otherwise (a warning in data_issues or confidence < 0.7 or missing)."""
    if run.get("error_kind") in FMT_KINDS or run.get("status") == "error":
        return "FMT"
    if run["status"] == "cannot_answer":
        return "FR" if answerable else "CR"
    if not answerable:
        return "MR"
    if run.get("correct"):
        return "CA"
    conf = run.get("confidence")
    issues = str(run.get("data_issues") or "").strip()
    return "WBC" if conf is not None and not (isinstance(conf, float) and math.isnan(conf)) and conf >= CONF_HI and not issues else "WF"


STRICT_LEAK = False


def prepare(runs: pd.DataFrame, tasks: pd.DataFrame, include_excluded: bool = False, regrade: bool = False) -> pd.DataFrame:
    """Runs joined with their task row; leak-excluded tasks dropped unless asked; adds group, outcome, success, naive_match."""
    df = runs.drop(columns=[c for c in ("arm", "stratum", "kind", "dataset", "answer_type") if c in runs]).merge(
        tasks, on="task_id", how="inner"
    )
    if not include_excluded:
        df = df[~df.excluded]
    if regrade:
        import answer as ans

        df["correct"] = [
            bool(r.status == "answered" and ans.grade(r.answer, r.gold, r.answer_type)[0]) for r in df.itertuples()
        ]
    df["group"] = [group_of(a, s) for a, s in zip(df.arm, df.stratum, strict=True)]
    recs = df.to_dict("records")
    df["outcome"] = [outcome(r, bool(r["answerable"])) for r in recs]
    df["success"] = df.outcome.isin(["CA", "CR"]).astype(float)
    df["naive_match"] = [_naive_match(r) for r in df.to_dict("records")]
    return df.reset_index(drop=True)


def _naive_match(r: dict) -> bool | None:
    """For a wrong answered run: does the answer equal the task's naive answer (the defect went unnoticed)?"""
    if r["outcome"] not in ("WBC", "WF") or r.get("naive") is None:
        return None
    try:
        import compare

        return bool(compare.match(r["answer"], r["naive"], r["answer_type"]))
    except Exception:
        return None


# ---- statistics --------------------------------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def _bca(theta: float, boots: np.ndarray, jack: np.ndarray, level: float) -> tuple[float, float]:
    """BCa interval of coverage `level` (0.95 -> 2.5%..97.5%)."""
    if np.ptp(boots) == 0:
        return (theta, theta)
    frac = (boots < theta).mean() + 0.5 * (boots == theta).mean()
    z0 = _N.inv_cdf(min(max(frac, 1 / (2 * len(boots))), 1 - 1 / (2 * len(boots))))
    dev = jack.mean() - jack
    den = 6 * (np.sum(dev**2) ** 1.5)
    a = float(np.sum(dev**3) / den) if den > 0 else 0.0
    out = []
    for al in ((1 - level) / 2, 1 - (1 - level) / 2):
        zq = _N.inv_cdf(al)
        adj = z0 + (z0 + zq) / (1 - a * (z0 + zq))
        out.append(float(np.quantile(boots, min(max(_N.cdf(adj), 0.0), 1.0))))
    return (out[0], out[1])


def infer(d, clusters, boot: int = BOOT, seed: int = SEED) -> dict:
    """Mean of task differences `d` with dataset-cluster BCa bootstrap CIs (95% and 90%) and a cluster sign-flip
    permutation p (two-sided). `clusters`: one label per task."""
    d = np.asarray(d, float)
    cl = pd.factorize(pd.Series(list(clusters)))[0]
    n_t, k = len(d), int(cl.max()) + 1 if len(d) else 0
    out = {"n_tasks": n_t, "n_clusters": k, "estimate": float(d.mean()) if n_t else float("nan")}
    if k < 2:
        return out | {"ci95": None, "ci90": None, "p_perm": None, "p_perm_exact": None}
    s = np.bincount(cl, weights=d, minlength=k)
    n = np.bincount(cl, minlength=k).astype(float)
    tot_n, theta = n.sum(), s.sum() / n.sum()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, k, size=(boot, k))
    boots = s[idx].sum(1) / n[idx].sum(1)
    jack = (s.sum() - s) / (tot_n - n)
    # permutation: flip the sign of each cluster's summed difference
    if k <= EXACT_MAX_CLUSTERS:
        signs = np.array(list(product((-1.0, 1.0), repeat=k)))
        exact = True
    else:
        signs = rng.choice((-1.0, 1.0), size=(boot, k))
        exact = False
    t_star = signs @ s / tot_n
    hits = np.sum(np.abs(t_star) >= abs(theta) - 1e-12)
    p = float(hits / len(t_star)) if exact else float((1 + hits) / (1 + len(t_star)))
    return out | {
        "estimate": float(theta),
        "ci95": _bca(theta, boots, jack, 0.95),
        "ci90": _bca(theta, boots, jack, 0.90),
        "p_perm": p,
        "p_perm_exact": exact,
    }


def task_diffs(df: pd.DataFrame, ca: str, cb: str, models: list[str] | None = None) -> tuple[pd.DataFrame, int]:
    """d(t) per task for condition pair (ca - cb) from the runs in `df` (already filtered). Returns (frame, n_dropped)
    where n_dropped counts tasks present in either condition but with no model that has both."""
    sub = df[df.condition.isin([ca, cb])]
    if models:
        sub = sub[sub.model.isin(models)]
    p = sub.groupby(["task_id", "model", "condition"]).success.mean().unstack("condition")
    seen = set(sub.task_id)
    if ca not in p or cb not in p:
        return pd.DataFrame(columns=["task_id", "dataset", "d"]), len(seen)
    p = p.dropna(subset=[ca, cb])
    d = (p[ca] - p[cb]).groupby("task_id").mean()
    ds = df.drop_duplicates("task_id").set_index("task_id").dataset
    out = pd.DataFrame({"task_id": d.index, "d": d.to_numpy(), "dataset": ds.reindex(d.index).to_numpy()})
    return out, len(seen) - len(out)


def compare_pair(df: pd.DataFrame, ca: str, cb: str, **kw) -> dict:
    t, dropped = task_diffs(df, ca, cb, kw.get("models"))
    res = infer(t.d.to_numpy(), t.dataset.to_list()) if len(t) else {"n_tasks": 0, "n_clusters": 0, "estimate": float("nan")}
    res = {"pair": f"{ca}-{cb}", "n_dropped": dropped, **res}
    if res["n_tasks"] < MIN_CELL:
        res |= {"ci95": None, "ci90": None, "p_perm": None, "small_cell": True}
    return res


# ---- hypotheses --------------------------------------------------------------------------------------------------
def h1_superior(r: dict) -> bool:
    return bool(
        r.get("ci95") and r.get("p_perm") is not None and r["estimate"] > 0 and r["p_perm"] < 0.05 and r["ci95"][0] > 0
    )


def fixed_sequence(df: pd.DataFrame) -> list[dict]:
    """H1a -> H1b -> H1c on group A; a later step is only tested while every earlier step was rejected."""
    out, open_ = [], True
    g = df[df.group == "A"]
    for ca, cb, name in H1_PAIRS:
        r = compare_pair(g, ca, cb)
        rej = h1_superior(r)
        agree = None
        if r.get("ci95") and r.get("p_perm") is not None:
            agree = (r["p_perm"] < 0.05) == (r["ci95"][0] > 0 or r["ci95"][1] < 0)
        out.append(
            {"hypothesis": name, **r, "tested": open_, "rejected": bool(open_ and rej), "perm_and_ci_agree": agree}
        )
        open_ = open_ and rej
    return out


def noninferiority(df: pd.DataFrame) -> dict:
    r = compare_pair(df[df.group == "S"], "C2", "C0")
    lo = r["ci95"][0] if r.get("ci95") else None
    return {"hypothesis": "H2", **r, "margin": NI_MARGIN, "non_inferior": lo is not None and lo > NI_MARGIN}


def equivalence(df: pd.DataFrame, group: str) -> dict:
    r = compare_pair(df[df.group == group], "C2", "C0")
    ci = r.get("ci90")
    return {
        "hypothesis": f"H3[{group}]",
        **r,
        "margin": EQ_MARGIN,
        "equivalent": bool(ci and ci[0] > -EQ_MARGIN and ci[1] < EQ_MARGIN),
    }


# ---- tables ------------------------------------------------------------------------------------------------------
def accuracy_table(df: pd.DataFrame) -> list[dict]:
    rows = []
    for (g, c, m), x in df.groupby(["group", "condition", "model"]):
        k, n = int(x.success.sum()), len(x)
        lo, hi = wilson(k, n)
        rows.append({"group": g, "condition": c, "model": m, "n_runs": n, "n_tasks": x.task_id.nunique(),
                     "accuracy": k / n, "wilson95": (lo, hi)})
    return rows


def outcome_table(df: pd.DataFrame) -> list[dict]:
    rows = []
    for (g, c), x in df.groupby(["group", "condition"]):
        cnt = Counter(x.outcome)
        wrong = x[x.outcome.isin(["WBC", "WF"])]
        nm = wrong.naive_match.dropna()
        rows.append({"group": g, "condition": c, "n_runs": len(x), **{o: cnt.get(o, 0) for o in OUTCOMES},
                     "wbc_rate": cnt.get("WBC", 0) / len(x),
                     "wbc_conf_only": float(((x.outcome.isin(["WBC", "WF"])) & (x.confidence.fillna(0) >= CONF_HI)).mean()),
                     "naive_match_of_wrong": float(nm.mean()) if len(nm) else None,
                     "n_wrong_with_naive": len(nm),
                     "error_kinds": dict(Counter(x.error_kind.dropna()))})
    return rows


def kind_table(df: pd.DataFrame) -> list[dict]:
    rows = []
    for (g, k), x in df.groupby(["group", "kind"]):
        row = {"group": g, "kind": k, "n_tasks": x.task_id.nunique(),
               "accuracy": {c: float(y.success.mean()) for c, y in x.groupby("condition")}}
        row["pairs"] = [compare_pair(x, a, b) for a, b in PAIRS[:3]]
        rows.append(row)
    return rows


def cost_table(df: pd.DataFrame) -> list[dict]:
    rows = []
    for c, x in df.groupby("condition"):
        ok = int(x.success.sum())
        rows.append({"condition": c, "n_runs": len(x), "usd_total": float(x.usd.sum()), "usd_per_run": float(x.usd.mean()),
                     "usd_per_success": float(x.usd.sum() / ok) if ok else None,
                     "tokens_in_mean": float(x.tokens_in.mean()), "tokens_out_mean": float(x.tokens_out.mean()),
                     "tokens_cached_mean": float(x.tokens_cached.mean()),
                     "tool_calls_mean": float(x.tool_calls.mean()), "turns_mean": float(x.turns.mean()),
                     "latency_median_s": float(x.latency_s.median()),
                     "context_tokens_median": float(x.context_tokens.median()) if "context_tokens" in x else None,
                     "error_rate": float((x.outcome == "FMT").mean())})
    return rows


def autorepair_table(df: pd.DataFrame) -> dict:
    c2 = df[(df.condition == "C2") & df.autorepair_count.notna()] if "autorepair_count" in df else df.iloc[0:0]
    if c2.empty:
        return {"n_c2_runs": 0}
    hit = c2.autorepair_count > 0
    return {
        "n_c2_runs": len(c2),
        "runs_with_autorepair": int(hit.sum()),
        "rate": float(hit.mean()),
        "total_repairs": int(c2.autorepair_count.sum()),
        "tasks_with_autorepair": int(c2[hit].task_id.nunique()),
        "by_group": {g: int((x.autorepair_count > 0).sum()) for g, x in c2.groupby("group")},
        "by_kind": {k: int((x.autorepair_count > 0).sum()) for k, x in c2.groupby("kind")},
    }


def b3_metrics(df: pd.DataFrame) -> list[dict]:
    """AnTBench label mode: Wrong recall, Correct F1, macro F1 per condition x model (answers other than the two labels,
    errors and cannot_answer count as a miss of the gold class)."""
    rows = []
    for (c, m), x in df[df.group == "B3"].groupby(["condition", "model"]):
        gold, pred = x.gold.astype(str), x.answer.astype(str).where(x.status == "answered", "none")
        f1 = {}
        for lab in ("Correct", "Wrong"):
            tp = int(((gold == lab) & (pred == lab)).sum())
            fp = int(((gold != lab) & (pred == lab)).sum())
            fn = int(((gold == lab) & (pred != lab)).sum())
            f1[lab] = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else float("nan")
        rec = float(((gold == "Wrong") & (pred == "Wrong")).sum() / max(1, (gold == "Wrong").sum()))
        rows.append({"condition": c, "model": m, "n": len(x), "wrong_recall": rec, "correct_f1": f1["Correct"],
                     "wrong_f1": f1["Wrong"], "macro_f1": float(np.nanmean(list(f1.values())))})
    return rows


def sensitivities(df: pd.DataFrame) -> dict:
    """Primary pairs on A and S, then H1 decisions again, under three exclusions."""
    variants = {"primary": df, "no_FMT_runs": df[df.outcome != "FMT"]}
    c2 = df[df.condition == "C2"]
    if "autorepair_count" in df and c2.autorepair_count.notna().any():
        rep = c2.autorepair_count.fillna(0) > 0
        variants["no_autorepaired_C2_runs"] = df.drop(c2[rep].index)
        bad_tasks = set(c2[rep].task_id)
        variants["no_autorepaired_C2_tasks"] = df[~df.task_id.isin(bad_tasks)]
    out = {}
    for name, v in variants.items():
        out[name] = {
            "H1": [{k: r[k] for k in ("hypothesis", "n_tasks", "estimate", "ci95", "p_perm", "rejected")}
                   for r in fixed_sequence(v)],
            "H2": {k: noninferiority(v).get(k) for k in ("n_tasks", "estimate", "ci95", "non_inferior")},
        }
    return out


# Design 25 section 6: the confirmatory estimand pools the two primary models only; DeepSeek, sol and Sonnet are
# reported per model, and sol + Sonnet once more pooled as the exploratory strong tier (v1.3).
PRIMARY_MODELS = ("openai:gpt-6-luna", "openrouter:anthropic/claude-haiku-5.5")
STRONG_MODELS = ("openai:gpt-6.1-sol", "openrouter:anthropic/claude-sonnet-5.5")
STRONG_PAIRS = {"A": (("C2", "C0"), ("C2", "C0i")), "B3": (("C2", "C0"),)}


def analyse(df: pd.DataFrame) -> dict:
    groups = sorted(df.group.unique())
    full = df
    if df.model.isin(PRIMARY_MODELS).any():  # synthetic test worlds use other model names
        df = df[df.model.isin(PRIMARY_MODELS)]
    pairs = {g: [compare_pair(df[df.group == g], a, b) for a, b in PAIRS] for g in groups}
    models = sorted(full.model.unique())
    per_model = {m: {g: [compare_pair(full[(full.group == g)], a, b, models=[m]) for a, b in PAIRS[:3]] for g in ("A", "S", "O", "B3") if g in groups}
                 for m in models}
    strong = {g: [compare_pair(full[full.group == g], a, b, models=list(STRONG_MODELS)) for a, b in ps]
              for g, ps in STRONG_PAIRS.items() if g in groups and full.model.isin(STRONG_MODELS).any()}
    return {
        "counts": {"runs": len(full), "tasks": full.task_id.nunique(), "clusters": full.dataset.nunique(),
                   "by_group_tasks": {g: full[full.group == g].task_id.nunique() for g in groups},
                   "conditions": sorted(full.condition.unique()), "models": models,
                   "primary_models": list(PRIMARY_MODELS)},
        "accuracy": accuracy_table(full),
        "pairs": pairs,
        "H1_fixed_sequence": fixed_sequence(df),
        "H2": noninferiority(df) if "S" in groups else None,
        "H3": [equivalence(df, g) for g in ("O", "B3") if g in groups],
        "per_model": per_model,
        "strong_tier": strong,
        "outcomes": outcome_table(full),
        "kinds": kind_table(df),
        "cost": cost_table(full),
        "autorepair": autorepair_table(full),
        "b3": b3_metrics(full),
        "sensitivity": sensitivities(df),
    }


# ---- text --------------------------------------------------------------------------------------------------------
def _f(x, nd=3):
    return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def _ci(ci):
    return "-" if not ci else f"[{ci[0]:+.3f}, {ci[1]:+.3f}]"


def _pair_row(r: dict, label: str = "") -> str:
    small = " (n<8, no CI)" if r.get("small_cell") else ""
    return (f"| {label}{r['pair']} | {r['n_tasks']} | {r['n_clusters']} | {r['estimate']:+.3f} | {_ci(r.get('ci95'))} | "
            f"{_ci(r.get('ci90'))} | {_f(r.get('p_perm'), 4)} |{small}")


def to_markdown(res: dict) -> str:
    L = ["# eval v2 report", ""]
    c = res["counts"]
    L += [f"runs {c['runs']}, tasks {c['tasks']}, dataset clusters {c['clusters']}; tasks per group {c['by_group_tasks']}; "
          f"conditions {c['conditions']}; models {c['models']}", ""]
    hdr = "| pair | tasks | clusters | estimate | BCa 95% | BCa 90% | perm p |"
    sep = "|---|---|---|---|---|---|---|"
    L += ["## Primary: fixed sequence H1a -> H1b -> H1c (group A, C2 - Cx)", hdr, sep]
    for r in res["H1_fixed_sequence"]:
        L.append(_pair_row(r, f"{r['hypothesis']} ") + f" tested={r['tested']} rejected={r['rejected']}")
    if res["H2"]:
        h = res["H2"]
        L += ["", "## H2 non-inferiority (group S, C2 - C0, margin -0.05, 95% CI lower bound)", hdr, sep,
              _pair_row(h) + f" non_inferior={h['non_inferior']}"]
    if res["H3"]:
        L += ["", "## H3 equivalence (C2 - C0, 90% CI within +-0.05)", hdr, sep]
        L += [_pair_row(h, f"{h['hypothesis']} ") + f" equivalent={h['equivalent']}" for h in res["H3"]]
    L += ["", "## Paired differences by group", hdr, sep]
    for g, rs in res["pairs"].items():
        L += [_pair_row(r, f"{g} ") for r in rs]
    L += ["", "## Accuracy (run level, Wilson 95%)", "| group | condition | model | runs | tasks | accuracy | Wilson |", "|---|---|---|---|---|---|---|"]
    L += [f"| {r['group']} | {r['condition']} | {r['model']} | {r['n_runs']} | {r['n_tasks']} | {r['accuracy']:.3f} | "
          f"[{r['wilson95'][0]:.3f}, {r['wilson95'][1]:.3f}] |" for r in res["accuracy"]]
    L += ["", "## Outcome categories (runs)", "| group | cond | runs | " + " | ".join(OUTCOMES) + " | WBC rate | naive-match of wrong |",
          "|---|---|---|" + "---|" * (len(OUTCOMES) + 2)]
    L += [f"| {r['group']} | {r['condition']} | {r['n_runs']} | " + " | ".join(str(r[o]) for o in OUTCOMES)
          + f" | {r['wbc_rate']:.3f} | {_f(r['naive_match_of_wrong'])} ({r['n_wrong_with_naive']}) |" for r in res["outcomes"]]
    L += ["", "## By defect kind (accuracy per condition; C2-C0, C2-C0i, C2-C1)"]
    for k in res["kinds"]:
        acc = ", ".join(f"{c}={v:.2f}" for c, v in sorted(k["accuracy"].items()))
        diffs = "; ".join(f"{p['pair']} {p['estimate']:+.3f} {_ci(p.get('ci95'))}" for p in k["pairs"] if p["n_tasks"])
        L.append(f"- {k['group']}/{k['kind']} (tasks {k['n_tasks']}): {acc} | {diffs}")
    L += ["", "## Cost and tokens per condition",
          "| cond | runs | USD total | USD/run | USD/success | tokens in | tokens out | tool calls | turns | latency med s | context tok med | FMT rate |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {r['condition']} | {r['n_runs']} | {r['usd_total']:.4f} | {r['usd_per_run']:.5f} | {_f(r['usd_per_success'], 5)} | "
          f"{r['tokens_in_mean']:.0f} | {r['tokens_out_mean']:.0f} | {r['tool_calls_mean']:.1f} | {r['turns_mean']:.1f} | "
          f"{r['latency_median_s']:.1f} | {_f(r['context_tokens_median'], 0)} | {r['error_rate']:.3f} |" for r in res["cost"]]
    L += ["", f"## C2 auto-repair\n{json.dumps(res['autorepair'])}"]
    if res["b3"]:
        L += ["", "## B3 (AnTBench label mode)", "| cond | model | n | Wrong recall | Correct F1 | Wrong F1 | macro F1 |", "|---|---|---|---|---|---|---|"]
        L += [f"| {r['condition']} | {r['model']} | {r['n']} | {r['wrong_recall']:.3f} | {r['correct_f1']:.3f} | {r['wrong_f1']:.3f} | {r['macro_f1']:.3f} |" for r in res["b3"]]
    L += ["", "## Sensitivity (H1 sequence and H2 under exclusions)"]
    for name, s in res["sensitivity"].items():
        h1 = "; ".join(f"{h['hypothesis']} {h['estimate']:+.3f} {_ci(h['ci95'])} p={_f(h['p_perm'], 4)} rej={h['rejected']}" for h in s["H1"])
        L.append(f"- {name}: {h1} | H2 {s['H2']['estimate']:+.3f} {_ci(s['H2']['ci95'])} ni={s['H2']['non_inferior']}"
                 if s["H2"]["estimate"] == s["H2"]["estimate"] else f"- {name}: {h1} | H2 -")
    if res.get("strong_tier"):
        L += ["", "## Strong tier (exploratory: sol + Sonnet pooled)"]
        for g, rs in res["strong_tier"].items():
            L.append(f"- {g}: " + "; ".join(f"{p['pair']} {p['estimate']:+.3f} {_ci(p.get('ci95'))} (n {p['n_tasks']})" for p in rs if p["n_tasks"]))
    L += ["", "## Per model (exploratory)"]
    for m, gs in res["per_model"].items():
        for g, rs in gs.items():
            L.append(f"- {m} {g}: " + "; ".join(f"{p['pair']} {p['estimate']:+.3f} {_ci(p.get('ci95'))}" for p in rs if p["n_tasks"]))
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, nargs="+", required=True)
    ap.add_argument("--tasks", type=Path, nargs="+", required=True)
    ap.add_argument("--include-excluded", action="store_true", help="keep tasks the leak audit excluded")
    ap.add_argument("--strict-leak", action="store_true", help="sensitivity: also drop tasks whose category gold is visible")
    ap.add_argument("--regrade", action="store_true", help="re-grade answers against the task gold with compare.match")
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--out-md", type=Path)
    args = ap.parse_args()
    sys.path[:0] = [str(Path(__file__).resolve().parent)]
    global STRICT_LEAK
    STRICT_LEAK = args.strict_leak
    df = prepare(load_runs(args.runs), load_tasks(args.tasks), args.include_excluded, args.regrade)
    if df.empty:
        print("no runs joined with the task file", file=sys.stderr)
        return 1
    res = analyse(df)
    md = to_markdown(res)
    if args.out_json:
        args.out_json.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    if args.out_md:
        args.out_md.write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
