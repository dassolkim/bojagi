"""C1: the deterministic generic profile block (design 23 5.2). Computed over the same DuckDB tables the C0 agent
queries: per table the row count; per column the inferred type, non-null count, distinct count, min/max/mean/median,
the numeric-cast failures of a text column (count and up to 5 examples), the top 5 values with frequency and a
header-unit warning. No bojagi rule (no sentinel detection, no unit parser) and no LLM.

ydata-profiling (minimal mode) is used only when installed and `prefer_ydata`; any failure falls back to this
implementation. It is not installed in this repo's venv, so the own implementation is what runs.
"""

import re

import duckdb

UNIT_HEADER = re.compile(
    r"[\(\[\{]\s*[^)\]}]{1,12}\s*[\)\]}]|[_ ](pct|percent|kg|g|mg|ug|cm|mm|m|km|s|ms|min|hr|h|c|f|k|usd|krw|eur)$|%",
    re.I,
)
NUMERIC = {"TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "FLOAT", "DOUBLE"}


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _num(x: object) -> str:
    if isinstance(x, float):
        return f"{x:.6g}"
    return str(x)


def profile_tables(con: duckdb.DuckDBPyConnection, tables: list[str]) -> str:
    cur = con.cursor()
    out = ["## Data profile (generated automatically from the loaded tables)"]
    for t in tables:
        n = cur.execute(f"SELECT count(*) FROM {_q(t)}").fetchone()[0]  # type: ignore[index]
        cols = cur.execute(
            "SELECT column_name, data_type FROM duckdb_columns() WHERE table_name = ? ORDER BY column_index",
            [t],
        ).fetchall()
        out.append(f"\n### Table `{t}`: {n} rows, {len(cols)} columns")
        for c, typ in cols:
            q = _q(c)
            base = typ.split("(")[0].upper()
            nn, nd = cur.execute(f"SELECT count({q}), count(DISTINCT {q}) FROM {_q(t)}").fetchone()  # type: ignore[misc]
            line = [f"- `{c}` ({typ}): non-null {nn}/{n}, distinct {nd}"]
            if base in NUMERIC or base.startswith("DECIMAL"):
                mn, mx, mean, med = cur.execute(
                    f"SELECT min({q}), max({q}), avg({q}), median({q}) FROM {_q(t)}"
                ).fetchone()  # type: ignore[misc]
                line.append(f"min {_num(mn)}, max {_num(mx)}, mean {_num(mean)}, median {_num(med)}")
            elif base == "VARCHAR":
                bad = cur.execute(
                    f"SELECT count(*), list(DISTINCT {q} ORDER BY {q})[:5] FROM {_q(t)} "
                    f"WHERE {q} IS NOT NULL AND TRY_CAST({q} AS DOUBLE) IS NULL"
                ).fetchone()  # type: ignore[misc]
                if nn and bad[0] == nn:
                    line.append("numeric cast: no value parses (text column)")
                else:
                    ex = ", ".join(repr(v) for v in bad[1] or [])
                    line.append(f"numeric-cast failures {bad[0]}" + (f" (e.g. {ex})" if ex else ""))
            else:
                mn, mx = cur.execute(f"SELECT min({q}), max({q}) FROM {_q(t)}").fetchone()  # type: ignore[misc]
                line.append(f"min {mn}, max {mx}")
            top = cur.execute(
                f"SELECT {q}, count(*) c FROM {_q(t)} WHERE {q} IS NOT NULL "
                f"GROUP BY 1 ORDER BY c DESC, 1 LIMIT 5"
            ).fetchall()
            line.append("top: " + ", ".join(f"{v!r} x{k}" for v, k in top))
            if UNIT_HEADER.search(c):
                line.append("header looks like it carries a unit")
            out.append("; ".join(line))
    return "\n".join(out)


def ydata_block(df_by_table: dict) -> str | None:  # pragma: no cover - ydata-profiling is not installed
    try:
        from ydata_profiling import ProfileReport  # type: ignore[import-not-found]
    except Exception:
        return None
    try:
        out = ["## Data profile (ydata-profiling, minimal mode)"]
        for t, df in df_by_table.items():
            desc = ProfileReport(df, minimal=True, correlations=None).get_description()
            out.append(f"\n### Table `{t}`: {desc.table['n']} rows")
            for name, v in desc.variables.items():
                keys = ("type", "n_missing", "n_distinct", "min", "max", "mean", "50%")
                out.append(f"- `{name}`: " + ", ".join(f"{k} {v[k]}" for k in keys if k in v))
        return "\n".join(out)
    except Exception:
        return None
