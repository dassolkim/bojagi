"""Regenerate every data figure of the EDBT 2027 I&A paper from frozen evaluation output.

    .venv/bin/python paper/edbt27/figures/make_figures.py

Sources (nothing is typed by hand):
  - eval/v2/report.json  (frozen analysis of agent-eval-v2; figures 1-3)
  - eval/v2/posthoc/card_flag.json  (fig_flag; post hoc split of K1 by card flag)
  - data/eval-v2/runs/v2-b1-*.jsonl + data/eval-v2/b1/tasks.audited.jsonl  (figure 4; same logic, seed and
    bootstrap order as scripts/eval_v2_explore/cost_vs_instruction.py, so the intervals are identical)

Writes fig_*.pdf (vector, TrueType fonts embedded) and fig_*.png (300 dpi preview) next to this file.
Font: Linux Libertine G (the ACM body face) when found; set AIRT_FIG_FONT_DIR to a folder holding
LinLibertine_R*.ttf, otherwise the script falls back to DejaVu Serif and says so.
"""

from __future__ import annotations

import collections
import glob
import json
import math
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
REPORT = json.loads((ROOT / "eval/v2/report.json").read_text())

# ---------------------------------------------------------------- style
SINGLE = 3.33  # in, ACM sigconf single column

COND = {  # consistent across figures: color + marker + hatch
    "C0": dict(label="Raw", color="#6E6E6E", marker="o", hatch=""),
    "C0i": dict(label="Raw+Ins", color="#D55E00", marker="s", hatch="////"),
    "C1": dict(label="Raw+Prof", color="#CC79A7", marker="^", hatch=""),
    "C2": dict(label="ADP", color="#0072B2", marker="D", hatch=""),
}
MODELS = {
    "openai:gpt-6-luna": "GPT-6 luna",
    "openai:gpt-6.1-sol": "GPT-6.1 sol",
    "openrouter:anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
    "openrouter:anthropic/claude-sonnet-5.5": "Claude Sonnet 5.5",
    "openrouter:deepseek/deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
}
STRATA = {"A": "in-scope", "S": "control", "O": "out-of-scope", "U": "ambiguous", "B2": "natural", "B3": "AnTBench"}
INK, GRID = "#222222", "#D9D9D9"


def setup_fonts() -> str:
    dirs = [os.environ.get("AIRT_FIG_FONT_DIR", ""), "~/Library/Fonts", "/Library/Fonts", "/usr/share/fonts",
            "/usr/local/share/fonts", "~/.cache/codex-runtimes"]
    for d in filter(None, dirs):
        hits = sorted(glob.glob(os.path.join(os.path.expanduser(d), "**", "LinLibertine_R*_G.ttf"), recursive=True))
        if hits:
            for h in hits:
                font_manager.fontManager.addfont(h)
            return "Linux Libertine G"
    print("warning: Linux Libertine G not found; falling back to DejaVu Serif")
    return "DejaVu Serif"


FAMILY = setup_fonts()
plt.rcParams.update({
    "font.family": FAMILY, "font.size": 7.5, "axes.labelsize": 7.5, "xtick.labelsize": 7, "ytick.labelsize": 7.5,
    "legend.fontsize": 7, "axes.linewidth": 0.6, "axes.edgecolor": INK, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 2.5, "ytick.major.size": 0, "axes.spines.top": False, "axes.spines.right": False,
    "hatch.linewidth": 0.5, "pdf.fonttype": 42, "ps.fonttype": 42, "axes.unicode_minus": True,
    "figure.dpi": 150, "savefig.dpi": 300, "legend.frameon": False, "lines.solid_capstyle": "butt",
})


def save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.pdf", metadata={"CreationDate": None, "Creator": None})
    fig.savefig(OUT / f"{name}.png", dpi=300)
    plt.close(fig)
    print("wrote", OUT / f"{name}.pdf")


def signed(x: float) -> str:
    return f"{x:+.3f}".replace("-", "−")


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def pair(group: str, name: str) -> dict:
    return next(p for p in REPORT["pairs"][group] if p["pair"] == name)


