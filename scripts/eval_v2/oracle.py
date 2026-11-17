"""Oracle code generation and validation (design 25 section 2.2).

    PYTHONPATH=. .venv/bin/python -m scripts.eval_v2.oracle --datasets pilot            # pilot datasets first
    PYTHONPATH=. .venv/bin/python -m scripts.eval_v2.oracle --datasets all --max-usd 6

Per question an LLM writes `def answer(df)` seeing only the question, the answer type, the column names and
pandas dtypes (never the answer, never cell values). Attempt 1: openai:gpt-6-luna. Attempt 2 (independent rewrite,
no feedback): openrouter:anthropic/claude-sonnet-5.5. The code is run in the sandbox on the clean table
(all_full.parquet when the dataset was truncated, so it is checked against DataBench's own answer) and accepted
iff compare() matches. Accepted code is then also run on the table the tasks use (all.parquet, truncated) to give
`original_answer`. Results append to data/eval-v2/b1/oracle.jsonl; finished qids are skipped on rerun.
Keys come from the environment / repo .env and are never printed or stored.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys

import pandas as pd
from pydantic_ai import Agent
from scripts.eval_v2.common import B1, DB_DIR, ROOT, candidates, load_questions, read_jsonl
from scripts.eval_v2.compare import compare
from scripts.eval_v2.sandbox import run_jobs, static_check

ATTEMPT_MODELS = ["openai:gpt-6-luna", "openrouter:anthropic/claude-sonnet-5.5"]
PRICES = {  # USD per 1M tokens (input, output). luna: docs/research/23 section 11.3; sonnet: OpenRouter list price
    "openai:gpt-6-luna": (0.2, 0.5),
    "openrouter:anthropic/claude-sonnet-5.5": (2.0, 10.0),
}
INSTRUCTIONS = """You write a pandas function that answers one question about a table. You see only the question, the
type of the answer, and the table's column names with pandas dtypes. Write exactly:

    def answer(df):
        ...

