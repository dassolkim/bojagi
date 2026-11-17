"""Sources, formats and structure on the real pilot files. Skipped when data/raw is absent."""

import json
from pathlib import Path

import pyarrow as pa
import pytest

from bojagi.domains.bio import PACK
from bojagi.formats import RowCountMismatch, open_tables, read_table
from bojagi.sources import AccessClass, Source, resolve_local
from bojagi.structure import Fingerprint, profile

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "data/raw").exists(), reason="data/raw is absent")
SRC = Source(id="t", title="t", access=AccessClass.PUBLIC)


def _profile(path: Path):
    ds = resolve_local(path, SRC)
    ref = open_tables(ds.resources[0])[0]
    table = read_table(ref)
    return (
        ds,
        ref,
        table,
        profile(table, format=ref.format, ordered=ref.ordered, recognizers=PACK.recognizers),
    )


def test_content_hash_is_sha256_of_bytes(tdc_files: list[Path]) -> None:
    import hashlib

    p = tdc_files[0]
    assert (
        resolve_local(p, SRC).resources[0].content_hash
        == hashlib.sha256(p.read_bytes()).hexdigest()
    )


def test_all_tdc_files_share_one_fingerprint_key(tdc_files: list[Path]) -> None:
    assert len(tdc_files) == 5
    fps = {Fingerprint.of(_profile(p)[3].structure) for p in tdc_files}
    assert len(fps) == 1
    shape = dict(next(iter(fps)).shape)
    assert shape == {"chem.smiles": 1, "text": 1, "numeric": 1}


def test_solubility_reads_9982_rows_despite_escaped_quotes() -> None:
    _, ref, table, _ = _profile(ROOT / "data/raw/tdc/solubility_aqsoldb.tab")
    assert table.num_rows == 9982 == ref.layout.params["physical_rows"]
    assert ref.layout.params["encoding"] == "utf-8"  # byte 485,749 is non-ASCII
    assert all(len(y) > 0 for y in table.column("Y").to_pylist())


def test_ld50_has_different_headers_same_structure() -> None:
    _, _, table, prof = _profile(ROOT / "data/raw/tdc/ld50_zhu.tab")
    assert table.column_names == ["ID", "X", "Y"]
    assert [c.kind for c in prof.structure.columns] == ["text", "chem.smiles", "numeric"]


def test_chembl_pages_parse_to_19130_rows(chembl_pages: list[Path]) -> None:
    total = 0
    for p in chembl_pages:
        ds = resolve_local(p, SRC)
        refs = open_tables(ds.resources[0])
        assert [r.selector for r in refs] == ["$.activities[*]"]
        total += read_table(refs[0]).num_rows
    assert total == 19130


def test_chembl_not_mislabelled_as_smiles(chembl_pages: list[Path]) -> None:
    _, _, _, prof = _profile(chembl_pages[0])
    kinds = {c.name: c for c in prof.structure.columns}
    assert kinds["qudt_units"].kind != "chem.smiles"
    assert kinds["standard_type"].kind != "chem.smiles"
    assert kinds["canonical_smiles"].kind == "chem.smiles"
    assert kinds["molecule_chembl_id"].kind == "bio.chembl_id"
    assert (
        kinds["standard_value"].kind == "numeric"
    )  # numeric strings are decided before text recognizers
    assert [n for n, c in kinds.items() if c.kind == "chem.smiles"] == ["canonical_smiles"]


def test_json_union_of_keys_not_just_first_record(tmp_path: Path) -> None:
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"rows": [{"a": 1}, {"a": 2, "b": "x"}, {"a": "mixed"}]}))
    table = read_table(open_tables(resolve_local(p, SRC).resources[0])[0])
    assert table.column_names == ["a", "b"] and table.num_rows == 3
    assert table.schema.field("a").type == pa.string()  # mixed types stay lossless as text


def test_row_count_guard_catches_a_parser_that_drops_rows(tmp_path: Path) -> None:
    p = tmp_path / "bad.tsv"
    p.write_text("a\tb\n1\t2\n3\t4\t5\t6\n7\t8\n")  # the middle row has too many fields
    ref = open_tables(resolve_local(p, SRC).resources[0])[0]
    assert ref.layout.params["physical_rows"] == 3
    with pytest.raises(RowCountMismatch):
        read_table(ref)


def test_encoding_is_detected_from_the_whole_file(tmp_path: Path) -> None:
    p = tmp_path / "kr.csv"
    p.write_bytes(
        ("a,b\n" + "x,1\n" * 30000 + "해당 없음 보고되지 않음 해당사항 없음,2\n").encode("cp949")
    )
    ref = open_tables(resolve_local(p, SRC).resources[0])[0]
    assert ref.layout.params["encoding"] not in ("utf-8", "ascii")
    assert read_table(ref).column("a").to_pylist()[-1] == "해당 없음 보고되지 않음 해당사항 없음"


def test_profile_sees_the_tail_of_a_file_sorted_by_a_column() -> None:
    n = 8879  # the Zenodo hERG CSV: 6,378 Dev rows, then 2,501 Test rows
    used_as = ["Dev"] * 6378 + ["Test"] * 2501
    ids = [f"CHEMBL{i}" for i in range(n - 500)] + [f"MOL{i}" for i in range(500)]
    table = pa.table({"SourceID": ids, "USED_AS": used_as})

    prof = profile(table, format="delimited", ordered=True, recognizers=PACK.recognizers)

    cols = {c.name: c for c in prof.structure.columns}
    assert cols["USED_AS"].n_distinct == 2
    assert cols["SourceID"].kind != "bio.chembl_id"  # 94.4% ChEMBL ids is under the 0.95 threshold