# ---------------------------------------------------------------- figure 1: preregistered hypotheses
def fig_hypotheses() -> None:
    h1 = {h["hypothesis"]: h for h in REPORT["H1_fixed_sequence"]}
    h2 = REPORT["H2"]
    h3 = {h["hypothesis"]: h for h in REPORT["H3"]}
    rows = [  # (y, label, record, verdict, tested)
        (0.0, "H1a  vs Raw (A)", h1["H1a"], "H0 rejected" if h1["H1a"]["rejected"] else "not rejected", True),
        (1.0, "H1b  vs Raw+Ins (A)", h1["H1b"], "H0 rejected" if h1["H1b"]["rejected"] else "not rejected", True),
        (2.0, "H1c  vs Raw+Prof (A)", h1["H1c"], "descriptive", h1["H1c"]["tested"]),
        (3.4, "H2  vs Raw (S)", h2, "non-inferior" if h2["non_inferior"] else "inconclusive", True),
        (4.8, "H3  vs Raw (O)", h3["H3[O]"], "equivalent" if h3["H3[O]"]["equivalent"] else "inconclusive", True),
        (6.0, "H3  vs Raw (B3)", h3["H3[B3]"], "equivalent" if h3["H3[B3]"]["equivalent"] else "inconclusive", True),
    ]
    fig, ax = plt.subplots(figsize=(SINGLE, 2.05), layout="constrained")
    eq = h3["H3[O]"]["margin"]
    ax.add_patch(Rectangle((-eq, 4.35), 2 * eq, 2.1, facecolor="#E8EEF5", edgecolor="none", zorder=0))
    ax.text(0.0, 5.4, "equivalence ±0.05", ha="center", va="center", fontsize=6, color="#4A6A8A",
            zorder=1.5, bbox=dict(facecolor="#E8EEF5", edgecolor="none", pad=0.6))
    m = h2["margin"]
    ax.plot([m, m], [3.0, 3.8], color=INK, lw=0.7, ls=(0, (2, 1.5)), zorder=1)
    ax.text(m - 0.004, 3.4, "margin\n−0.05", ha="right", va="center", fontsize=6, color="#555555",
            linespacing=0.95)
    ax.axvline(0, color="#9A9A9A", lw=0.6, zorder=1)
    for y, _, r, verdict, tested in rows:
        is_h3 = r.get("hypothesis", "").startswith("H3")
        c = INK if tested else "#8A8A8A"
        ax.plot(r["ci95"], [y, y], color=c, lw=0.8, zorder=2)
        if is_h3:
            ax.plot(r["ci90"], [y, y], color=c, lw=2.6, zorder=2)
        ax.plot(r["estimate"], y, marker="o", ms=4.2, mfc=c if tested else "white", mec=c, mew=0.9, zorder=3)
        ax.text(1.02, y, verdict, transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=6.8,
                color=c, style="normal" if tested else "italic")
    ax.set_yticks([r[0] for r in rows], [r[1] for r in rows])
    ax.set_ylim(6.5, -0.55)
    ax.set_xlim(-0.11, 0.20)
    ax.set_xticks(np.arange(-0.10, 0.21, 0.05))
    ax.xaxis.set_major_formatter(lambda v, _: "0" if abs(v) < 1e-9 else f"{v:+.2f}".replace("-", "−"))
    ax.set_xlabel("Accuracy difference, ADP − comparator")
    ax.spines["left"].set_visible(False)
    leg = [Line2D([], [], color=INK, lw=0.8, label="95% CI"), Line2D([], [], color=INK, lw=2.6, label="90% CI")]
    ax.legend(handles=leg, loc="lower right", bbox_to_anchor=(0.99, 0.01), handlelength=1.4, borderaxespad=0.1,
              ncol=1, fontsize=6.3)
    save(fig, "fig_hypotheses")


# ---------------------------------------------------------------- figure 2: per-model accuracy on stratum A
def model_order() -> list[str]:
    acc = {(a["group"], a["condition"], a["model"]): a for a in REPORT["accuracy"]}
    return sorted(MODELS, key=lambda m: acc[("A", "C0", m)]["accuracy"])


def fig_models() -> None:
    acc = {(a["group"], a["condition"], a["model"]): a for a in REPORT["accuracy"]}
    order = model_order()
    fig, ax = plt.subplots(figsize=(SINGLE, 1.95), layout="constrained")
    offs = {"C0": -0.24, "C0i": 0.0, "C2": 0.24}
    for i, m in enumerate(order):
        if i % 2 == 0:
            ax.axhspan(i - 0.5, i + 0.5, color="#F3F3F3", lw=0, zorder=0)
        for c, dy in offs.items():
            a = acc[("A", c, m)]
            lo, hi = a["wilson95"]
            st = COND[c]
            ax.plot([lo, hi], [i + dy, i + dy], color=st["color"], lw=0.8, zorder=2)
            ax.plot(a["accuracy"], i + dy, marker=st["marker"], ms=3.6 if c != "C2" else 3.4, color=st["color"],
                    mec="white", mew=0.4, zorder=3, ls="none")
        d = next(p for p in REPORT["per_model"][m]["A"] if p["pair"] == "C2-C0")
        ax.text(1.03, i, signed(d["estimate"]), transform=ax.get_yaxis_transform(), ha="left", va="center",
                fontsize=6.8, color=INK)
    ax.text(1.03, 1.0, "ADP − Raw", transform=ax.transAxes, ha="left", va="bottom", fontsize=6.3,
            color="#555555")
    ax.set_yticks(range(len(order)), [MODELS[m] for m in order])
    ax.set_ylim(len(order) - 0.5, -0.5)
    ax.set_xlim(0.48, 0.92)
    ax.set_xlabel("Accuracy on in-scope defects (A, 283 tasks)")
    ax.xaxis.grid(True, color=GRID, lw=0.4)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    handles = [Line2D([], [], color=COND[c]["color"], marker=COND[c]["marker"], ms=3.6, lw=0.8, label=COND[c]["label"])
               for c in ("C0", "C0i", "C2")]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.4, 1.05), ncol=3, handlelength=1.6,
              columnspacing=1.2, borderaxespad=0.0)
    save(fig, "fig_models")


