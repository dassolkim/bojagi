import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_committed_plan_schema_is_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location(
        "export_plan_schema", ROOT / "scripts/export_plan_schema.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    committed = (ROOT / "docs/design/plan.schema.json").read_text()
    assert committed == mod.render(), "run: .venv/bin/python scripts/export_plan_schema.py"
