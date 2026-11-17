"""Write the Plan IR's JSON Schema to docs/design/plan.schema.json (the language-neutral contract, ADR-001 #5).

    .venv/bin/python scripts/export_plan_schema.py

tests/test_plan_schema.py fails when the committed file differs from `render()`.
"""

import json
from pathlib import Path

from bojagi.plan import Plan

OUT = Path(__file__).resolve().parents[1] / "docs" / "design" / "plan.schema.json"


def render() -> str:
    return json.dumps(Plan.model_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(render())
    print(f"wrote {OUT}")
