"""Stage S3 harness of design 25: one task file x conditions x models x reps -> data/eval-v2/runs/<run_id>.jsonl.

    .venv/bin/python scripts/eval_v2/run.py --tasks data/eval-v2/harness_fixture/tasks.jsonl \\
        --conditions C0,C0i,C1,C1p,C2,C3 --models openai:gpt-6-luna --reps 1 --max-usd 0.30 --run-id smoke

Tasks JSONL fields: task_id, arm (B1|B2|B3), stratum, kind, dataset, question, answer_type
(number|boolean|category|list[number]|list[category]|label), gold, files (raw paths, repo-relative or absolute),
optional adp (a ready workspace root or build dir). One record per (task, condition, model, rep); an invocation
skips records already in the run file (an `infra` error is retried). Tools run in-process (pydantic-ai tools over the
same objects `bojagi serve` / eval_baselines expose), which lets the harness count `query_sql` auto-repairs exactly.

Keys: OPENAI_API_KEY from .env (bojagi's load_env); OPENROUTER_API_KEY only from the environment, never printed.
Spend: --max-usd stops starting runs past that estimate; data/eval-v2/spend.json gates the whole batch (spend.py).
"""

import argparse
import asyncio
import hashlib
import json
import os
import random
import sys
import threading
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "scripts")]

import functools  # noqa: E402

import answer as ans  # noqa: E402
import conditions as cond_mod  # noqa: E402
import eval_baselines as baselines  # noqa: E402
import spend  # noqa: E402
from adp_cache import DEFAULT_CACHE, ROOT, AdpBuildError, ensure_adp  # noqa: E402
from conditions import ADP_CONDITIONS, ALIASES, CONDITIONS, TaskMaterial  # noqa: E402
from pydantic_ai import Agent, Tool  # noqa: E402
from pydantic_ai.exceptions import UsageLimitExceeded  # noqa: E402
from pydantic_ai.messages import ModelResponse, ToolCallPart  # noqa: E402

from bojagi.domains.bio import PACK  # noqa: E402
from bojagi.serve._catalog import AgentError  # noqa: E402
from bojagi.serve.models import MissingKey, ModelSpec, load_env, make_model  # noqa: E402
from bojagi.workspace import Workspace  # noqa: E402

RUNS = ROOT / "data" / "eval-v2" / "runs"
TURN_CAP, TOOL_CAP, TIMEOUT_S = 10, 40, 300.0
MODELS = (
    "openai:gpt-6-luna",
    "openrouter:anthropic/claude-haiku-5.5",
    "openrouter:deepseek/deepseek-v4.1-flash",
    "openai:gpt-6.1-sol",
)
REQUIRED = ("task_id", "arm", "stratum", "kind", "dataset", "question", "answer_type", "gold", "files")


# ---- tasks ----------------------------------------------------------------------------------------------------
def load_tasks(path: Path) -> list[dict]:
    tasks = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    ids = set()
    for t in tasks:
        miss = [k for k in REQUIRED if k not in t]
        if miss:
            raise ValueError(f"task {t.get('task_id')}: missing {miss}")
        if t["arm"] not in ("B1", "B2", "B3") or t["answer_type"] not in ans.ANSWER_TYPES:
            raise ValueError(f"task {t['task_id']}: bad arm or answer_type")
        if t["task_id"] in ids:
            raise ValueError(f"duplicate task_id {t['task_id']}")
        ids.add(t["task_id"])
    return tasks


def task_files(t: dict) -> list[Path]:
    return [Path(f) if Path(f).is_absolute() else ROOT / f for f in t["files"]]


def seed_for(base: int, task_id: str, cond: str, model: str, rep: int) -> int:
    h = hashlib.sha256(f"{base}|{task_id}|{cond}|{model}|{rep}".encode()).hexdigest()
    return int(h[:8], 16) % 2**31


def key_of(r: dict) -> tuple:
    return (r["task_id"], r["condition"], r["model"], r["rep"])


