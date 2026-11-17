"""Write the HTTP API's OpenAPI document to ui/openapi.json (the contract the web app's TypeScript types come from).

    .venv/bin/python scripts/export_openapi.py && (cd ui && npm run gen:api)

The schema depends on code only, so an empty workspace gives the same document as a populated one.
tests/test_openapi_schema.py fails when the committed file differs from `render()`.
"""

import json
import tempfile
from pathlib import Path

from bojagi.domains.bio import PACK
from bojagi.serve.http import build_app
from bojagi.workspace import Workspace

OUT = Path(__file__).resolve().parents[1] / "ui" / "openapi.json"


def render() -> str:
    with tempfile.TemporaryDirectory() as tmp:
        app = build_app(Workspace(Path(tmp) / ".airt", pack=PACK).catalog())
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(render())
    print(f"wrote {OUT}")
