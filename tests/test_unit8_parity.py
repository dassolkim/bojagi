"""L4 path parity: the Python Catalog, the MCP server (in-process client) and the HTTP API (ASGI transport) are three
adapters over one tool registry. For a fixed table of calls they must return the same result and the same error text.
This is the guard that the paths cannot drift."""

import asyncio
import inspect
import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest
from mcp.client import Client
from pydantic import TypeAdapter

from bojagi.serve import AgentError, Catalog
from bojagi.serve.http import build_app
from bojagi.serve.mcp import build_server

ROOT = Path(__file__).resolve().parents[1]
TDC = ROOT / "data" / "raw" / "tdc"

pytestmark = pytest.mark.skipif(not TDC.exists(), reason="data/raw is absent")

CH = "chembl/CHEMBL240_IC50"
MCP_ERROR_PREFIX = "Error executing tool "  # framing added by the MCP SDK, not by bojagi

# (case id, tool, arguments). Every tool has successes and failures; the failures are the sandbox refusals
# and the unknown ids an agent will actually hit.
CASES: list[tuple[str, str, dict[str, Any]]] = [
    ("search-herg", "search_datasets", {"query": "hERG inhibition"}),
    ("search-limit", "search_datasets", {"query": "hERG IC50", "limit": 2}),
    ("search-none", "search_datasets", {"query": "quantum chromodynamics"}),
    ("describe-chembl", "describe_dataset", {"dataset_id": CH}),
    ("describe-tdc", "describe_dataset", {"dataset_id": "tdc/herg"}),
    ("describe-unknown", "describe_dataset", {"dataset_id": "nope/none"}),
    ("sql-count", "query_sql", {"sql": f'SELECT count(*) AS n FROM "{CH}".measurement'}),
    (
        "sql-view",
        "query_sql",
        {
            "sql": "SELECT dataset_id, count(*) n, count(value) with_value FROM measurement GROUP BY 1 ORDER BY 1"
        },
    ),
    (
        "sql-null-value",
        "query_sql",
        {
            "sql": f'SELECT relation, activity_comment, count(*) n FROM "{CH}".measurement '
            "WHERE value IS NULL GROUP BY 1, 2 ORDER BY n DESC, 2"
        },
    ),
    (
        "sql-truncated",
        "query_sql",
        {"sql": "SELECT record_id FROM measurement ORDER BY dataset_id, record_id", "max_rows": 3},
    ),
    ("sql-read-file", "query_sql", {"sql": "SELECT * FROM read_csv('/etc/passwd')"}),
    ("sql-two-statements", "query_sql", {"sql": "SELECT 1; SELECT 2"}),
    ("sql-ddl", "query_sql", {"sql": "CREATE TABLE t AS SELECT 1"}),
    ("sql-attach", "query_sql", {"sql": "ATTACH '/tmp/x.db' AS x"}),
    ("sql-set", "query_sql", {"sql": "SET enable_external_access=true"}),
    ("sql-parse-error", "query_sql", {"sql": "SELEC 1"}),
    ("sql-unknown-table", "query_sql", {"sql": "SELECT * FROM no_such_table"}),
    ("retrieve-none", "retrieve", {"query": "hERG"}),
    ("retrieve-unknown-dataset", "retrieve", {"query": "hERG", "dataset_id": "nope/none"}),
    (
        "prov-chembl",
        "get_provenance",
        {"dataset_id": CH, "table": "measurement", "record_id": "305156"},
    ),
    (
        "prov-tdc",
        "get_provenance",
        {"dataset_id": "tdc/herg", "table": "measurement", "record_id": "row:0"},
    ),
    (
        "prov-unknown-dataset",
        "get_provenance",
        {"dataset_id": "nope/none", "table": "measurement", "record_id": "1"},
    ),
    (
        "prov-unknown-table",
        "get_provenance",
        {"dataset_id": CH, "table": "nope", "record_id": "1"},
    ),
    (
        "prov-unknown-record",
        "get_provenance",
        {"dataset_id": CH, "table": "measurement", "record_id": "no-such-id"},
    ),
]
ERRORS = {
    "describe-unknown",
    "sql-read-file",
    "sql-two-statements",
    "sql-ddl",
    "sql-attach",
    "sql-set",
    "sql-parse-error",
    "sql-unknown-table",
    "prov-unknown-dataset",
    "prov-unknown-table",
    "prov-unknown-record",
}


def _python(cat: Catalog, tool: str, args: dict) -> dict:
    fn = cat.tools()[tool]
    try:
        out = fn(**args)
    except AgentError as e:
        return {"error": str(e)}
    ret = inspect.signature(fn).return_annotation
    return {"ok": TypeAdapter(ret).dump_python(out, mode="json")}


