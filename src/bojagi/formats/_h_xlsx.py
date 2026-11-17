"""XLSX. One table per non-empty sheet, every cell read as text, the header row found by shape.

Exports from Korean portals put title rows, a blank row and a footer note around the table. None of that is data
and none of it is structure, so it is a Layout matter: the handler finds the header, keeps the data block and
records which rows it set aside (and their text) in the Layout, which provenance stores. The plan is untouched,
so a file with a title block and one without share a plan.

Header rule. A row's width is the column of its last non-empty cell. M is the modal width of the sheet's rows
(a data row is usually sparser than its header, so the header may be wider than M). The header is the first row
whose width is within [0.9 M, 1.25 M], that is mostly filled, and that is followed by a row of M-like width.
Trailing rows that hold almost nothing (a footer note) are set aside; blank rows between data rows stay as
all-null rows so that row numbers keep mapping one to one onto Excel rows.
"""

from collections import Counter
from pathlib import Path
from typing import Any, ClassVar

import pyarrow as pa
from openpyxl import load_workbook

from bojagi.formats._registry import Layout, TableRef, UnsupportedFormat, _path, register_format
from bojagi.sources import Resource

_BAND = (0.9, 1.25)
_HEADER_FILL = 0.8  # share of the header's width that must hold text
_NOTE_FILL = 0.2  # a trailing row filled less than this share of M is a note, not data
_NOTE_CHARS = 300


def _text(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    s = str(v)
    return s if s.strip() else None


def _width(row: tuple[str | None, ...]) -> int:
    return max((i + 1 for i, v in enumerate(row) if v is not None), default=0)


def _filled(row: tuple[str | None, ...]) -> int:
    return sum(v is not None for v in row)


def _sheet_rows(
    path, sheet: str, lo: int = 1, hi: int | None = None
) -> list[tuple[str | None, ...]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[sheet]
        return [
            tuple(_text(v) for v in r)
            for r in ws.iter_rows(min_row=lo, max_row=hi, values_only=True)
        ]
    finally:
        wb.close()


def _ranges(rows: list[int]) -> str:
    out: list[str] = []
    for r in rows:
        if out and int(out[-1].split("-")[-1]) == r - 1:
            out[-1] = f"{out[-1].split('-')[0]}-{r}"
        else:
            out.append(str(r))
    return ",".join(out)


def _find_header(rows: list[tuple[str | None, ...]]) -> tuple[int, int] | None:
    """(0-based header index, modal width M), or None when the sheet has no table-shaped block."""
    widths = [_width(r) for r in rows]
    counted = Counter(w for w in widths if w > 1)
    if not counted:
        return None
    top = max(counted.values())
    m = max(w for w, n in counted.items() if n == top)  # on a tie the wider shape is the table
    lo, hi = _BAND[0] * m, _BAND[1] * m
    for i, r in enumerate(rows[:-1]):
        header_like = lo <= widths[i] <= hi and _filled(r) >= _HEADER_FILL * widths[i]
        if header_like and lo <= widths[i + 1] <= hi:
            return i, m
    return None


@register_format
class XlsxHandler:
    name: ClassVar[str] = "xlsx"

    def sniff(self, head: bytes, uri: str) -> float:
        if not head.startswith(b"PK\x03\x04"):
            return 0.0
        if uri.lower().endswith((".xlsx", ".xlsm")):
            return 0.95
        return 0.6 if b"xl/" in head else 0.0

    def tables(self, resource: Resource) -> list[TableRef]:
        path = _path(resource)
        refs = []
        for sheet in self._sheets(path):
            rows = self._rows(path, sheet)
            found = _find_header(rows)
            if found is None:
                continue
            h, m = found
            end = len(rows)
            while end > h + 1 and _filled(rows[end - 1]) < max(2, _NOTE_FILL * m):
                end -= 1
            header = rows[h]
            dropped = [*range(1, h + 1), *range(end + 1, len(rows) + 1)]
            notes = " | ".join(v for i in dropped for v in rows[i - 1] if v is not None)[
                :_NOTE_CHARS
            ]
            params: dict[str, str | int | bool] = {
                "sheet": sheet,
                "header_row": h + 1,
                "first_data_row": h + 2,
                "last_data_row": end,
                "n_columns": _width(header),
                "physical_rows": end - h - 1,
            }
            if dropped:
                params["dropped_rows"] = _ranges(dropped)
                params["dropped_text"] = notes
            refs.append(
                TableRef(
                    resource=resource,
                    format=self.name,
                    selector=f"sheet:{sheet}",
                    layout=Layout(params=params),
                    ordered=True,
                )
            )
        if not refs:
            raise UnsupportedFormat(f"{resource.uri}: no sheet holds a table")
        return refs

    def read(self, ref: TableRef) -> pa.Table:
        p = ref.layout.params
        path, sheet = _path(ref.resource), str(p["sheet"])
        header_row, last = int(p["header_row"]), int(p["last_data_row"])
        n = int(p["n_columns"])
        rows = self._rows(path, sheet, header_row, last)
        names: list[str] = []
        for i, v in enumerate(rows[0][:n] + (None,) * (n - len(rows[0]))):
            base = (v or "").strip() or f"col_{i + 1}"
            names.append(base if base not in names else f"{base}.{i + 1}")
        data = [(r + (None,) * n)[:n] for r in rows[1:]]
        cols = {
            name: pa.array([r[i] for r in data], type=pa.string()) for i, name in enumerate(names)
        }
        return pa.table(cols)

    def locate(self, ref: TableRef, row: int) -> str:
        return f"{ref.layout.params['sheet']}!row {int(ref.layout.params['first_data_row']) + row}"

    def _sheets(self, path: Path) -> list[str]:
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            return list(wb.sheetnames)
        finally:
            wb.close()

    def _rows(
        self, path: Path, sheet: str, lo: int = 1, hi: int | None = None
    ) -> list[tuple[str | None, ...]]:
        return _sheet_rows(path, sheet, lo, hi)


@register_format
class XlsHandler(XlsxHandler):
    """Legacy binary Excel (BIFF, .xls). Same header rule and Layout as xlsx; only the cell source differs."""

    name: ClassVar[str] = "xls"

    def sniff(self, head: bytes, uri: str) -> float:
        if not head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):  # OLE2 compound file
            return 0.0
        return 0.95 if uri.lower().endswith(".xls") else 0.6

    def _sheets(self, path: Path) -> list[str]:
        import xlrd

        return list(xlrd.open_workbook(str(path), on_demand=True).sheet_names())

    def _rows(
        self, path: Path, sheet: str, lo: int = 1, hi: int | None = None
    ) -> list[tuple[str | None, ...]]:
        import xlrd

        wb = xlrd.open_workbook(str(path), on_demand=True)
        ws = wb.sheet_by_name(sheet)
        end = ws.nrows if hi is None else min(hi, ws.nrows)
        out = []
        for r in range(lo - 1, end):
            row = []
            for c in ws.row(r):
                v = c.value
                if c.ctype == xlrd.XL_CELL_DATE:
                    v = xlrd.xldate.xldate_as_datetime(float(v), wb.datemode)
                elif c.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
                    v = None
                row.append(_text(v))
            out.append(tuple(row))
        return out