def load_done(path: Path) -> set[tuple]:
    """Completed = the latest record of a key that is not an `infra` error (those are retried)."""
    latest: dict[tuple, dict] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                latest[key_of(r)] = r
    return {k for k, r in latest.items() if r.get("error_kind") != "infra"}


# ---- tools ----------------------------------------------------------------------------------------------------
class Counters:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.by_tool: Counter = Counter()
        self.errors = 0
        self.sql_errors = 0
        self.repairs = 0  # query_sql calls where the catalog rewrote dataset references (C2 only)


def wrap(name: str, fn, cnt: Counters):
    @functools.wraps(fn)
    def run(*a, **k):
        with cnt.lock:
            cnt.by_tool[name] += 1
        try:
            out = fn(*a, **k)
        except AgentError as e:
            with cnt.lock:
                cnt.errors += 1
                cnt.sql_errors += name == "query_sql"
                cnt.repairs += name == "query_sql" and "after rewriting dataset references" in str(e)
            return f"Error: {e}"
        note = getattr(out, "note", None)
        if name == "query_sql" and note and "rewrote dataset references" in note:
            with cnt.lock:
                cnt.repairs += 1
        return out

    return Tool(run, name=name)


def build_tools(cond: str, mat: TaskMaterial, cnt: Counters) -> list[Tool]:
    if cond == "C2":
        assert mat.adp
        fns = Workspace(mat.adp.root, PACK).catalog().tools()
    elif cond == "C3":
        assert mat.adp
        fns = baselines.tables_backend(Workspace(mat.adp.root, PACK).catalog()).tools()
    else:
        con, _ = cond_mod.raw_con(mat.files)
        fns = baselines.PlainSql(cond_mod.lock(con)).tools()
    return [wrap(n, f, cnt) for n, f in fns.items()]


# ---- models and prices ----------------------------------------------------------------------------------------
def build_model(spec: str):
    if spec.startswith("openrouter:"):
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise SystemExit("OPENROUTER_API_KEY is not set in the environment (see the module docstring)")
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openrouter import OpenRouterProvider

        return OpenAIChatModel(spec.split(":", 1)[1], provider=OpenRouterProvider(api_key=key))
    try:
        return make_model(ModelSpec.parse(spec))
    except MissingKey as e:
        raise SystemExit(str(e)) from None


# genai-prices disagrees with OpenRouter's published table (haiku input 5x, deepseek output 100x off), so the
# OpenRouter models use /api/v1/models as read on 2026-11-13. OpenAI direct keeps genai-prices, which is at or
# above OpenRouter's pass-through price for both models, so the spend gate errs high.
PINNED_PRICES: dict[str, tuple[float, float, float]] = {
    "openrouter:anthropic/claude-haiku-5.5": (0.10, 0.50, 0.01),
    "openrouter:deepseek/deepseek-v4.1-flash": (0.30, 1.20, 0.006),
    "openrouter:anthropic/claude-sonnet-5.5": (2.0, 10.0, 0.10),
}


def price_of(spec: str, override: str | None) -> tuple[float, float, float]:
    """USD per 1M tokens (input, output, cached input)."""
    if override:
        p = [float(x) for x in override.split(",")]
        return (p[0], p[1], p[2] if len(p) == 3 else p[0])
    if spec in PINNED_PRICES:
        return PINNED_PRICES[spec]
    from genai_prices import Usage, calc_price

    prov, _, name = spec.partition(":")

    def per_m(**kw: int) -> float:
        return float(calc_price(Usage(**kw), model_ref=name, provider_id=prov).total_price)

    m = 1_000_000
    try:
        return (
            per_m(input_tokens=m),
            per_m(output_tokens=m),
            per_m(input_tokens=m, cache_read_tokens=m),
        )
    except Exception:
        raise SystemExit(f"no price known for {spec}: pass --price-for {spec}=IN,OUT[,CACHED]") from None


def cost_usd(price, u) -> float:
    if u is None:
        return 0.0
    fresh = (u.input_tokens or 0) - (u.cache_read_tokens or 0)
    return round(
        (fresh * price[0] + (u.output_tokens or 0) * price[1] + (u.cache_read_tokens or 0) * price[2]) / 1e6, 6
    )


