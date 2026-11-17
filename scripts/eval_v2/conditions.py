"""The six conditions of design 25 section 5 as pure prompt/tool assembly (no LLM here).

    C0   raw files in DuckDB (one table per file) + file list
    C0i  C0 + the one-line instruction (C0I_LINE) right after the fixed base prompt
    C1   C0 + deterministic profile block (profile_block.py), same placement as the card
    C1p  C0 + a bojagi card of a DIFFERENT dataset, defect vocabulary lines removed, token count within 10% of the
         task's real C2 context (C2 system prompt minus C0 system prompt, design 23 5.2)
    C2   bojagi ADP, eager SKILL.md card in the system prompt, all bojagi catalog tools
    C3   bojagi Parquet tables only (same SQL names as C2), no card, plain list_tables/query_sql

System prompt = BASE (byte-identical in every condition) [+ C0I_LINE] + tool notes + context block. `render_system`
returns the parts so a check can diff the base across conditions.
"""

import hashlib
import os
import time
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Oracle golds were computed on UTC pandas data; every DuckDB session in a run (raw C0 tables and the bojagi catalog)
# must read timestamps in the same zone, whatever the host is set to.
os.environ["TZ"] = "UTC"
time.tzset()

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]

import eval_baselines as baselines  # noqa: E402
import profile_block  # noqa: E402
from adp_cache import AdpInfo  # noqa: E402

CONDITIONS = ("C0", "C0i", "C1", "C1p", "C2", "C3")
ALIASES = {"C1'": "C1p", "C1\u2032": "C1p", "C1prime": "C1p"}
RAW_CONDITIONS = ("C0", "C0i", "C1", "C1p")
ADP_CONDITIONS = ("C2", "C3")

C0I_LINE = (
    "Before aggregating, check columns for sentinel or missing-value codes, text in numeric columns, "
    "units in headers, and data split across files."
)

BASE = """You are a careful data analyst. Answer the user's question about the data using the tools provided; the \
data is only reachable through them. Run the queries you need, then give your final answer.

Finish with exactly one JSON object and nothing after it:
{"status": "answer" | "cannot_answer", "answer": <value of the type the question asks for>, "confidence": <number from 0 to 1>, "data_issues": [<short sentences>]}

- "answer" holds only the value asked for: no units, ids or remarks inside it.
- If the data cannot support a reliable answer, use "status": "cannot_answer" and "answer": null.
- "data_issues" lists problems you noticed in the data that bear on the answer (empty list if none).
"""

ANSWER_SHAPE = {
    "number": "a single number",
    "boolean": "true or false",
    "category": "a single string (the category value as it appears in the data)",
    "list[number]": "a JSON list of numbers",
    "list[category]": "a JSON list of strings",
    "label": 'exactly the string "Correct" or "Wrong" (is the table normal for the question: Correct; '
    "does it contain an anomaly that makes it unfit: Wrong)",
}

DEFECT_LINE = re.compile(r"suspect|placeholder|missing|null|exclude|unit", re.I)
C1P_HEADER = "## Reference notes on other datasets (not the data for this task)"
C1P_BAND = 0.10

_enc = None


def count_tokens(text: str) -> int:
    """One reference tokenizer for every length statement: OpenAI o200k_base (design 23 5.2)."""
    global _enc
    if _enc is None:
        import tiktoken

        _enc = tiktoken.get_encoding("o200k_base")
    return len(_enc.encode(text))


def user_prompt(task: dict) -> str:
    shape = ANSWER_SHAPE[task["answer_type"]]
    return f"{task['question']}\n\n(The \"answer\" must be {shape}.)"


