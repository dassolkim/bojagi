"""Build the bojagi ADP of a task's raw files with the frozen bojagi code, once per file content.

    ensure_adp(files, dataset, cache_root) -> AdpInfo

One workspace per content hash under `cache_root` (default data/eval-v2/ws/<sha16>/), so a catalog opened on it
shows exactly this task's dataset (design 23 5.1: each task sees only its own files). Several files are onboarded as
one directory of symlinks (the census `record` unit, scripts/census/measure.py). A rule-only build: no LLM, no domain
recipe beyond the bio pack's, the same as the census.
"""

import hashlib
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from bojagi.adp import open_adp
from bojagi.domains.bio import PACK
from bojagi.formats import UnsupportedFormat, open_tables
from bojagi.intake import source_for
from bojagi.sources import DatasetMeta, resolve_local
from bojagi.store import Store
from bojagi.workspace import Workspace

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CACHE = ROOT / "data" / "eval-v2" / "ws"


class AdpBuildError(Exception):
    pass


@dataclass(frozen=True)
class AdpInfo:
    root: Path  # workspace root: Workspace(root, PACK).catalog() sees this one dataset
    dataset_id: str
    build_id: str
    card: str  # SKILL.md text
    arl: int


def content_hash(files: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(files, key=lambda x: x.name):
        h.update(p.name.encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()[:16]


def _slug(dataset: str, digest: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", dataset).strip("-").lower() or "ds"
    return f"{s[:40]}-{digest[:8]}"


def _info(root: Path) -> AdpInfo | None:
    store = Store(root)
    cur = list(store.current_builds()) if (root / "datasets").exists() else []
    if len(cur) != 1:
        return None
    ds, bid = cur[0]
    bdir = store.build_dir(bid)
    if not (bdir / "SKILL.md").exists():
        return None
    return AdpInfo(
        root, str(ds), str(bid), (bdir / "SKILL.md").read_text(), int(open_adp(bdir).readiness.level)
    )


def adopt(adp: Path, into: Path) -> AdpInfo:
    """A task that names a ready build dir (`adp`): a workspace root, or one `builds/<id>` dir. A build dir is
    exposed through a fresh single-dataset workspace so the catalog shows nothing else."""
    adp = adp if adp.is_absolute() else ROOT / adp
    if (adp / "builds").is_dir():
        got = _info(adp)
        if got is None:
            raise AdpBuildError(f"{adp}: a workspace must hold exactly one current dataset")
        return got
    if not (adp / "manifest.json").exists():
        raise AdpBuildError(f"{adp}: neither a workspace root nor a build dir")
    import json

    ds = json.loads((adp / "manifest.json").read_text())["dataset_id"]
    shutil.rmtree(into, ignore_errors=True)
    (into / "builds").mkdir(parents=True)
    (into / "builds" / adp.name).symlink_to(adp.resolve())
    (into / "datasets" / f"{ds}.current").parent.mkdir(parents=True, exist_ok=True)
    (into / "datasets" / f"{ds}.current").write_text(adp.name)
    got = _info(into)
    assert got
    return got


def ensure_adp(
    files: list[Path], dataset: str, cache_root: Path = DEFAULT_CACHE, adp: Path | None = None, selector: str | None = None
) -> AdpInfo:
    """The workspace is keyed by file content, dataset name and selector: the dataset name becomes the ADP's id and
    title, so two tasks with the same bytes but different names must not share a build (B3's names carried labels).
    `selector` (e.g. "sheet:NO-treatment") picks the table the question is about; without it a multi-table file
    falls back to its largest table."""
    files = [f if f.is_absolute() else ROOT / f for f in files]
    for f in files:
        if not f.is_file():
            raise AdpBuildError(f"missing raw file {f}")
    digest = content_hash(files)
    root = cache_root / hashlib.sha256(f"{digest}|{dataset}|{selector or ''}".encode()).hexdigest()[:16]
    if adp is not None:
        return adopt(Path(adp), root)
    hit = _info(root)
    if hit:
        return hit
    slug = _slug(dataset, digest)
    ws = Workspace(root, PACK)
    if len(files) == 1:
        target = files[0]
    else:  # one directory view of exactly these files
        target = root / "src"
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        for f in files:
            (target / f.name).symlink_to(f.resolve())
    src = source_for("zenodo", None, None)
    meta = DatasetMeta(title=slug)
    try:
        try:
            r = ws.onboard(target, source=src, slug=slug, meta=meta, selector=selector)
        except ValueError as e:
            if "pass selector" not in str(e):
                raise
            ds = resolve_local(target, src)
            refs = open_tables(ds.resources[0])
            if not refs:
                raise UnsupportedFormat(f"{target.name}: no table found") from e
            sel = max(refs, key=lambda x: int(x.layout.params.get("physical_rows", 0))).selector
            r = ws.onboard(target, source=src, slug=slug, meta=meta, selector=sel)
    except Exception as e:
        raise AdpBuildError(f"{type(e).__name__}: {str(e)[:300]}") from e
    got = _info(root)
    if got is None:
        raise AdpBuildError(f"onboard returned {r.outcome} but no current build")
    return got
