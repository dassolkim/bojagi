"""JSON documents holding an array of record objects (ChEMBL REST pages, most open-data APIs)."""

import json
from typing import Any, ClassVar

import pyarrow as pa

from bojagi.formats._registry import Layout, TableRef, _path, register_format
from bojagi.sources import Resource

ROOT = "$"  # selector of the document-as-one-record table
ROOT_PATH = "$@record"  # its record_path; "$" is already the path of a top-level array
LEAF_KEYS = frozenset({"value", "unit", "remark", "note", "uncertainty", "error"})
MIN_ROOT_FIELDS = (
    8  # fewer scalar fields beside the arrays: a page envelope (ChEMBL page_meta), not a record
)


def flatten(doc: dict, prefix: str = "") -> dict[str, Any]:
    """Nested objects become dotted columns; lists are left out (they are tables of their own). An object whose
    keys are {value, unit, remark, ...} is one measured field: `x` holds the value, `x.unit` the unit."""
    out: dict[str, Any] = {}
    for k, v in doc.items():
        name = f"{prefix}{k}"
        if isinstance(v, dict) and v and set(v) <= LEAF_KEYS and "value" in v:
            out[name] = (
                v["value"] if not isinstance(v["value"], list | dict) else json.dumps(v["value"])
            )
            out.update(
                {
                    f"{name}.{lk}": lv
                    for lk, lv in v.items()
                    if lk != "value" and not isinstance(lv, list | dict)
                }
            )
        elif isinstance(v, dict):
            out.update(flatten(v, f"{name}."))
        elif not isinstance(v, list):
            out[name] = v
    return out


def _root_record(doc: Any, found: list) -> dict | None:
    if not isinstance(doc, dict):
        return None
    flat = flatten(doc)
    return flat if flat and (not found or len(flat) >= MIN_ROOT_FIELDS) else None


def _find_records(doc: Any, prefix: str = "$") -> list[tuple[str, list[dict]]]:
    """Every path holding a non-empty list of dicts: [('$.activities', [...])]. A bare object is one record."""
    if isinstance(doc, list) and doc and all(isinstance(x, dict) for x in doc):
        return [(prefix, doc)]
    if isinstance(doc, dict):
        found = [
            hit
            for k, v in doc.items()
            if isinstance(v, list | dict)
            for hit in _find_records(v, f"{prefix}.{k}")
        ]
        return found
    return []


def records_to_table(records: list[dict]) -> pa.Table:
    """Union of keys in first-seen order (from_pylist would keep only the first record's keys). A column
    whose values do not share one Arrow type is kept as JSON text instead of failing the read."""
    names: dict[str, None] = {}
    for r in records:
        names.update(dict.fromkeys(r))
    cols: dict[str, pa.Array] = {}
    for n in names:
        values = [r.get(n) for r in records]
        try:
            cols[n] = pa.array(values)
        except (pa.ArrowInvalid, pa.ArrowTypeError):
            cols[n] = pa.array(
                [None if v is None else json.dumps(v, sort_keys=True) for v in values], pa.string()
            )
    return pa.table(cols)


def _load(resource: Resource) -> Any:
    """One JSON document, or JSON Lines (one object per line), which reads as an array of those objects."""
    text = _path(resource).read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        if not e.msg.startswith("Extra data"):
            raise
        return [json.loads(line) for line in text.splitlines() if line.strip()]


@register_format
class JsonRecordsHandler:
    name: ClassVar[str] = "json_records"

    def sniff(self, head: bytes, uri: str) -> float:
        return 0.95 if head.lstrip()[:1] in (b"{", b"[") else 0.0

    def tables(self, resource: Resource) -> list[TableRef]:
        doc = _load(resource)
        found = _find_records(doc)
        root = (
            [
                TableRef(
                    resource=resource,
                    format=self.name,
                    selector=ROOT,
                    layout=Layout(params={"record_path": ROOT_PATH, "physical_rows": 1}),
                    ordered=False,
                )
            ]
            if _root_record(doc, found) is not None
            else []
        )
        return root + [
            TableRef(
                resource=resource,
                format=self.name,
                selector=f"{path}[*]",
                layout=Layout(params={"record_path": path, "physical_rows": len(records)}),
                ordered=False,
            )
            for path, records in found
        ]

    def read(self, ref: TableRef) -> pa.Table:
        doc = _load(ref.resource)
        path = str(ref.layout.params["record_path"])
        if path == ROOT_PATH:
            return records_to_table([flatten(doc)])
        return records_to_table(dict(_find_records(doc))[path])

    def locate(self, ref: TableRef, row: int) -> str:
        path = ref.layout.params["record_path"]
        return "$" if path == ROOT_PATH else f"{path}[{row}]"
