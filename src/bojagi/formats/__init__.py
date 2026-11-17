"""Format knowledge. Public: open_tables, read_table, locate, register_format, FormatHandler, TableRef, Layout.

Built-in handlers are discovered by module name (`_h_*.py`); third parties use the `bojagi.formats` entry-point group.
"""

import importlib
import pkgutil
from importlib.metadata import entry_points

from bojagi.formats._registry import (
    FormatHandler,
    Layout,
    RowCountMismatch,
    TableRef,
    UnsupportedFormat,
    locate,
    open_tables,
    read_table,
    register_format,
)

for _m in pkgutil.iter_modules(__path__):
    if _m.name.startswith("_h_"):
        importlib.import_module(f"{__name__}.{_m.name}")
for _ep in entry_points(group="bojagi.formats"):
    _ep.load()

__all__ = [
    "FormatHandler",
    "Layout",
    "RowCountMismatch",
    "TableRef",
    "UnsupportedFormat",
    "locate",
    "open_tables",
    "read_table",
    "register_format",
]