`pd` (pandas) and `np` (numpy) are already imported. `df` is the full table. Return the answer value:
number -> a float or int; boolean -> True/False; category -> the single value (a string, number or date);
list[number] / list[category] -> a Python list of the values, in the order the question asks for.
Rules: deterministic code only; no randomness, current time, file or network access. Do not print. Use only the
columns given. Reply with one ```python code block and nothing else."""


def _model(spec: str):
    if spec.startswith("openrouter:"):
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openrouter import OpenRouterProvider

        return OpenAIChatModel(
            spec.split(":", 1)[1], provider=OpenRouterProvider(api_key=os.environ["OPENROUTER_API_KEY"])
        )
    from bojagi.planning import make_model

    return make_model(spec)


def build_prompt(row, df: pd.DataFrame) -> str:
    cols = "\n".join(f"- {c!r}: {t}" for c, t in df.dtypes.astype(str).items())
    return (
        f"Question: {row['question']}\nAnswer type: {row['type']}\n"
        f"Columns the question uses (names): {row['columns_used']}\nAll columns (name: dtype):\n{cols}\n"
    )


def extract_code(text: str) -> str:
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


def table_path(ds: str, full: bool) -> str:
    f = DB_DIR / ds / "all_full.parquet"
    return str(f if full and f.exists() else DB_DIR / ds / "all.parquet")


class Budget:
    def __init__(self, max_usd: float) -> None:
        self.max, self.spent, self.calls = max_usd, 0.0, 0

    @property
    def exhausted(self) -> bool:
        return self.spent >= self.max


async def one(row, agents, budget: Budget, lock, sem, out_path) -> dict | None:
    df = pd.read_parquet(table_path(row["dataset"], full=False))
    prompt = build_prompt(row, df)
    attempts, accepted = [], None
    for spec, agent in zip(ATTEMPT_MODELS, agents, strict=False):
        if budget.exhausted:
            return None  # hard stop: leave the question unfinished so a rerun picks it up
        att = {"model": spec}
        try:
            async with sem:
                r = await agent.run(prompt)
            u = r.usage
            tin, tout = u.input_tokens or 0, u.output_tokens or 0
            usd = (tin * PRICES[spec][0] + tout * PRICES[spec][1]) / 1e6
            async with lock:
                budget.spent += usd
                budget.calls += 1
                print(f"[{budget.calls}] {spec} {row['qid']} in={tin} out={tout} usd={usd:.5f} total={budget.spent:.4f}", flush=True)
            att.update(in_tokens=tin, out_tokens=tout, usd=round(usd, 6))
            code = extract_code(r.output)
        except Exception as e:
            att.update(status="rejected", reason=f"llm_error:{type(e).__name__}", code="")
            attempts.append(att)
            continue
        att["code"] = code
        bad = static_check(code)
        if bad:
            att.update(status="rejected", reason=bad)
            attempts.append(att)
            continue
        res = await asyncio.to_thread(
            run_jobs, [{"id": 0, "code": code, "table": table_path(row["dataset"], full=True)}]
        )
        res = res[0]
        if not res["ok"]:
            att.update(status="rejected", reason=f"exec:{res['err']}")
        elif compare(res["out"], row["answer"], row["type"]):
            att.update(status="accepted", out=res["out"])
            accepted = code
        else:
            att.update(status="rejected", reason="mismatch", out=res["out"][:300])
        attempts.append(att)
        if accepted:
            break
    rec = {
        "qid": row["qid"], "dataset": row["dataset"], "question": row["question"], "answer": row["answer"],
        "type": row["type"], "columns_used": row["columns_used_l"],
        "status": "accepted" if accepted else "rejected", "attempts": attempts,
    }
    if accepted:
        rec["oracle_id"] = hashlib.sha256(accepted.encode()).hexdigest()[:12]
        rec["code"] = accepted
        r2 = run_jobs([{"id": 0, "code": accepted, "table": table_path(row["dataset"], full=False)}])[0]
        rec["original_answer"] = r2.get("out") if r2["ok"] else None
        rec["original_err"] = None if r2["ok"] else r2["err"]
    async with lock:
        with out_path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", default="pilot", help="pilot | all | comma-separated dataset names")
    ap.add_argument("--max-usd", type=float, default=6.0)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0, help="debug: at most N questions")
    args = ap.parse_args()
    from bojagi.planning import load_env

    load_env(ROOT / ".env")
    if "OPENROUTER_API_KEY" not in os.environ:
        sys.exit("OPENROUTER_API_KEY not in the environment (export it from the ai-scientist .env at runtime)")
    out_path = B1 / "oracle.jsonl"
    done = {r["qid"] for r in read_jsonl(out_path)}
    spent_before = sum(a.get("usd", 0) for r in read_jsonl(out_path) for a in r["attempts"])
    q = candidates(load_questions())
    pilot = json.loads((B1 / "pilot_datasets.json").read_text())["datasets"]
    if args.datasets == "pilot":
        q = q[q.dataset.isin(pilot)]
    elif args.datasets != "all":
        q = q[q.dataset.isin(args.datasets.split(","))]
    q = q[~q.qid.isin(done)]
    if args.limit:
        q = q.head(args.limit)
    agents = [
        Agent(_model(s), instructions=INSTRUCTIONS) for s in ATTEMPT_MODELS
    ]
    budget = Budget(args.max_usd - spent_before)
    print(f"questions to do: {len(q)}; already spent {spent_before:.4f}; budget left {budget.max:.4f}", flush=True)
    lock, sem = asyncio.Lock(), asyncio.Semaphore(args.concurrency)
    recs = await asyncio.gather(*(one(r, agents, budget, lock, sem, out_path) for _, r in q.iterrows()))
    fin = [r for r in recs if r]
    print(f"finished {len(fin)}/{len(q)}; accepted {sum(r['status'] == 'accepted' for r in fin)}; spent {budget.spent:.4f}")
    if budget.exhausted:
        print("BUDGET HARD STOP reached; rerun to continue after raising --max-usd")


if __name__ == "__main__":
    asyncio.run(main())
