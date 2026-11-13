"""Per-provider cumulative spend ledger (data/eval-v2/spend.json) and the batch gate.

Caps are the budgets of design 23 (OpenAI $100, OpenRouter $150); a batch is refused when
cumulative spend + the batch estimate would pass GATE_FRACTION (80%) of the cap, i.e. $80 and $120.
The ledger is updated after every run under a file lock (several invocations may share it).
"""

import contextlib
import fcntl
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "data" / "eval-v2" / "spend.json"
CAPS = {"openai": 100.0, "openrouter": 150.0}
GATE_FRACTION = 0.8
# Provisional per-run USD estimates until the ledger has observations (set from the 11/12 smoke test).
DEFAULT_EST = {
    "openai:gpt-6-luna": 0.003,  # smoke 11/12: $0.0003 (C0) to $0.0013 (C2) per run on tiny tables
    "openrouter:anthropic/claude-haiku-5.5": 0.006,  # unmeasured: price ratio to luna x ~2
    "openrouter:deepseek/deepseek-v4.1-flash": 0.002,  # unmeasured
    "openai:gpt-6.1-sol": 0.06,  # unmeasured: 20x luna's list price
}
FALLBACK_EST = 0.05


class SpendGate(Exception):
    pass


def provider_of(model: str) -> str:
    p = model.split(":", 1)[0]
    if p not in CAPS:
        raise ValueError(f"unknown provider in {model!r}")
    return p


class Ledger:
    def __init__(self, path: Path | None = None, caps: dict[str, float] | None = None) -> None:
        self.path = path or LEDGER
        self.caps = caps or CAPS

    @contextlib.contextmanager
    def _locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(self.path) + ".lock", "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lk, fcntl.LOCK_UN)

    def _read(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text())
        return {"providers": {p: {"spent_usd": 0.0} for p in self.caps}, "runs": {}}

    def _write(self, d: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, self.path)

    def spent(self, provider: str) -> float:
        with self._locked():
            return float(self._read()["providers"].get(provider, {}).get("spent_usd", 0.0))

    def add(self, model: str, condition: str, usd: float) -> None:
        with self._locked():
            d = self._read()
            prov = d["providers"].setdefault(provider_of(model), {"spent_usd": 0.0})
            prov["spent_usd"] = round(prov["spent_usd"] + usd, 6)
            st = d["runs"].setdefault(f"{model}|{condition}", {"n": 0, "usd": 0.0})
            st["n"] += 1
            st["usd"] = round(st["usd"] + usd, 6)
            self._write(d)

    def per_run_estimate(self, model: str, condition: str) -> float:
        with self._locked():
            st = self._read()["runs"].get(f"{model}|{condition}")
        if st and st["n"] >= 1:
            return st["usd"] / st["n"]
        return DEFAULT_EST.get(model, FALLBACK_EST)

    def limit(self, provider: str) -> float:
        return self.caps[provider] * GATE_FRACTION

    def check_batch(self, jobs: list[tuple[str, str]], max_usd: float | None = None) -> dict[str, float]:
        """`jobs`: (model, condition) per pending run. Refuses (SpendGate) when cumulative + estimate > 80% of a
        provider's cap. The estimate is min(sum of per-run estimates, max_usd) because --max-usd stops the batch.
        Returns the per-provider estimates."""
        est: dict[str, float] = {}
        for model, cond in jobs:
            est[provider_of(model)] = est.get(provider_of(model), 0.0) + self.per_run_estimate(model, cond)
        if max_usd is not None:
            est = {p: min(v, max_usd) for p, v in est.items()}
        for p, e in est.items():
            have = self.spent(p)
            if have + e > self.limit(p):
                raise SpendGate(
                    f"{p}: spent ${have:.2f} + batch estimate ${e:.2f} > ${self.limit(p):.2f} "
                    f"({GATE_FRACTION:.0%} of the ${self.caps[p]:.0f} cap); refusing to start"
                )
        return est
