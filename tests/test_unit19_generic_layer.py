"""Generic layer on mixed research data, without a domain pack: the five problems measured on the DataON
catalyst and 2D-materials pairs (docs/research/17 §3), reproduced on small synthetic files."""

import json
from pathlib import Path

import duckdb
import pyarrow as pa

from bojagi.domains.bio import PACK
from bojagi.intake import source_for
from bojagi.sources import DatasetMeta
from bojagi.structure import header_unit, scan
from bojagi.workspace import Workspace


def _csv(path: Path, header: str, rows: list[str]) -> None:
    path.write_text("\n".join([header, *rows]) + "\n")


def _catalysts(d: Path) -> Path:
    d.mkdir()
    _csv(
        d / "a.csv",
        "ID,Ru,Temp. (°C),Press. (bar),rate",
        [f"A{i},1,{350 + 25 * (i % 4)},{1 + i % 3},{i}" for i in range(12)],
    )
    _csv(
        d / "b.csv",
        "ID,Fe,Co,Temp. (°C),Press. (bar),rate",
        [f"B{i},0.5,0.5,{400 + 25 * (i % 3)},{10 + i % 5},{i}" for i in range(10)],
    )
    _csv(
        d / "c.csv",
        "ID,Fe,Cs,Temp. (°C),Press. (bar),rate",
        [f"C{i},0.4,0.1,0,0,{i}" for i in range(8)],
    )
    return d


def _onboard(tmp_path: Path, src: Path, slug: str):
    ws = Workspace(tmp_path / "ws", PACK)
    r = ws.onboard(
        src, source=source_for("dataon", "CC-BY-4.0", None), slug=slug, meta=DatasetMeta(title=slug)
    )
    return ws, r


def test_filled_block_and_absent_columns_are_reported_with_the_mean_shift(tmp_path: Path) -> None:
    ws, r = _onboard(tmp_path, _catalysts(tmp_path / "cat"), "cat")
    assert r.arl == 1
    temp = next(a for a in r.attention if "Temp. (°C)" in a)
    assert "constant_in_resource" in temp and "c.csv" in temp and "%" in temp
    absent = next(a for a in r.attention if "exist only in some source files" in a)
    assert all(c in absent for c in ("Ru", "Co", "Cs"))
    d = ws.catalog().describe_dataset(r.dataset_id)
    cols = {c.name: c for t in d.tables for c in t.columns}
    assert cols["Temp. (°C)"].unit == "°C" and cols["Press. (bar)"].unit == "bar"
    assert "_source_file" in cols
    assert any("Temp. (°C)" in x and "c.csv" in x for x in d.suspect_values)


def test_each_row_keeps_its_source_file(tmp_path: Path) -> None:
    ws, r = _onboard(tmp_path, _catalysts(tmp_path / "cat"), "cat")
    rows = ws.catalog().query_sql(
        f'SELECT _source_file, count(*) AS n FROM "{r.dataset_id}"."data" GROUP BY 1 ORDER BY 1'
    )
    assert [tuple(x) for x in rows.rows] == [("a.csv", 12), ("b.csv", 10), ("c.csv", 8)]


def test_record_per_file_json_becomes_one_row_per_file(tmp_path: Path) -> None:
    d = tmp_path / "uos"
    d.mkdir()
    for i in range(20):
        rec = {
            "id": f"S{i}",
            "input": {
                "growth_temperature": {
                    "value": "-" if i == 5 else 300 + i,
                    "unit": "°C",
                    "remark": "",
                },
                "duration": {"value": 10 + i, "unit": "min" if i else "s", "remark": ""},
                **{f"f{k}": {"value": k, "unit": "", "remark": ""} for k in range(6)},
            },
            "analysis": {"rheed": {"data": [{"t": 0, "v": 1}, {"t": 1, "v": 2}]}},
        }
        (d / f"S{i}.json").write_text(json.dumps(rec))
    ws, r = _onboard(tmp_path, d, "uos")
    (table,) = ws.catalog().describe_dataset(r.dataset_id).tables
    cols = {c.name: c for c in table.columns}
    assert table.rows == 20
    assert "`input.growth_temperature.unit`" in cols["input.growth_temperature"].description
    assert "input.analysis" not in cols and "analysis.rheed.data" not in cols
    assert any("non_numeric_values" in a and "growth_temperature" in a for a in r.attention)
    assert any("mixed_units" in a and "input.duration" in a for a in r.attention)


def test_a_sentinel_far_from_the_other_values_is_flagged_but_a_zero_inside_them_is_not() -> None:
    t = pa.table(
        {
            "x": [-999.0] * 4 + [float(v) for v in range(10, 60)],
            "y": [0.0] * 14 + [0.1 * v for v in range(40)],
        }
    )
    t = t.append_column(
        "cs", pa.array([0.0] * 20 + [0.5 + 0.01 * v for v in range(34)])
    )  # absent dopant
    kinds = {(f.kind, f.column) for f in scan([t], ["f.csv"])}
    assert ("placeholder_value", "x") in kinds
    assert ("placeholder_value", "y") not in kinds and ("placeholder_value", "cs") not in kinds


def test_header_unit_reads_units_not_labels() -> None:
    assert header_unit("Temp. (°C)") == ("Temp.", "°C")
    assert header_unit("WHSV (mL/g/h)") == ("WHSV", "mL/g/h")
    assert header_unit("NH3 mol fraction (%)") == ("NH3 mol fraction", "%")
    assert header_unit("Sample (A1)") is None and header_unit("Batch (2)") is None


def test_findings_live_in_the_manifest(tmp_path: Path) -> None:
    ws, r = _onboard(tmp_path, _catalysts(tmp_path / "cat"), "cat")
    m = json.loads((ws.store.build_dir(r.build_id) / "manifest.json").read_text())
    kinds = {f["kind"] for f in m["findings"]}
    assert {"constant_in_resource", "absent_in_resource", "unit_in_header"} <= kinds
    con = duckdb.connect()
    path = ws.store.build_dir(r.build_id) / m["tables"][0]["path"]
    assert con.execute(f"SELECT count(*) FROM '{path}' WHERE \"Temp. (°C)\" = 0").fetchone() == (8,)


def test_blank_and_case_duplicate_headers_get_usable_names(tmp_path: Path) -> None:
    f = tmp_path / "pandas_export.csv"
    _csv(f, ",Species,SPECIES,n", [f"{i},a{i},b{i},{i}" for i in range(6)])
    ws, r = _onboard(tmp_path, f, "pd")
    (table,) = ws.catalog().describe_dataset(r.dataset_id).tables
    assert [c.name for c in table.columns][:3] == ["column_1", "Species", "SPECIES_2"]


def test_json_lines_read_as_records(tmp_path: Path) -> None:
    f = tmp_path / "train.json"
    f.write_text("".join(json.dumps({"id": i, "text": f"t{i}", "score": i / 10}) + "\n" for i in range(5)))
    ws, r = _onboard(tmp_path, f, "jl")
    (table,) = ws.catalog().describe_dataset(r.dataset_id).tables
    assert table.rows == 5 and {c.name for c in table.columns} >= {"id", "text", "score"}
