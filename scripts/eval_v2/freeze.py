"""Freeze manifest for the agent-eval-v2 confirmatory run (design 25 section 8).

    .venv/bin/python scripts/eval_v2/freeze.py            # writes eval/v2/FREEZE.json and data/eval-v2/b1/sol_task_ids.txt
    .venv/bin/python scripts/eval_v2/freeze.py --verify   # exits 1 if any frozen input changed since

Records SHA-256 of every task file and every raw file a task points at, the oracle file, the eval_v2 scripts, and a
tree hash of src/. The strong-model task list (sol, Sonnet: every non-excluded B1-A task, design 25 v1.3) is written
here so it is fixed with the rest.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "eval/v2/FREEZE.json"
SOL_IDS = ROOT / "data/eval-v2/b1/sol_task_ids.txt"
TASK_FILES = ["data/eval-v2/b1/tasks.audited.jsonl", "data/eval-v2/b2/tasks.audited.jsonl", "data/eval-v2/b3/tasks.jsonl"]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sol_subset(b1: list[dict]) -> list[str]:
    return sorted(t["task_id"] for t in b1 if t["stratum"] == "A" and not t["leak"]["excluded"])


def manifest() -> dict:
    tasks, raw = {}, {}
    for rel in TASK_FILES:
        p = ROOT / rel
        tasks[rel] = sha(p)
        for line in p.read_text().splitlines():
            for f in json.loads(line)["files"]:
                fp = (ROOT / f) if not Path(f).is_absolute() else Path(f)
                raw[str(fp.relative_to(ROOT)) if fp.is_relative_to(ROOT) else str(fp)] = sha(fp)
    raw_digest = hashlib.sha256("".join(f"{k}\t{v}\n" for k, v in sorted(raw.items())).encode()).hexdigest()
    scripts = {str(p.relative_to(ROOT)): sha(p) for p in sorted((ROOT / "scripts/eval_v2").glob("*.py"))}
    scripts["scripts/eval_baselines.py"] = sha(ROOT / "scripts/eval_baselines.py")  # C0/C1/C3 SQL tool
    builds = {rel: sha(ROOT / rel) for rel in (
        "data/eval-v2/b1/tasks.adp_build.jsonl", "data/eval-v2/b2/tasks.adp_build.jsonl",
        "data/eval-v2/b3/tasks.adp_build.jsonl") if (ROOT / rel).exists()}
    pkgs = subprocess.run(["uv", "pip", "freeze", "--python", str(ROOT / ".venv/bin/python")], cwd=ROOT,
                          capture_output=True, text=True).stdout
    src_tree = subprocess.run(["git", "rev-parse", "HEAD:src"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    src_dirty = subprocess.run(["git", "status", "--porcelain", "src"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {
        "task_files": tasks,
        "raw_files": {"count": len(raw), "digest": raw_digest},
        "oracle": sha(ROOT / "data/eval-v2/b1/oracle.jsonl"),
        "sol_task_ids": sha(SOL_IDS) if SOL_IDS.exists() else None,
        "scripts": scripts,
        "adp_builds": builds,
        "packages": hashlib.sha256(pkgs.encode()).hexdigest(),
        "pydantic_ai": next((x for x in pkgs.splitlines() if x.startswith("pydantic-ai")), None),
        "unwinnable": sha(ROOT / "data/eval-v2/b1/unwinnable.json"),
        "src_tree": src_tree,
        "src_clean": not src_dirty,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        old = json.loads(OUT.read_text())
        new = manifest()
        diff = [k for k in old if old[k] != new.get(k)]
        diff += [f"scripts:{k}" for k in set(old["scripts"]) | set(new["scripts"]) if old["scripts"].get(k) != new["scripts"].get(k)]
        print("frozen inputs unchanged" if not diff else f"CHANGED: {diff}")
        return 1 if diff else 0
    b1 = [json.loads(line) for line in (ROOT / TASK_FILES[0]).read_text().splitlines()]
    SOL_IDS.write_text("\n".join(sol_subset(b1)) + "\n")
    m = manifest()
    if not m["src_clean"]:
        print("src/ has uncommitted changes; refusing to freeze", file=sys.stderr)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(m, indent=1) + "\n")
    print(f"{OUT}: {len(m['task_files'])} task files, {m['raw_files']['count']} raw files, {len(m['scripts'])} scripts, src {m['src_tree'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
