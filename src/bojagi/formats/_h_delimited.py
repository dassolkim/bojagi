"""CSV/TSV/TXT. Encoding comes from the whole file, the delimiter from the header, and the reader is lenient.

Leniency is guarded: `tables()` counts physical records with an independent quote-aware scan and stores the
count in the Layout. `formats.read_table` refuses a read whose row count differs, so a parser that skips a
malformed row cannot lose data silently (solubility_aqsoldb.tab has three backslash-escaped quotes that
strict parsers reject).
"""

import csv
import io
from typing import ClassVar

import pyarrow as pa
import pyarrow.csv as pacsv
from charset_normalizer import from_bytes

from bojagi.formats._registry import Layout, TableRef, UnsupportedFormat, _path, register_format
from bojagi.sources import Resource

_DELIMITERS = "\t,;|"  # preference order on a tie


# Tried in order, strict, on the whole file. cp949 comes second because the target data is Korean public data:
# statistical detection (charset-normalizer) mistakes a mostly-ASCII CP949 file for a Chinese encoding.
PREFERRED_ENCODINGS = ("utf-8", "cp949")


def detect_encoding(raw: bytes) -> str:
    """Whole-file detection. A prefix can be pure ASCII while byte 485,749 is not (solubility_aqsoldb.tab)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    for enc in PREFERRED_ENCODINGS:
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    best = from_bytes(raw).best()
    if best is None:
        raise UnsupportedFormat("cannot detect text encoding")
    return best.encoding


def _count_outside_quotes(line: str, ch: str) -> int:
    inside, n = False, 0
    for c in line:
        if c == '"':
            inside = not inside
        elif c == ch and not inside:
            n += 1
    return n


def count_records(text: str) -> int:
    """Records after the header, counting a newline only outside double quotes. Blank lines are not records."""
    inside, records, nonblank = False, 0, False
    for c in text:
        if c == '"':
            inside, nonblank = not inside, True
        elif c == "\n" and not inside:
            records += nonblank
            nonblank = False
        elif c not in "\r":
            nonblank = True
    return records + nonblank - 1  # -1 header


@register_format
class DelimitedHandler:
    name: ClassVar[str] = "delimited"

    def sniff(self, head: bytes, uri: str) -> float:
        first = head.split(b"\n", 1)[0]
        has_delim = any(first.count(d) >= 1 for d in (b"\t", b",", b";", b"|"))
        return 0.9 if has_delim and not head.lstrip().startswith((b"{", b"[", b"PK")) else 0.0

    def tables(self, resource: Resource) -> list[TableRef]:
        raw = _path(resource).read_bytes()
        encoding = detect_encoding(raw)
        text = raw.decode(encoding)
        header = text.split("\n", 1)[0].rstrip("\r")
        counts = {d: _count_outside_quotes(header, d) for d in _DELIMITERS}
        delim = max(_DELIMITERS, key=lambda d: counts[d])
        if counts[delim] == 0:
            raise UnsupportedFormat(f"{resource.uri}: no delimiter in header")
        layout = Layout(
            params={
                "encoding": encoding,
                "delimiter": delim,
                "header_rows": 1,
                "physical_rows": count_records(text),
            }
        )
        return [TableRef(resource=resource, format=self.name, layout=layout, ordered=True)]

    def read(self, ref: TableRef) -> pa.Table:
        p = ref.layout.params
        delim = str(p["delimiter"])
        text = _path(ref.resource).read_bytes().decode(str(p["encoding"]))
        header = text.split("\n", 1)[0].rstrip("\r")
        columns = next(csv.reader([header], delimiter=delim))
        return pacsv.read_csv(
            io.BytesIO(text.encode()),
            parse_options=pacsv.ParseOptions(
                delimiter=delim, newlines_in_values=True, invalid_row_handler=lambda _row: "skip"
            ),
            convert_options=pacsv.ConvertOptions(
                column_types={n: pa.string() for n in columns}, strings_can_be_null=False
            ),
        )

    def locate(self, ref: TableRef, row: int) -> str:
        # exact for files without multi-line cells (the physical-row guard counts those separately)
        return f"{_path(ref.resource).name}:L{row + 2}"
