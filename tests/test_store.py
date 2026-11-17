from pathlib import Path

import pytest

from bojagi._types import BuildId, DatasetId
from bojagi.store import Store


def test_stage_commits_atomically(tmp_path: Path) -> None:
    s, bid = Store(tmp_path), BuildId("b1")
    with s.stage(bid) as d:
        (d / "manifest.json").write_text("{}")
        assert not s.has_build(bid)
    assert s.has_build(bid) and not (tmp_path / "builds" / "b1.partial").exists()


def test_crash_leaves_nothing_committed_and_retry_succeeds(tmp_path: Path) -> None:
    s, bid = Store(tmp_path), BuildId("b2")
    with pytest.raises(RuntimeError), s.stage(bid) as d:
        (d / "manifest.json").write_text("{}")
        raise RuntimeError("boom")
    assert not s.has_build(bid)
    with s.stage(bid) as d:
        (d / "manifest.json").write_text("{}")
    assert s.has_build(bid)


def test_current_pointer_roundtrip(tmp_path: Path) -> None:
    s = Store(tmp_path)
    s.set_current(DatasetId("tdc/herg"), BuildId("abc"))
    assert list(s.current_builds()) == [(DatasetId("tdc/herg"), BuildId("abc"))]
