"""DCAT-aligned source model. Source ~ dcat:Catalog/dct:publisher, Dataset ~ dcat:Dataset, Resource ~ dcat:Distribution."""

import hashlib
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from bojagi._types import ContentHash, DatasetId, Frozen, digest


class AccessClass(StrEnum):
    PUBLIC = "public"
    RESTRICTED = "restricted"  # ADR-003: only D0/D1 may leave the machine


class AiUse(StrEnum):
    ALLOWED = "allowed"
    FORBIDDEN = "forbidden"
    UNKNOWN = "unknown"  # K-BDS terms are unverified (research/10)


class License(Frozen):
    spdx: str | None = None
    url: str | None = None
    ai_use: AiUse = AiUse.UNKNOWN


class Source(Frozen):
    id: str  # "tdc", "chembl", "kbds"; domain packs ship the known ones
    title: str
    homepage: str | None = None
    access: AccessClass
    license: License = License()


class Resource(Frozen):
    uri: str  # file:// today; https:// once an Adapter fetches
    media_type: str | None = None
    size_bytes: int
    content_hash: ContentHash  # identity of the bytes; everything downstream is keyed off it


class DatasetCard(Frozen):
    """D0 view (ADR-003): catalog metadata only. Safe to show any planner."""

    id: DatasetId
    source_id: str
    title: str
    description: str = ""
    keywords: tuple[str, ...] = ()
    access: AccessClass
    license: License
    media_types: tuple[str, ...] = ()
    hints: dict[str, str] = Field(default_factory=dict)


class DatasetMeta(Frozen):
    """What a person or a repository says about a dataset: catalog text, not data. Comes from the caller, from a
    sidecar file beside the data, or (later) from a DOI record. Unset fields fall back to the file name."""

    title: str | None = None
    description: str = ""
    keywords: tuple[str, ...] = ()
    identifiers: tuple[str, ...] = ()  # "doi:10.5281/zenodo.5807719", K-BDS BioProject "KAP241496"
    landing_page: str | None = None  # the human page for the dataset (DOI resolves here)


SIDECAR_DIR = "_dataset.json"  # inside a dataset directory


def sidecar_path(path: Path) -> Path:
    """`<dir>/_dataset.json` for a directory, `_<file name>.dataset.json` beside a file. The leading `_` keeps it
    out of a directory's data files."""
    return path / SIDECAR_DIR if path.is_dir() else path.with_name(f"_{path.name}.dataset.json")


def read_meta(path: Path) -> DatasetMeta | None:
    side = sidecar_path(path)
    return DatasetMeta.model_validate_json(side.read_text()) if side.exists() else None


class Dataset(Frozen):
    id: DatasetId
    source: Source
    title: str
    description: str = ""
    keywords: tuple[str, ...] = ()
    identifiers: tuple[str, ...] = ()  # e.g. K-BDS BioProject "KAP241496"
    landing_page: str | None = None
    resources: tuple[Resource, ...] = Field(min_length=1)
    hints: dict[str, str] = Field(
        default_factory=dict
    )  # catalog-level facts a resolver may use: {"file_stem": "herg"}

    @property
    def content_hash(self) -> ContentHash:
        """Identity of all bytes. One resource: its own hash. Several: the hash of their ordered hashes."""
        if len(self.resources) == 1:
            return self.resources[0].content_hash
        return ContentHash(digest([r.content_hash for r in self.resources]))

    def card(self) -> DatasetCard:
        return DatasetCard(
            id=self.id,
            source_id=self.source.id,
            title=self.title,
            description=self.description,
            keywords=self.keywords,
            access=self.source.access,
            license=self.source.license,
            media_types=tuple(r.media_type or "" for r in self.resources),
            hints=self.hints,
        )


def hash_file(path: Path) -> ContentHash:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return ContentHash(h.hexdigest())


def _resource(path: Path) -> Resource:
    return Resource(
        uri=path.resolve().as_uri(), size_bytes=path.stat().st_size, content_hash=hash_file(path)
    )


def resolve_local(
    path: Path,
    source: Source,
    *,
    slug: str | None = None,
    title: str | None = None,
    hints: dict[str, str] | None = None,
    meta: DatasetMeta | None = None,
) -> Dataset:
    """A file -> one Dataset with one Resource. A directory -> one Dataset whose Resources are its files in
    name order (a DCAT distribution: ChEMBL pages). Files starting with `_` or `.` are metadata, not data.
    The slug defaults to the file or directory name. Catalog text comes from `meta`, else the sidecar file."""
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if p.is_file() and p.name[0] not in "_.")
        if not files:
            raise ValueError(f"{path}: directory holds no data files")
    else:
        files = [path]
    stem = path.name if path.is_dir() else path.stem
    slug = slug or stem
    m = meta or read_meta(path) or DatasetMeta()
    return Dataset(
        id=DatasetId(f"{source.id}/{slug}"),
        source=source,
        title=title or m.title or slug,
        description=m.description,
        keywords=m.keywords,
        identifiers=m.identifiers,
        landing_page=m.landing_page,
        resources=tuple(_resource(f) for f in files),
        hints={"file_stem": stem, **(hints or {})},
    )