# ---------------------------------------------------------------- figure 3: confidently wrong answers
def fig_calibration() -> None:
    out = {(o["group"], o["condition"]): o for o in REPORT["outcomes"]}
    groups, conds = ["A", "O", "U", "B2"], ["C0", "C0i", "C2"]
    fig, ax = plt.subplots(figsize=(SINGLE, 1.9), layout="constrained")
    w = 0.26
    for j, c in enumerate(conds):
        st = COND[c]
        xs = np.arange(len(groups)) + (j - 1) * w
        for x, g in zip(xs, groups):
            o = out[(g, c)]
            rate = o["WBC"] / o["n_runs"]
            assert abs(rate - o["wbc_rate"]) < 1e-12
            lo, hi = wilson(o["WBC"], o["n_runs"])
            ax.bar(x, 100 * rate, w * 0.92, color=st["color"] if c != "C0i" else "white",
                   edgecolor=st["color"], hatch=st["hatch"], lw=0.7, zorder=2)
            ax.plot([x, x], [100 * lo, 100 * hi], color=INK, lw=0.6, zorder=3)
    ns = [out[(g, "C0")]["n_runs"] for g in groups]
    assert all(out[(g, c)]["n_runs"] == out[(g, "C0")]["n_runs"] for g in groups for c in conds)
    ax.set_xticks(range(len(groups)), [f"{g}: {STRATA[g]}\n{n:,} runs" for g, n in zip(groups, ns)])
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel("Confidently wrong (% of runs)")
    ax.set_ylim(0, 50)
    ax.yaxis.grid(True, color=GRID, lw=0.4)
    ax.set_axisbelow(True)
    handles = [Patch(facecolor=COND[c]["color"] if c != "C0i" else "white", edgecolor=COND[c]["color"],
                     hatch=COND[c]["hatch"], lw=0.7, label=COND[c]["label"]) for c in conds]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, handlelength=1.4,
              handleheight=0.9, columnspacing=1.2, borderaxespad=0.2)
    save(fig, "fig_calibration")


# ---------------------------------------------------------------- figure 4: exploratory cost ratios
def cost_ratios() -> dict:
    """Mirror of scripts/eval_v2_explore/cost_vs_instruction.py (same filters, metric order and RNG stream)."""
    T = {json.loads(x)["task_id"]: json.loads(x) for x in open(ROOT / "data/eval-v2/b1/tasks.audited.jsonl")}
    R: dict = collections.defaultdict(list)
    for f in glob.glob(str(ROOT / "data/eval-v2/runs/v2-b1-*.jsonl")):
        for line in open(f):
            r = json.loads(line)
            t = T[r["task_id"]]
            if t["stratum"] == "A" and not t["leak"]["excluded"]:
                R[(r["model"], r["task_id"], r["condition"])].append(r)
    metrics = {
        "usd": lambda r: r["usd"] or 0,
        "tokens_in": lambda r: r["tokens_in"] or 0,
        "query_sql": lambda r: (r.get("tool_calls_by_tool") or {}).get("query_sql", 0),
        "tool_calls": lambda r: r["tool_calls"] or 0,
        "latency_s": lambda r: r["latency_s"] or 0,
    }
    rng = np.random.default_rng(20261119)
    res = {}
    for model in sorted({k[0] for k in R}):
        tids = sorted({k[1] for k in R if k[0] == model and (model, k[1], "C2") in R and (model, k[1], "C0i") in R})
        by_ds = collections.defaultdict(list)
        for i, t in enumerate(tids):
            by_ds[T[t]["dataset"]].append(i)
        keys = list(by_ds)
        for name, f in metrics.items():
            v = {c: np.array([np.mean([f(r) for r in R[(model, t, c)]]) for t in tids]) for c in ("C0", "C0i", "C2")}
            boots = []
            for _ in range(4000):
                idx = [i for k in rng.choice(keys, len(keys)) for i in by_ds[k]]
                boots.append(v["C2"][idx].mean() / v["C0i"][idx].mean())
            lo, hi = np.percentile(boots, [2.5, 97.5])
            res[(model, name)] = (v["C2"].mean() / v["C0i"].mean(), lo, hi, len(tids))
    return res


