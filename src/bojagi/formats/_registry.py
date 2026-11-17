"""Format handlers: how bytes become Arrow tables. A new format (xlsx, Docling chunks, NetCDF) is one new
`_h_*.py` file holding one class decorated with @register_format. No central if/else, no list to update."""

from pathlib import Path
from typing import ClassVar, Protocol, runtime_checkable
from urllib.parse import urlparse
from urllib.request import url2pathname

import pyarrow as pa
from pydantic import Field

from bojagi._types import Frozen
from bojagi.sources import Resource


class Layout(Frozen):
    """Handler-discovered reading parameters (encoding, delimiter, header rows, JSON record path, sheet).
    Recorded in provenance. Deliberately NOT part of the plan: two files with different encodings share a plan."""

    params: dict[str, str | int | bool] = Field(default_factory=dict)


class TableRef(Frozen):
    """An addressable table inside a resource: one file may hold several (sheets, JSON arrays)."""

    resource: Resource
    format: str
    selector: str = ""  # "" | "sheet:Compounds" | "$.activities[*]"
    layout: Layout = Layout()
    ordered: bool = (
        True  # True: column position is meaningful (CSV). False: keyed fields (JSON objects)
    )


class UnsupportedFormat(Exception): ...


class RowCountMismatch(Exception):
    def __init__(self, ref: "TableRef", expected: int, got: int) -> None:
        super().__init__(
            f"{ref.resource.uri}: expected {expected} physical rows, parser returned {got}"
        )
        self.expected, self.got = expected, got


@runtime_checkable
class FormatHandler(Protocol):
    name: ClassVar[str]

    def sniff(self, head: bytes, uri: str) -> float:
        """Confidence 0..1 from the first 64 KiB and the name. Highest wins; ties are an error, not a guess."""
        ...

    def tables(self, resource: Resource) -> list[TableRef]: ...

    def read(self, ref: TableRef) -> pa.Table:
        """Deterministic. Text formats return every column as string (the plan casts, so type decisions are
        data in the plan, not a sniffer's mood). Structured formats return native types."""
        ...

    def locate(self, ref: TableRef, row: int) -> str:
        """Human-checkable location of a source row, for get_provenance: 'herg.tab:L17', '$.activities[16]'."""
        ...


_HANDLERS: list[FormatHandler] = []


def register_format[C: type](cls: C) -> C:
    _HANDLERS.append(cls())  # type: ignore[call-arg]
    return cls


def _path(resource: Resource) -> Path:
    return Path(url2pathname(urlparse(resource.uri).path))


def _handler(name: str) -> FormatHandler:
    return next(h for h in _HANDLERS if h.name == name)


def open_tables(resource: Resource) -> list[TableRef]:
    head = _path(resource).open("rb").read(65536)
    scored = sorted(((h.sniff(head, resource.uri), h) for h in _HANDLERS), key=lambda t: -t[0])
    if not scored or scored[0][0] < 0.5 or (len(scored) > 1 and scored[0][0] == scored[1][0]):
        raise UnsupportedFormat(f"{resource.uri}: {[(round(s, 2), h.name) for s, h in scored[:3]]}")
    return scored[0][1].tables(resource)


def _unique_names(table: pa.Table) -> pa.Table:
    """Column names a SQL engine and a name-bound plan can use: a blank name (a pandas index column) becomes
    `column_<n>`, and names equal up to case ('Species', 'SPECIES') get a `_<n>` suffix in file order."""
    seen: set[str] = set()
    names: list[str] = []
    for i, n in enumerate(table.column_names):
        base = n.strip() or f"column_{i + 1}"
        name, k = base, 2
        while name.lower() in seen:
            name, k = f"{base}_{k}", k + 1
        seen.add(name.lower())
        names.append(name)
    return table if names == table.column_names else table.rename_columns(names)


def read_table(ref: TableRef) -> pa.Table:
    """Read a table and verify it against the physical-row count the handler recorded in the Layout."""
    table = _unique_names(_handler(ref.format).read(ref))
    expected = ref.layout.params.get("physical_rows")
    if isinstance(expected, int) and table.num_rows != expected:
        raise RowCountMismatch(ref, expected, table.num_rows)
    return table


def locate(ref: TableRef, row: int) -> str:
    return _handler(ref.format).locate(ref, row)
