"""Typed access to pyarrow.compute.

pyarrow generates its compute functions at import time, so pyright cannot see `pc.is_null` and friends.
Calling them by name through `call_function` (statically declared) keeps the rest of the code fully checked
without a blanket ignore.
"""

from typing import Any

import pyarrow as pa
import pyarrow.compute as pc


def call(name: str, *args: Any) -> Any:
    return pc.call_function(name, list(args))


def count_nulls_or_empty(col: pa.ChunkedArray) -> int:
    """Cells that are null, or (for string columns) the empty string."""
    empty = call("is_null", col)
    if pa.types.is_string(col.type):
        empty = call("or_kleene", empty, call("coalesce", call("equal", col, ""), False))
    return int(call("sum", empty.cast(pa.int64())).as_py() or 0)
