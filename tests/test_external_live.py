"""E7: the one live check against a paid API. Excluded from the default run (`-m 'not external'` in pyproject);
run it with `pytest -m external`. Skips when the key is absent. One question, one repeat, a hard $0.50 cap."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bojagi.serve.models import load_env

ROOT = Path(__file__).resolve().parents[1]
MODEL = os.environ.get("AIRT_LIVE_MODEL", "openai:gpt-4o")

pytestmark = pytest.mark.external


def test_one_question_with_an_external_model_leaves_a_costed_record() -> None:
    load_env(ROOT / ".env")
    var = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}[MODEL.split(":")[0]]
    if not os.environ.get(var):
        pytest.skip(f"{var} is not set")
    if not (ROOT / "data" / "raw" / "tdc").exists():
        pytest.skip("data/raw is absent")
    out = subprocess.run(
        [
            *(sys.executable, "scripts/eval_agent.py", "--model", MODEL),
            *("--questions", "S2-03", "--repeat", "1", "--max-usd", "0.5"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
        check=True,
    ).stdout
    path = ROOT / out.strip().splitlines()[-1].removeprefix("wrote ")
    run = json.loads(path.read_text())
    assert run["sink"] == "external" and not any(
        d.startswith("kbds/") for d in run["datasets_visible"]
    )
    assert len(run["records"]) == 1 and run["cost_usd"] > 0 and run["tokens"]["input"] > 0
    assert os.environ[var] not in path.read_text(), "the key never lands in a run file"
