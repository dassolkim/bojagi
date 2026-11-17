"""xlsx handler: header by shape, notes set aside and recorded, locator = sheet + Excel row."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from bojagi.domains.bio import PACK
from bojagi.formats import locate, open_tables, read_table
from bojagi.sources import resolve_local

ROOT = Path(__file__).resolve().parents[1]
SYNTH = ROOT / "data" / "synthetic" / "kcode"


def _book(path: Path, sheets: dict[str, list[list]]) -> Path:
    wb = Workbook()
    wb.remove(wb.active)  # type: ignore[arg-type]
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)
    return path


def _refs(path: Path):
    return open_tables(resolve_local(path, PACK.source("kbds")).resources[0])


def test_header_below_titles_and_footer_set_aside(tmp_path: Path) -> None:
    head = ["id", "name", "value", "unit"]
    rows = [[f"r{i}", f"n{i}", i * 1.5, "nM"] for i in range(30)]
    p = _book(
        tmp_path / "t.xlsx",
        {"S": [["Title"], ["when"], [], head, *rows, [], ["note: see terms"]]},
    )
    (ref,) = _refs(p)
    lay = ref.layout.params
    assert (lay["header_row"], lay["first_data_row"], lay["last_data_row"]) == (4, 5, 34)
    assert lay["dropped_rows"] == "1-3,35-36" and "note: see terms" in str(lay["dropped_text"])
    t = read_table(ref)
    assert t.column_names == head and t.num_rows == 30
    assert t.column("value")[1].as_py() == "1.5" and t.column("value")[2].as_py() == "3"
    assert locate(ref, 0) == "S!row 5" and locate(ref, 29) == "S!row 34"


def test_sparse_data_rows_do_not_hide_a_wider_header(tmp_path: Path) -> None:
    head = [f"c{i}" for i in range(10)]
    rows = [[f"a{i}", None, None, "x", None, None, None, "y", None, None] for i in range(20)]
    (ref,) = _refs(_book(tmp_path / "s.xlsx", {"S": [head, *rows]}))
    assert ref.layout.params["header_row"] == 1 and "dropped_rows" not in ref.layout.params
    assert read_table(ref).num_rows == 20


def test_blank_row_inside_the_data_stays_so_row_numbers_map_to_excel(tmp_path: Path) -> None:
    rows = [
        ["a", "b"],
        *([[str(i), "x"] for i in range(5)]),
        [],
        *([[str(i), "y"] for i in range(5)]),
    ]
    (ref,) = _refs(_book(tmp_path / "b.xlsx", {"S": rows}))
    t = read_table(ref)
    assert t.num_rows == 11 and t.column("a")[5].as_py() is None
    assert locate(ref, 6) == "S!row 8"


def test_one_ref_per_table_sheet(tmp_path: Path) -> None:
    tab = [["a", "b"], *([[str(i), "x"] for i in range(4)])]
    refs = _refs(_book(tmp_path / "m.xlsx", {"One": tab, "Empty": [], "Two": tab}))
    assert [r.selector for r in refs] == ["sheet:One", "sheet:Two"]


@pytest.mark.skipif(not SYNTH.exists(), reason="synthetic KCODE files absent")
def test_synthetic_plain_and_titled_give_the_same_table() -> None:
    a, b = (_refs(SYNTH / f"profiling_synth{s}.xlsx")[0] for s in ("", "_titled"))
    assert a.layout.params["header_row"] == 1 and b.layout.params["header_row"] == 4
    assert b.layout.params["dropped_rows"] == "1-3,479-480"
    assert read_table(a).equals(read_table(b)) and read_table(a).num_rows == 474
