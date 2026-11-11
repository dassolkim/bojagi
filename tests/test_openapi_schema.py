import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_committed_openapi_is_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location(
        "export_openapi", ROOT / "scripts/export_openapi.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    committed = (ROOT / "ui/openapi.json").read_text()
    assert committed == mod.render(), (
        "run: .venv/bin/python scripts/export_openapi.py && (cd ui && npm run gen:api)"
    )