def fig_cost() -> None:
    res = cost_ratios()
    order = model_order()
    series = [("query_sql", "SQL queries per run", "o", INK, INK),
              ("usd", "Cost per run (USD)", "s", "#444444", "white")]
    fig, ax = plt.subplots(figsize=(SINGLE, 1.95), layout="constrained")
    ax.axvline(1.0, color="#9A9A9A", lw=0.6, zorder=1)
    for i, m in enumerate(order):
        if i % 2 == 0:
            ax.axhspan(i - 0.5, i + 0.5, color="#F3F3F3", lw=0, zorder=0)
        for (key, _, mk, c, fc), dy in zip(series, (-0.15, 0.15)):
            est, lo, hi, _ = res[(m, key)]
            ax.plot([lo, hi], [i + dy, i + dy], color=c, lw=0.8, zorder=2)
            ax.plot(est, i + dy, marker=mk, ms=3.6, mfc=fc, mec=c, mew=0.8, zorder=3, ls="none")
    ax.set_xscale("log")
    ax.set_xticks([0.5, 1, 2, 4], ["0.5×", "1×", "2×", "4×"])
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xlim(0.35, 4.2)
    ax.set_yticks(range(len(order)), [MODELS[m] for m in order])
    ax.set_ylim(len(order) - 0.5, -0.5)
    ax.set_xlabel("Ratio ADP / Raw+Ins (log scale, A)")
    ax.xaxis.grid(True, color=GRID, lw=0.4)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.text(0.99, 0.02, "exploratory (post hoc)", transform=ax.transAxes, ha="right", va="bottom", fontsize=6.3,
            style="italic", color="#555555")
    handles = [Line2D([], [], color=c, marker=mk, mfc=fc, mec=c, ms=3.6, lw=0.8, label=lab)
               for _, lab, mk, c, fc in series]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=2, handlelength=1.6,
              columnspacing=1.2, borderaxespad=0.0)
    save(fig, "fig_cost")
    for m in order:
        q, u = res[(m, "query_sql")], res[(m, "usd")]
        print(f"  {MODELS[m]:<20} query_sql {q[0]:.2f} [{q[1]:.2f}, {q[2]:.2f}]  usd {u[0]:.2f} [{u[1]:.2f}, {u[2]:.2f}]"
              f"  tasks {q[3]}")


# ---------------------------------------------------------------- figure: K1 by card flag (post hoc)
def fig_flag() -> None:
    """K1 accuracy per condition, split by whether the card flagged the injected column. Source:
    eval/v2/posthoc/card_flag.json (scripts/eval_v2_posthoc/card_flag.py); post hoc, primary models, task-level."""
    by = json.loads((ROOT / "eval/v2/posthoc/card_flag.json").read_text())["item1"]["by_flag"]
    groups = [("True", "card flagged the injected column"), ("False", "card silent")]
    conds = ["C0", "C0i", "C1", "C2"]
    fig, ax = plt.subplots(figsize=(SINGLE, 1.9), layout="constrained")
    w = 0.19
    for g, (key, _) in enumerate(groups):
        acc = {a["condition"]: a["accuracy"] for a in by[key]["accuracy"]}
        for k, c in enumerate(conds):
            st = COND[c]
            x = g + (k - 1.5) * w
            ax.bar(x, acc[c], width=w * 0.9, color=st["color"], hatch=st["hatch"], edgecolor="white", lw=0.4,
                   zorder=2)
            ax.text(x, acc[c] + 0.012, f"{acc[c]:.2f}", ha="center", va="bottom", fontsize=6.5, color=INK)
        d = next(x for x in by[key]["contrasts"] if x["pair"] == "C2-C0i")
        lo, hi = d["ci95"]
        ax.text(g, 1.17, f"ADP − Raw+Ins\n{signed(d['estimate'])} [{signed(lo)}, {signed(hi)}]", ha="center",
                va="top", fontsize=6.5, color=INK, linespacing=1.15)
    ax.set_xticks(range(len(groups)), [f"{lab}\n({by[k]['n_tasks']} tasks)" for k, lab in groups])
    ax.set_ylim(0, 1.18)
    ax.set_xlim(-0.5, 1.5)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_ylabel("Accuracy on placeholder tasks (K1)")
    ax.yaxis.grid(True, color=GRID, lw=0.4)
    ax.set_axisbelow(True)
    handles = [Patch(facecolor=COND[c]["color"], hatch=COND[c]["hatch"], edgecolor="white", label=COND[c]["label"])
               for c in conds]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=4, handlelength=1.2,
              columnspacing=1.0, borderaxespad=0.0)
    save(fig, "fig_flag")


if __name__ == "__main__":
    print("font:", FAMILY)
    fig_hypotheses()
    fig_models()
    fig_calibration()
    fig_cost()
    fig_flag()
