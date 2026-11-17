"""What `POST /intake` returns: per repository record, what was fetched, skipped and built. The models live in the
serve layer so the HTTP adapter can describe them; `bojagi.intake.http_intake` fills them in."""

from bojagi._types import Frozen


class IntakeRequest(Frozen):
    ref: str  # DOI, repository URL (Zenodo, figshare, OpenAIRE) or a direct file URL


class IntakeSkip(Frozen):
    item: str  # file name, or the record id when the whole record was skipped
    why: str


class IntakeBuilt(Frozen):
    dataset_id: str
    build_id: str
    outcome: str  # built | reused
    arl: int
    attention: tuple[str, ...]


class IntakeRecordResult(Frozen):
    repository: str
    record_id: str
    title: str | None
    landing_page: str | None
    license: str | None
    downloaded: tuple[str, ...]  # fetched this run; a rerun fetches nothing
    skipped: tuple[IntakeSkip, ...]
    onboarded: tuple[IntakeBuilt, ...]


class IntakeResponse(Frozen):
    ref: str
    records: tuple[IntakeRecordResult, ...]