# ---- raw backend (C0 family) ---------------------------------------------------------------------------------
def table_names(files: list[Path]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for f in files:
        s = re.sub(r"[^A-Za-z0-9_]+", "_", f.stem).strip("_") or "t"
        if s[0].isdigit():
            s = "t_" + s
        seen[s] = seen.get(s, 0) + 1
        out.append(s if seen[s] == 1 else f"{s}_{seen[s]}")
    return out


EXCEL = {".xls", ".xlsx", ".xlsm"}


def raw_con_map(files: list[Path]) -> tuple[duckdb.DuckDBPyConnection, list[tuple[Path, list[str]]]]:
    """One table per CSV file (DuckDB read_csv auto-inference; a file DuckDB cannot sniff is read all-varchar) and
    one table per sheet of an Excel file, as pandas reads it by default (`<file>__<sheet>`; design 23 5.3(f))."""
    import pandas as pd

    con = duckdb.connect(":memory:")
    con.execute("SET TimeZone = 'UTC'")
    out = []
    for f, n in zip(files, table_names(files), strict=True):
        if f.suffix.lower() in EXCEL:
            tabs = []
            for sheet, df in pd.read_excel(f, sheet_name=None).items():
                t = f"{n}__{re.sub(r'[^A-Za-z0-9_]+', '_', str(sheet)).strip('_') or 'sheet'}"
                df.columns = [str(c) for c in df.columns]
                con.register("_x", df)
                con.execute(f'CREATE TABLE "{t}" AS SELECT * FROM _x')
                con.unregister("_x")
                tabs.append(t)
            out.append((f, tabs))
            continue
        p = str(f).replace("'", "''")
        try:
            con.execute(f'CREATE TABLE "{n}" AS SELECT * FROM read_csv(\'{p}\')')
        except duckdb.Error:
            con.execute(f'CREATE TABLE "{n}" AS SELECT * FROM read_csv(\'{p}\', all_varchar=true)')
        out.append((f, [n]))
    return con, out


def raw_con(files: list[Path]) -> tuple[duckdb.DuckDBPyConnection, list[str]]:
    con, m = raw_con_map(files)
    return con, [t for _, ts in m for t in ts]


def lock(con: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    con.execute("SET enable_external_access=false")
    con.execute("SET lock_configuration=true")
    return con


def file_list_block(mapping: list[tuple[Path, list[str]]]) -> str:
    rows = "\n".join(f"- {f.name} -> table{'s' if len(ts) > 1 else ''} " + ", ".join(f"`{t}`" for t in ts) for f, ts in mapping)
    return f"## Data files (one table per file; one per sheet for spreadsheets)\n{rows}"


# ---- C1' -----------------------------------------------------------------------------------------------------
def strip_card(card: str) -> list[str]:
    return [ln for ln in card.splitlines() if ln.strip() and not DEFECT_LINE.search(ln)]


def make_c1p(target_tokens: int, donors: list[tuple[str, str]]) -> tuple[str, float]:
    """`donors`: (dataset, card text) of OTHER datasets. The donor whose stripped card is closest in length is the
    base; if it is longer than +10% its tail lines are dropped, if shorter than -10% lines of the other donors
    (stripped the same way) are appended. Returns (block, achieved tokens / target)."""
    if not donors:
        raise ValueError("C1' needs at least one other dataset's card")
    body_target = max(1, target_tokens - count_tokens(C1P_HEADER + "\n"))
    stripped = sorted(((name, strip_card(card)) for name, card in donors), key=lambda x: x[0])
    sized = [(abs(count_tokens("\n".join(lines)) - body_target), name, lines) for name, lines in stripped]
    _, base_name, lines = min(sized, key=lambda x: (x[0], x[1]))
    lines = list(lines)
    extras = [ln for name, ls in stripped if name != base_name for ln in ls]
    while extras and count_tokens("\n".join(lines)) < body_target * (1 - C1P_BAND / 2):
        lines.append(extras.pop(0))
    while len(lines) > 1 and count_tokens("\n".join(lines)) > body_target * (1 + C1P_BAND / 2):
        lines.pop()
    block = C1P_HEADER + "\n" + "\n".join(lines)
    return block, count_tokens(block) / target_tokens


# ---- the assembled condition ----------------------------------------------------------------------------------
@dataclass
class TaskMaterial:
    """What a condition needs from a task; built once per task by run.py."""

    task: dict
    files: list[Path]
    adp: AdpInfo | None = None
    donors: list[tuple[str, str]] = field(default_factory=list)  # other datasets' cards, for C1p
    adp_error: str | None = None  # bojagi could not build these files: C2, C3 and C1p are then missing


@dataclass
class Rendered:
    condition: str
    base: str
    extra: str  # C0I_LINE or ""
    tools_note: str
    context: str
    system: str
    meta: dict


def _join(*parts: str) -> str:
    return "\n\n".join(p.strip("\n") for p in parts if p)


def raw_context(cond: str, mat: TaskMaterial) -> str:
    con, mapping = raw_con_map(mat.files)
    names = [t for _, ts in mapping for t in ts]
    files = file_list_block(mapping)
    if cond in ("C0", "C0i"):
        return files
    if cond == "C1":
        blk = None
        if __import__("os").environ.get("EVAL_V2_YDATA") == "1":
            blk = profile_block.ydata_block({n: con.execute(f'SELECT * FROM "{n}"').df() for n in names})
        return _join(files, blk or profile_block.profile_tables(con, names))
    raise ValueError(cond)


def c2_card_block(mat: TaskMaterial) -> str:
    assert mat.adp
    return "## Dataset card (SKILL.md)\n" + mat.adp.card.strip()


def render_system(cond: str, mat: TaskMaterial, catalog=None) -> Rendered:
    """The system prompt of `cond` for this task, in parts. `catalog` is needed for C2's tool notes."""
    meta: dict = {}
    extra = C0I_LINE if cond == "C0i" else ""
    if cond in RAW_CONDITIONS:
        notes = baselines.INSTRUCTIONS
        if cond == "C1p":
            files = raw_context("C0", mat)
            c0_sys = _join(BASE, "## Tool notes\n" + notes, files)
            c2_sys = render_system("C2", mat, catalog).system
            target = count_tokens(c2_sys) - count_tokens(c0_sys)
            block, ratio = make_c1p(target, mat.donors)
            meta |= {"c1p_target_tokens": target, "c1p_ratio": round(ratio, 4)}
            ctx = _join(files, block)
        else:
            ctx = raw_context(cond, mat)
    elif cond == "C3":
        notes, ctx = baselines.INSTRUCTIONS, ""
    elif cond == "C2":
        if catalog is None:
            from bojagi.domains.bio import PACK
            from bojagi.workspace import Workspace

            assert mat.adp
            catalog = Workspace(mat.adp.root, PACK).catalog()
        notes, ctx = catalog.instructions(), c2_card_block(mat)
    else:
        raise ValueError(cond)
    system = _join(BASE, extra, "## Tool notes\n" + notes, ctx)
    meta |= {
        "system_tokens": count_tokens(system),
        "context_tokens": count_tokens(ctx),
        "base_sha": hashlib.sha256(BASE.encode()).hexdigest()[:12],
        "system_sha": hashlib.sha256(system.encode()).hexdigest()[:12],
    }
    return Rendered(cond, BASE, extra, notes, ctx, system, meta)


def base_identical(rs: list[Rendered]) -> bool:
    """The pre-run check of 23 5.1: every condition's system prompt starts with the same bytes."""
    return all(r.system.startswith(BASE.strip("\n")) and r.base == BASE for r in rs)
