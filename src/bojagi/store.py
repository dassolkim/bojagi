"""On-disk layout. The single owner of every path under the workspace root.

    <root>/plans/<structure_key>/<plan_hash>.json   immutable Plan templates (+ origin)
    <root>/builds/<build_id>/manifest.json          ADP manifest; written last, so it is the commit marker
    <root>/builds/<build_id>/tables/*.parquet
    <root>/datasets/<dataset_id>.current            text file: build_id of the live version
    <root>/events.jsonl                             append-only compile/LLM-call log (metrics are derived from it)
    <root>/raw/<repository>/<record>/<file>         downloaded source files (intake), verified, with a sidecar

Files are the source of truth. Every index (catalog search, plan reuse stats) is rebuilt by scanning them.
"""

import contextlib
import json
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

from bojagi._types import BuildId, DatasetId, PlanHash, StructureKey


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


class Store:
    def __init__(self, root: Path) -> None:
        self.root = root

    def plan_path(self, key: StructureKey, h: PlanHash) -> Path:
        return self.root / "plans" / key / f"{h}.json"

    def plan_candidates(self, key: StructureKey) -> list[Path]:
        d = self.root / "plans" / key
        return sorted(d.glob("*.json")) if d.exists() else []

    def raw_dir(self, repository: str, record_id: str) -> Path:
        return self.root / "raw" / repository / record_id

    def build_dir(self, build_id: BuildId) -> Path:
        return self.root / "builds" / build_id

    def has_build(self, build_id: BuildId) -> bool:
        return (self.build_dir(build_id) / "manifest.json").exists()

    @contextlib.contextmanager
    def stage(self, build_id: BuildId) -> Iterator[Path]:
        """Yield a scratch dir; atomically rename to builds/<id> on clean exit. A crash leaves only *.partial,
        which the next attempt deletes. Re-running a finished build_id never reaches here (has_build)."""
        final = self.build_dir(build_id)
        tmp = final.with_name(final.name + ".partial")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        try:
            yield tmp
            os.replace(tmp, final)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    def set_current(self, dataset_id: DatasetId, build_id: BuildId) -> None:
        p = self.root / "datasets" / f"{dataset_id}.current"
        if p.exists() and p.read_text().strip() == build_id:
            return  # converged: a repeat writes nothing
        self.write_atomic(p, build_id.encode())

    def current_builds(self) -> Iterator[tuple[DatasetId, BuildId]]:
        for p in sorted((self.root / "datasets").rglob("*.current")):
            ds = DatasetId(str(p.relative_to(self.root / "datasets")).removesuffix(".current"))
            yield ds, BuildId(p.read_text().strip())

    @property
    def events_path(self) -> Path:
        return self.root / "events.jsonl"

    def append_event(self, record: dict) -> None:
        """One JSON line, appended. The audit log and the compile log are the same file."""
        append_jsonl(self.events_path, record)

    @staticmethod
    def write_once(path: Path, data: bytes) -> bool:
        """Create `path` with `data` unless it exists. Atomic (hard link of a finished temp file), so a reader
        never sees a partial file and a second writer never replaces the first. Returns whether it wrote."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_bytes(data)
        try:
            os.link(tmp, path)
            return True
        except FileExistsError:
            return False
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def write_atomic(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