# ---- one run --------------------------------------------------------------------------------------------------
async def run_one(
    *, run_id: str, mat: TaskMaterial, cond: str, model_spec: str, model, price, rep: int, seed: int
) -> dict:
    t = mat.task
    rec: dict = {
        "run_id": run_id,
        "task_id": t["task_id"],
        "arm": t["arm"],
        "stratum": t["stratum"],
        "kind": t["kind"],
        "dataset": t["dataset"],
        "answer_type": t["answer_type"],
        "condition": cond,
        "model": model_spec,
        "rep": rep,
        "seed": seed,
        "seed_sent": model_spec.startswith("openrouter:"),  # the Responses API has no seed parameter
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    cnt = Counters()
    try:
        rendered = cond_mod.render_system(cond, mat)
        tools = build_tools(cond, mat, cnt)
    except Exception as e:
        return rec | _failed(f"{type(e).__name__}: {str(e)[:300]}", "setup")
    rec |= rendered.meta
    agent = Agent(model, system_prompt=rendered.system, tools=tools, retries=3)
    from pydantic_ai.settings import ModelSettings

    settings = ModelSettings(seed=seed) if rec["seed_sent"] else None
    holder, text, err, kind = None, "", None, None
    t0 = time.monotonic()
    try:
        async with asyncio.timeout(TIMEOUT_S):
            async with agent.iter(
                cond_mod.user_prompt(t),
                usage_limits=_limits(),
                model_settings=settings,
            ) as run:
                holder = run
                async for _ in run:
                    pass
            text = str(run.result.output) if run.result else ""  # type: ignore[union-attr]
    except UsageLimitExceeded as e:
        err, kind = f"cap: {e}", "cap"
    except TimeoutError:
        err, kind = f"timeout after {TIMEOUT_S:.0f}s", "timeout"
    except Exception as e:
        err, kind = f"{type(e).__name__}: {str(e)[:300]}", error_kind(e)
    latency = time.monotonic() - t0
    msgs = holder.all_messages() if holder is not None else []
    turns = sum(
        isinstance(m, ModelResponse) and any(isinstance(p, ToolCallPart) for p in m.parts) for m in msgs
    )
    u = holder.usage if holder is not None else None
    if err is None and (turns > TURN_CAP or sum(cnt.by_tool.values()) > TOOL_CAP):
        err, kind = "cap: turn or tool-call cap exceeded", "cap"
    got = {"status": "error", "answer": None, "confidence": None, "data_issues": "", "error": err}
    if err is None:
        got = ans.interpret(text, t["answer_type"])
        kind = "format" if got["error"] else None
    correct, grader = ans.grade(got["answer"], t["gold"], t["answer_type"]) if got["status"] == "answered" else (False, "none")
    _save_messages(run_id, rec, msgs)
    return rec | {
        "answer": got["answer"],
        "status": got["status"],
        "confidence": got["confidence"],
        "data_issues": got["data_issues"],
        "error": got["error"] or err,
        "error_kind": kind,
        "correct": correct,
        "grader": grader,
        "tokens_in": getattr(u, "input_tokens", None),
        "tokens_out": getattr(u, "output_tokens", None),
        "tokens_cached": getattr(u, "cache_read_tokens", None),
        "usd": cost_usd(price, u),
        "turns": turns,
        "tool_calls": sum(cnt.by_tool.values()),
        "tool_calls_by_tool": dict(cnt.by_tool),
        "tool_errors": cnt.errors,
        "sql_errors": cnt.sql_errors,
        "autorepair_count": cnt.repairs if cond == "C2" else None,
        "latency_s": round(latency, 2),
        "final_text": text[-1500:],  # the tail holds the final JSON
        "adp_build_id": mat.adp.build_id if mat.adp and cond in ADP_CONDITIONS else None,
    }


def _save_messages(run_id: str, rec: dict, msgs: list) -> None:
    """Full message history (tool arguments and results) per run, for auditing leaks and tool use after the fact."""
    from pydantic_ai.messages import ModelMessagesTypeAdapter

    d = RUNS / f"{run_id}.messages"
    d.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256("|".join(map(str, key_of(rec))).encode()).hexdigest()[:20]
    (d / f"{name}.json").write_bytes(ModelMessagesTypeAdapter.dump_json(msgs))


def error_kind(e: BaseException) -> str:
    """`infra` (re-run on resume) only for provider-side transient failures: HTTP 408/409/429/5xx and connection or
    read errors. Everything else, including a model that keeps sending invalid tool arguments or overflows its
    context (HTTP 400), is the model's failure and is scored as wrong (`model_error`), PREREG section 4."""
    import httpx
    from pydantic_ai.exceptions import ModelHTTPError

    for x in (e, e.__cause__, e.__context__):
        if isinstance(x, ModelHTTPError):
            return "infra" if x.status_code in (408, 409, 429) or x.status_code >= 500 else "model_error"
        if isinstance(x, httpx.TransportError):
            return "infra"
        if type(x).__name__ in ("APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError"):
            return "infra"
    return "model_error"


def _limits():
    from pydantic_ai.usage import UsageLimits

    return UsageLimits(tool_calls_limit=TOOL_CAP, request_limit=TURN_CAP + 1)


def _failed(error: str, kind: str) -> dict:
    return {
        "answer": None, "status": "error", "confidence": None, "data_issues": "", "error": error,
        "error_kind": kind, "correct": False, "grader": "none", "tokens_in": 0, "tokens_out": 0,
        "tokens_cached": 0, "usd": 0.0, "turns": 0, "tool_calls": 0, "latency_s": 0.0,
    }  # fmt: skip


# ---- batch ----------------------------------------------------------------------------------------------------
def prepare(tasks: list[dict], need_adp: bool, cache: Path) -> dict[str, TaskMaterial]:
    """task_id -> TaskMaterial; `adp_error` is set when bojagi could not build the files."""
    mats: dict[str, TaskMaterial] = {}
    for t in tasks:
        m = TaskMaterial(task=t, files=task_files(t))
        if need_adp:
            try:
                m.adp = ensure_adp(m.files, t["dataset"], cache, Path(t["adp"]) if t.get("adp") else None, t.get("selector"))
            except AdpBuildError as e:
                m.adp_error = str(e)
        mats[t["task_id"]] = m
    return mats


def donors_for(task: dict, pool: list[dict], cards: dict[str, str]) -> list[tuple[str, str]]:
    """Cards of tasks whose dataset differs; one per dataset (the first task's build), sorted for determinism."""
    seen: dict[str, str] = {}
    for p in pool:
        if p["dataset"] != task["dataset"] and p["dataset"] not in seen and p["task_id"] in cards:
            seen[p["dataset"]] = cards[p["task_id"]]
    return sorted(seen.items())


async def run_batch(args) -> int:
    tasks = load_tasks(args.tasks)
    pool = tasks
    if args.task_ids:
        want = set(args.task_ids.split(","))
        tasks = [t for t in tasks if t["task_id"] in want]
    if args.limit_tasks:
        tasks = tasks[: args.limit_tasks]
    conds = [ALIASES.get(c, c) for c in args.conditions.split(",")]
    bad = [c for c in conds if c not in CONDITIONS]
    if bad:
        raise SystemExit(f"unknown conditions {bad}")
    models = args.models.split(",")
    out = RUNS / f"{args.run_id}.jsonl"
    done = load_done(out)
    jobs = [
        (t, c, m, r)
        for t in tasks for c in conds for m in models for r in range(1, args.reps + 1)
        if (t["task_id"], c, m, r) not in done
    ]  # fmt: skip
    random.Random(args.seed).shuffle(jobs)
    print(f"{len(jobs)} runs pending ({len(done)} already done) -> {out}", flush=True)
    if not jobs:
        return 0
    ledger = spend.Ledger()
    try:
        est = ledger.check_batch([(m, c) for _, c, m, _ in jobs], args.max_usd)
    except spend.SpendGate as e:
        print(f"SPEND GATE: {e}", file=sys.stderr)
        return 2
    print("batch estimate (USD):", {p: round(v, 2) for p, v in est.items()}, flush=True)
    if args.dry_run:
        return 0

    need_adp = any(c in ADP_CONDITIONS or c == "C1p" for c in conds)
    mats = prepare(tasks, need_adp, args.cache)
    if "C1p" in conds:  # donors need the cards of the whole pool, not only the selected tasks
        allm = {**prepare([p for p in pool if p["task_id"] not in mats], True, args.cache), **mats}
        cards = {k: v.adp.card for k, v in allm.items() if v.adp}
        for m in mats.values():
            m.donors = donors_for(m.task, pool, cards)
    load_env(ROOT / ".env")
    prices, built = {}, {}
    for m in models:
        built[m] = build_model(m)
        prices[m] = price_of(m, dict(x.split("=", 1) for x in args.price_for).get(m) if args.price_for else None)

    RUNS.mkdir(parents=True, exist_ok=True)
    queue: asyncio.Queue = asyncio.Queue()
    for j in jobs:
        queue.put_nowait(j)
    state = {"usd": 0.0, "started": 0, "stopped": False}

    async def worker() -> None:
        while not queue.empty():
            if state["usd"] >= args.max_usd:
                state["stopped"] = True
                return
            t, c, m, r = queue.get_nowait()
            prov = spend.provider_of(m)
            if ledger.spent(prov) >= ledger.limit(prov):
                state["stopped"] = True
                return
            mat = mats[t["task_id"]]
            seed = seed_for(args.seed, t["task_id"], c, m, r)
            base = {"run_id": args.run_id, "task_id": t["task_id"], "arm": t["arm"], "stratum": t["stratum"],
                    "kind": t["kind"], "dataset": t["dataset"], "answer_type": t["answer_type"],
                    "condition": c, "model": m, "rep": r, "seed": seed}  # fmt: skip
            if mat.adp_error and (c in ADP_CONDITIONS or c == "C1p"):  # bojagi could not build these files
                rec = base | _failed(f"adp_build: {mat.adp_error}", "adp_build")
            else:
                state["started"] += 1
                rec = await run_one(run_id=args.run_id, mat=mat, cond=c, model_spec=m, model=built[m],
                                    price=prices[m], rep=r, seed=seed)  # fmt: skip
            state["usd"] += rec["usd"] or 0.0
            if rec["usd"]:
                ledger.add(m, c, rec["usd"])
            with out.open("a") as f:
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            print(
                f"  {t['task_id']} {c:3} {m.split(':', 1)[1][:22]:22} #{r} {rec['status']:13} "
                f"ok={rec['correct']} calls={rec['tool_calls']} in={rec['tokens_in']} out={rec['tokens_out']} "
                f"${rec['usd']:.4f} {rec.get('error_kind') or ''}",
                flush=True,
            )

    await asyncio.gather(*(worker() for _ in range(max(1, min(args.concurrency, len(jobs))))))
    if state["stopped"]:
        print(f"stopped at the budget: ${state['usd']:.4f} this invocation (--max-usd {args.max_usd})", flush=True)
    print(f"this invocation: ${state['usd']:.4f}", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", type=Path, required=True)
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    ap.add_argument("--models", default=MODELS[0])
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--run-id", default=f"run-{datetime.now(UTC):%Y%m%dT%H%M%S}")
    ap.add_argument("--max-usd", type=float, required=True, help="hard stop per invocation")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--seed", type=int, default=20261112)
    ap.add_argument("--task-ids")
    ap.add_argument("--limit-tasks", type=int)
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    ap.add_argument("--price-for", action="append", metavar="MODEL=IN,OUT[,CACHED]", help="override a price")
    ap.add_argument("--dry-run", action="store_true", help="plan and spend-gate only")
    args = ap.parse_args()
    if os.environ.get("EVAL_V2_YDATA"):
        raise SystemExit("EVAL_V2_YDATA is set: the C1 block would differ from the audited one (PREREG); unset it")
    return asyncio.run(run_batch(args))


if __name__ == "__main__":
    sys.exit(main())
