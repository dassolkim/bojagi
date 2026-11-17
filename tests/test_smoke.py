import duckdb
import polars as pl

import bojagi


def test_version() -> None:
    assert bojagi.__version__


def test_engines_available() -> None:
    con = duckdb.connect()
    con.register("t", pl.DataFrame({"a": [1, 2, 3]}).to_arrow())
    # DuckDB 2.0: relation.fetchone() 제거됨 → fetchall() 사용 (ADR-001 참고)
    assert con.sql("select sum(a) as s from t").fetchall() == [(6,)]
