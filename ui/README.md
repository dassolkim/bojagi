# airt web UI

Next.js (App Router, static export) client of the FastAPI HTTP API. The build is committed to `src/airt/web/`, so `airt serve --http` needs no Node.

- Develop: `airt serve --http` in one shell, `cd ui && npm install && npm run dev` in another. Open http://localhost:3000/ui/. Dev rewrites proxy API routes to `AIRT_API` (default http://127.0.0.1:8765).
- Dev URLs have no `.html` (`/ui/sql`); the exported files are `sql.html` etc.
- Ship: `npm run build:airt` (builds, then replaces `src/airt/web/`). Commit the result.
- API types: after changing the server, `.venv/bin/python scripts/export_openapi.py && (cd ui && npm run gen:api)`. `tests/test_openapi_schema.py` fails if `ui/openapi.json` is stale.
