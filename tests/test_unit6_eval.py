"""Eval v0 must not regress: every question that passes in the committed results.json still passes."""

import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "v0" / "results.json"


def _runner():
    spec = importlib.util.spec_from_file_location("eval_run", ROOT / "scripts" / "eval_run.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_eval_v0_status_does_not_regress(onboarded) -> None:
    committed = {i["id"]: i["status"] for i in json.loads(RESULTS.read_text())["items"]}
    res = _runner().run(onboarded[0])
    now = {i["id"]: i for i in res["items"]}
    assert set(now) == set(committed)
    regressed = [q for q, st in committed.items() if st == "pass" and now[q]["status"] != "pass"]
    assert not regressed, regressed
    unexplained = [
        q for q, i in now.items() if i["status"] == "fail" and i["note"] == "UNEXPLAINED"
    ]
    assert not unexplained, unexplained


def test_expected_json_is_what_the_oracle_computes_from_raw() -> None:
    """The oracle (independent of bojagi) and the committed key must agree, else a re-run would silently move keys."""
    if not (ROOT / "data" / "raw" / "tdc").exists():
        pytest.skip("data/raw is absent")
    spec = importlib.util.spec_from_file_location(
        "eval_oracle", ROOT / "scripts" / "eval_oracle.py"
    )
    assert spec and spec.loader
    oracle = importlib.util.module_from_spec(spec)
    cwd = Path.cwd()
    os.chdir(ROOT)  # the oracle reads data/raw relative to the repo root
    try:
        spec.loader.exec_module(oracle)
        built = oracle.build()
    finally:
        os.chdir(cwd)
    committed = json.loads((ROOT / "eval" / "v0" / "expected.json").read_text())
    assert built == committed
