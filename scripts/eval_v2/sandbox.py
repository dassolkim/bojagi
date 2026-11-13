"""Run generated `answer(df)` code in a subprocess sandbox: 30 s per job, network denied (sandbox-exec on
macOS plus a socket patch in the worker), seeds fixed, deterministic. Static check rejects nondeterministic or
I/O code before it runs."""

import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.eval_v2.common import ROOT

TIMEOUT = 30
BANNED = re.compile(
    r"\brandom\b|np\.random|\.now\(|\.today\(|\btime\.(time|sleep|perf)|requests|urllib|socket|subprocess|"
    r"os\.(system|environ|popen)|\bopen\(|__import__|\beval\(|\bexec\(|read_csv|read_parquet|to_csv|to_parquet|\bsample\("
)
_SB = "(version 1)(allow default)(deny network*)"
_HAS_SB = Path("/usr/bin/sandbox-exec").exists()


def static_check(code: str) -> str | None:
    if "def answer(" not in code:
        return "no_answer_function"
    m = BANNED.search(code)
    return f"banned:{m.group(0)}" if m else None


def _cmd() -> list[str]:
    py = [sys.executable, "-I", "-B", str(Path(__file__).with_name("_runner.py")), str(TIMEOUT), str(ROOT)]
    return ["/usr/bin/sandbox-exec", "-p", _SB, *py] if _HAS_SB else py


def _run_chunk(jobs: list[dict]) -> list[dict]:
    env = {"PYTHONHASHSEED": "0", "PATH": "/usr/bin:/bin", "OMP_NUM_THREADS": "1"}
    stdin = "".join(json.dumps(j) + "\n" for j in jobs)
    try:
        p = subprocess.run(_cmd(), input=stdin, capture_output=True, text=True, env=env, cwd="/tmp",
                           timeout=TIMEOUT * len(jobs) + 60)
    except subprocess.TimeoutExpired:
        return [{"id": j["id"], "ok": False, "err": "timeout"} for j in jobs]
    got = {}
    for line in p.stdout.splitlines():
        try:
            r = json.loads(line)
            got[r["id"]] = r
        except (json.JSONDecodeError, KeyError):
            pass
    return [got.get(j["id"], {"id": j["id"], "ok": False, "err": f"worker_died:{p.stderr[-150:]}"}) for j in jobs]


def run_jobs(jobs: list[dict], workers: int = 8, chunk: int = 1) -> list[dict]:
    """jobs: [{id, code, table(parquet path)}]. Returns results in order: {id, ok, out|err}."""
    chunks = [jobs[i : i + chunk] for i in range(0, len(jobs), chunk)]
    with ThreadPoolExecutor(workers) as ex:
        return [r for part in ex.map(_run_chunk, chunks) for r in part]
