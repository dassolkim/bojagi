"""Ablation conditions for the L5 eval: the same questions, model and SQL engine, with less of the ADP.

    raw     one table per source file as delivered: DuckDB type inference, a JSON page's record array
            unnested, nothing else (no units, compound identity, dedupe or conformed views)
    tables  the ADP's tables and conformed views under the same SQL names as the full catalog, but no
            descriptions, units, caveats, examples, skill cards, domain instructions, query repair or provenance
    full    the bojagi catalog as served (not here: `bojagi serve`)

raw -> tables isolates the transformation; tables -> full isolates the semantic layer and agent interface.
Both baselines expose the same two tools from the same code, over an in-memory DuckDB whose file system is
closed after loading. Serve one over MCP stdio:

    python scripts/eval_baselines.py raw --root .airt --for-model openai:gpt-6-luna
"""

import argparse
import json
from pathlib import Path
from urllib.parse import unquote, urlparse

import duckdb
import pandas as pd

from bojagi._types import Frozen
from bojagi.serve._catalog import Catalog, QueryRejected, QueryResult

CONDITIONS = ("raw", "tables", "full")
MAX_ROWS = 200
INSTRUCTIONS = (
    "SQL over the loaded tables (DuckDB dialect). list_tables shows every table with its columns, types and row "
    "count; query_sql runs one read-only SELECT."
)
SYSTEM = "Answer questions about the data with the tools."


class Column(Frozen):
    name: str
    type: str


class TableInfo(Frozen):
    name: str
    kind: str  # table | view
    rows: int
    columns: tuple[Column, ...]


class PlainSql:
    """`list_tables` and `query_sql` over a loaded DuckDB, with the catalog's read-only guard and nothing else."""

    def __init__(self, con: duckdb.DuckDBPyConnection) -> None:
        self.con = con

    def tools(self) -> dict:
        return {"list_tables": self.list_tables, "query_sql": self.query_sql}

    def list_tables(self) -> list[TableInfo]:
        """Every table and view with its columns, types and row count."""
        cur = self.con.cursor()
        rels = cur.execute(
            "SELECT schema_name, table_name, 'table' FROM duckdb_tables() WHERE NOT internal "
            "UNION ALL SELECT schema_name, view_name, 'view' FROM duckdb_views() WHERE NOT internal "
            "ORDER BY 1, 2"
        ).fetchall()
        out = []
        for schema, name, kind in rels:
            ref = f'"{name}"' if schema == "main" else f'"{schema}"."{name}"'
            cols = cur.execute(
                "SELECT column_name, data_type FROM duckdb_columns() WHERE schema_name = ? "
                "AND table_name = ? ORDER BY column_index",
                [schema, name],
            ).fetchall()
            n = cur.execute(f"SELECT count(*) FROM {ref}").fetchone()
            out.append(
                TableInfo(
                    name=ref,
                    kind=kind,
                    rows=int(n[0]) if n else 0,
                    columns=tuple(Column(name=c, type=t) for c, t in cols),
                )
            )
        return out

    def query_sql(self, sql: str, *, max_rows: int = MAX_ROWS) -> QueryResult:
        """One read-only SELECT (DuckDB dialect). The result is capped at `max_rows`."""
        max_rows = max(1, min(max_rows, 10_000))  # the same clamp as bojagi's query_sql (serve/_catalog.py)
        cur = self.con.cursor()
        try:
            stmts = cur.extract_statements(sql)
        except duckdb.Error as e:
            raise QueryRejected(f"the SQL does not parse: {str(e).splitlines()[0]}") from e
        if len(stmts) != 1 or stmts[0].type != duckdb.StatementType.SELECT:
            raise QueryRejected("exactly one SELECT statement is allowed")
        body = stmts[0].query.strip().rstrip(";")
        run = f"SELECT * FROM (\n{body}\n) LIMIT {max_rows + 1}"
        try:
            res = cur.execute(run)
            cols = tuple(d[0] for d in (res.description or ()))
            fetched = res.fetchall()
        except duckdb.Error as e:
            raise QueryRejected(f"the query failed: {str(e).splitlines()[0]}") from e
        return QueryResult(
            columns=cols,
            rows=tuple(tuple(_plain(v) for v in r) for r in fetched[:max_rows]),
            truncated=len(fetched) > max_rows,
            sql_run=run,
        )


def _plain(v):
    return v if v is None or isinstance(v, int | float | str | bool) else str(v)


def _lock(con: duckdb.DuckDBPyConnection) -> duckdb.DuckDBPyConnection:
    con.execute("SET enable_external_access=false")
    con.execute("SET lock_configuration=true")
    return con


def _records(path: Path) -> list[dict]:
    """A JSON file's records: the top-level list, or the one list of objects under a top-level key."""
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return data
    lists = [v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
    if len(lists) != 1:
        raise ValueError(f"{path}: no single record array")
    return lists[0]


def _flat(df: pd.DataFrame) -> pd.DataFrame:
    for c in df.columns:
        if df[c].map(lambda v: isinstance(v, list | dict)).any():
            df[c] = df[c].map(lambda v: json.dumps(v) if isinstance(v, list | dict) else v)
    return df


def raw_backend(catalog: Catalog) -> PlainSql:
    """One table per visible dataset, named after it (`chembl_CHEMBL240_IC50`), loaded from its source files."""
    con = duckdb.connect(":memory:")
    for ds, adp in sorted(catalog.datasets.items()):
        files = sorted(
            {Path(unquote(urlparse(r.ref.resource.uri).path)) for r in adp.provenance.resources}
        )
        name = ds.replace("/", "_")
        if all(f.suffix in (".json", ".xlsx") for f in files):
            df = _flat(
                pd.concat([pd.read_excel(f) for f in files])
                if files[0].suffix == ".xlsx"
                else pd.DataFrame([rec for f in files for rec in _records(f)])
            )
            con.register("_df", df)
            con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM _df')
            con.unregister("_df")
        else:
            paths = ", ".join(f"'{f}'" for f in files)
            con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM read_csv([{paths}])')
    return PlainSql(_lock(con))


def tables_backend(catalog: Catalog) -> PlainSql:
    """The catalog's own loaded DuckDB: same tables, views and SQL names as `full`."""
    return PlainSql(catalog._db())  # already locked by the catalog


def backend(condition: str, catalog: Catalog) -> PlainSql | Catalog:
    if condition == "raw":
        return raw_backend(catalog)
    if condition == "tables":
        return tables_backend(catalog)
    return catalog


def main() -> None:
    from mcp.server.mcpserver import MCPServer

    from bojagi.domains.bio import PACK
    from bojagi.serve.mcp import _expose
    from bojagi.serve.models import ModelSpec
    from bojagi.workspace import Workspace

    ap = argparse.ArgumentParser()
    ap.add_argument("condition", choices=("raw", "tables"))
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--for-model")
    args = ap.parse_args()
    sink = ModelSpec.parse(args.for_model).sink if args.for_model else None
    sql = backend(args.condition, Workspace(args.root, pack=PACK).catalog(sink=sink))
    assert isinstance(sql, PlainSql)
    server = MCPServer(f"airt-{args.condition}", instructions=INSTRUCTIONS)
    for name, fn in sql.tools().items():
        server.tool(name=name)(_expose(fn))
    server.run()


if __name__ == "__main__":
    main()
