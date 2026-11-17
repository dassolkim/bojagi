"""Intake: a DOI, a repository URL (Zenodo record or community, figshare article or collection), an OpenAIRE
link or a plain file URL -> downloaded, verified files -> `Workspace.onboard`. Nothing below `workspace` changes:
each tabular file becomes a local Dataset with a metadata sidecar.

    from bojagi.intake import intake
    report = intake(ws, "doi:10.5281/zenodo.5807719")

Access is decided before any byte is fetched: a record that is not open is reported, never downloaded.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

from bojagi import __version__
from bojagi.intake._download import fetch
from bojagi.intake._policy import ALLOWED, ai_use, source_for, spdx
from bojagi.intake._resolve import (
    IntakeError,
    NeedsCredentials,
    RemoteFile,
    RemoteRecord,
    Resolver,
    normalize_doi,
)
from bojagi.serve import (
    AgentError,
    IntakeBuilt,
    IntakeRecordResult,
    IntakeResponse,
    IntakeSkip,
)
from bojagi.sources import sidecar_path
from bojagi.workspace import OnboardResult, Workspace

DEFAULT_MAX_BYTES = 500 * 1024 * 1024


@dataclass
class RecordReport:
    record: RemoteRecord
    onboarded: list[OnboardResult] = field(default_factory=list)
    downloaded: list[str] = field(default_factory=list)  # file names fetched this run
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (file or record, why)


@dataclass
class IntakeReport:
    ref: str
    records: list[RecordReport]

    @property
    def onboarded(self) -> list[OnboardResult]:
        return [r for rec in self.records for r in rec.onboarded]


def looks_remote(arg: str) -> bool:
    return normalize_doi(arg) is not None or arg.startswith(("http://", "https://"))


def _slug(record_id: str, f: RemoteFile, n_tabular: int) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", f.name.rsplit(".", 1)[0])
    return record_id if n_tabular == 1 else f"{record_id}-{stem}"


def intake(
    ws: Workspace,
    ref: str,
    *,
    client: httpx.Client | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> IntakeReport:
    """Resolve, gate, download, onboard. One failing member of a collection is reported, not fatal."""
    own = client is None
    http = client or httpx.Client(timeout=60, headers={"User-Agent": f"airt/{__version__}"})
    try:
        records = Resolver(http).resolve(ref)
        return IntakeReport(ref=ref, records=[_one(ws, http, rec, max_bytes) for rec in records])
    finally:
        if own:
            http.close()


def _one(ws: Workspace, http: httpx.Client, rec: RemoteRecord, max_bytes: int) -> RecordReport:
    out = RecordReport(record=rec)
    if not rec.open_access:
        out.skipped.append((rec.record_id, "access is not open: metadata only, nothing downloaded"))
        return out
    tabular = [f for f in rec.files if f.tabular]
    out.skipped += [(f.name, "not a tabular file") for f in rec.files if not f.tabular]
    if not tabular:
        out.skipped.append((rec.record_id, "no tabular file in this record"))
        return out
    source = source_for(rec.repository, rec.license_spdx, rec.license_url)
    base = ws.store.raw_dir(rec.repository, rec.record_id)
    for f in tabular:
        dest = base / f.name
        try:
            if fetch(http, f, dest, max_bytes=max_bytes):
                out.downloaded.append(f.name)
            meta = rec.meta.model_copy(
                update={"identifiers": (*rec.meta.identifiers, f"url:{f.url}")}
            )
            sidecar_path(dest).write_text(meta.model_dump_json(indent=1))
            out.onboarded.append(
                ws.onboard(
                    dest, source=source, slug=_slug(rec.record_id, f, len(tabular)), meta=meta
                )
            )
        except (IntakeError, httpx.HTTPError, ValueError) as e:
            out.skipped.append((f.name, str(e)))
    return out


def response(report: IntakeReport) -> IntakeResponse:
    return IntakeResponse(
        ref=report.ref,
        records=tuple(
            IntakeRecordResult(
                repository=r.record.repository,
                record_id=r.record.record_id,
                title=r.record.meta.title,
                landing_page=r.record.meta.landing_page,
                license=spdx(r.record.license_spdx),
                downloaded=tuple(r.downloaded),
                skipped=tuple(IntakeSkip(item=i, why=w) for i, w in r.skipped),
                onboarded=tuple(
                    IntakeBuilt(
                        dataset_id=o.dataset_id,
                        build_id=str(o.build_id),
                        outcome=o.outcome.value,
                        arl=o.arl,
                        attention=o.attention,
                    )
                    for o in r.onboarded
                ),
            )
            for r in report.records
        ),
    )


def http_intake(
    ws: Workspace, *, client: httpx.Client | None = None, max_bytes: int = DEFAULT_MAX_BYTES
) -> Callable[[str], IntakeResponse]:
    """The `intake=` of `bojagi.serve.http.build_app`: an IntakeError reaches the caller as HTTP 400 with its text."""

    def run(ref: str) -> IntakeResponse:
        try:
            return response(intake(ws, ref, client=client, max_bytes=max_bytes))
        except (IntakeError, httpx.HTTPError) as e:
            raise AgentError(str(e)) from e

    return run


__all__ = [
    "ALLOWED",
    "DEFAULT_MAX_BYTES",
    "IntakeError",
    "IntakeReport",
    "NeedsCredentials",
    "RecordReport",
    "RemoteFile",
    "RemoteRecord",
    "Resolver",
    "ai_use",
    "http_intake",
    "intake",
    "looks_remote",
    "response",
    "spdx",
]