async def _mcp(cat: Catalog) -> dict[str, dict]:
    out = {}
    async with Client(build_server(cat)) as client:
        for cid, tool, args in CASES:
            r = await client.call_tool(tool, args)
            if r.is_error:
                text = r.content[0].model_dump()["text"]
                prefix = f"{MCP_ERROR_PREFIX}{tool}: "
                assert text.startswith(prefix), text
                out[cid] = {"error": text.removeprefix(prefix)}
            else:
                sc = r.structured_content
                assert sc is not None, cid
                out[cid] = {"ok": sc["result"] if set(sc) == {"result"} else sc}
    return out


async def _http(cat: Catalog) -> dict[str, dict]:
    out = {}
    transport = httpx.ASGITransport(app=build_app(cat))
    async with httpx.AsyncClient(transport=transport, base_url="http://airt.test") as client:
        for cid, tool, args in CASES:
            r = await client.post(f"/tools/{tool}", json=args)
            if r.status_code == 400:
                out[cid] = {"error": r.json()["error"]}
            else:
                assert r.status_code == 200, (cid, r.status_code, r.text)
                out[cid] = {"ok": r.json()}
    return out


@pytest.fixture(scope="module")
def paths(onboarded) -> dict[str, dict[str, dict]]:
    cat: Catalog = onboarded[0].catalog()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return {
        "python": {cid: _python(cat, tool, args) for cid, tool, args in CASES},
        "mcp": asyncio.run(_mcp(cat)),
        "http": asyncio.run(_http(cat)),
    }


def _norm(x: dict) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


@pytest.mark.parametrize("cid", [c for c, *_ in CASES])
def test_the_three_paths_agree(paths, cid: str) -> None:
    py, mcp, http = (_norm(paths[p][cid]) for p in ("python", "mcp", "http"))
    assert py == mcp == http


@pytest.mark.parametrize("cid", [c for c, *_ in CASES])
def test_failures_are_failures_on_every_path_and_successes_succeed(paths, cid: str) -> None:
    kinds = {p: next(iter(paths[p][cid])) for p in paths}
    want = "error" if cid in ERRORS else "ok"
    assert set(kinds.values()) == {want}, kinds


def test_refusals_say_why_and_the_data_cases_are_not_empty(paths) -> None:
    py = paths["python"]
    assert "disabled" in py["sql-read-file"]["error"]
    assert "exactly one SELECT" in py["sql-two-statements"]["error"]
    assert "only SELECT" in py["sql-ddl"]["error"]
    assert "unknown dataset" in py["describe-unknown"]["error"]
    assert py["search-herg"]["ok"][0]["dataset_id"] == "tdc/herg"
    assert py["sql-view"]["ok"]["rows"] and py["sql-truncated"]["ok"]["truncated"] is True
    assert py["prov-chembl"]["ok"]["location"].startswith("page_")


def test_every_tool_is_exposed_by_every_adapter_with_the_same_arguments(onboarded) -> None:
    cat: Catalog = onboarded[0].catalog()
    tools = cat.tools()

    async def listing():
        async with Client(build_server(cat)) as client:
            return {t.name: t.input_schema for t in (await client.list_tools()).tools}

    mcp_schemas = asyncio.run(listing())
    openapi = build_app(cat).openapi()
    assert set(mcp_schemas) == set(tools)
    assert {p.removeprefix("/tools/") for p in openapi["paths"] if p.startswith("/tools/")} == set(
        tools
    )
    schemas = openapi["components"]["schemas"]
    for name in tools:
        ref = openapi["paths"][f"/tools/{name}"]["post"]["requestBody"]["content"][
            "application/json"
        ]["schema"]["$ref"]
        http_schema = schemas[ref.rsplit("/", 1)[1]]
        assert set(http_schema["properties"]) == set(mcp_schemas[name]["properties"]), name
        assert set(http_schema.get("required", [])) == set(mcp_schemas[name].get("required", []))
    assert {"/datasets", "/datasets/{dataset_id}", "/report", "/healthz"} <= set(openapi["paths"])


def test_operator_endpoints(onboarded) -> None:
    cat: Catalog = onboarded[0].catalog()

    async def go():
        transport = httpx.ASGITransport(app=build_app(cat))
        async with httpx.AsyncClient(transport=transport, base_url="http://airt.test") as c:
            return (
                await c.get("/healthz"),
                await c.get("/datasets"),
                await c.get(f"/datasets/{CH}"),
                await c.get("/datasets/nope/none"),
                await c.get("/report"),
                await c.post("/tools/query_sql", json={"sql": "SELECT 1", "typo": 1}),
            )

    health, listing, detail, missing, report, extra = asyncio.run(go())
    assert health.json()["status"] == "ok" and health.json()["datasets"] == 6
    assert {d["dataset_id"] for d in listing.json()} == set(cat.datasets)
    d = detail.json()
    assert d["summary"]["arl"] == 3 and d["arl"]["name"] == "L3_TRUSTED"
    assert d["dictionary"]["tables"][1]["name"] == "measurement" and "attention" in d
    assert d["attention"] == list(cat.attention(CH))
    assert missing.status_code == 400 and "unknown dataset" in missing.json()["error"]
    assert report.json()["datasets"] == 6
    assert extra.status_code == 422  # unknown argument names are refused, not ignored
