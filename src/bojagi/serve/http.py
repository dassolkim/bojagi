"""Thin HTTP adapter: every @tool method of Catalog becomes `POST /tools/{name}`. The request body is a pydantic model
built from the method signature and the response schema is the method's return type, so OpenAPI describes exactly
what MCP's tool list describes. The read-only operator endpoints (datasets, report, healthz) sit beside them.

An AgentError reaches the caller as HTTP 400 {"error": message}: the same text MCP and Python raise."""

import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ConfigDict, TypeAdapter, create_model

from bojagi._types import DatasetId, Frozen
from bojagi.adp import Adp, croissant_bytes
from bojagi.plan import Invariant
from bojagi.serve._catalog import AgentError, Catalog, DatasetDescription, ReadinessSummary
from bojagi.serve._chat import Chat, ChatEvent, ChatEventSchema, ChatInfo, ChatRequest
from bojagi.serve._intake import IntakeRequest, IntakeResponse
from bojagi.serve._report import Report, build_report

STATIC = Path(__file__).resolve().parent.parent / "web"
REPO_EVAL = Path(__file__).resolve().parents[3] / "eval"


class DatasetSummary(Frozen):
    dataset_id: DatasetId
    title: str
    source_id: str
    build_id: str
    arl: int
    arl_name: str
    tables: dict[str, int]  # table name -> rows
    license: str | None
    ai_use: str
    access_class: str
    training_export_allowed: bool
    attention: int  # how many things a human must decide


class ColumnMeta(Frozen):
    concept: str | None
    nullable: bool
    lineage: tuple[str, ...]  # "<source_slot> <- <source_column>"


class DatasetDetail(Frozen):
    summary: DatasetSummary
    dictionary: DatasetDescription  # tables, columns with units and meaning, caveats, examples, conformed views
    column_meta: dict[
        str, dict[str, ColumnMeta]
    ]  # table -> column -> what the tool description leaves out
    arl: ReadinessSummary
    attention: tuple[str, ...]  # what a human must decide before trusting it further


class InvariantRow(Frozen):
    table: str
    invariant: Invariant
    violations: int


class RecordTables(Frozen):
    tables: tuple[str, ...]  # tables of the dataset that hold the record, in manifest order


class EvalRun(Frozen):
    file: str
    model: str
    ran_at: str
    passed: int
    total: int
    items: dict[str, str]  # scenario id -> pass | fail | ...


class _Lenient(Frozen):
    """Reads a committed file whose extra keys (answers, tool-call logs) the API does not carry."""

    model_config = ConfigDict(frozen=True, extra="ignore")


class L3Item(_Lenient):
    id: str
    scenario: str
    status: str  # pass | fail
    precision: float | None = (
        None  # absent for scenarios scored on exact fields instead of a row set
    )
    recall: float | None = None


class L3Report(_Lenient):
    passed: int
    total: int
    items: tuple[L3Item, ...]


class EvalReport(Frozen):
    l3: L3Report | None  # eval/v0/results.json: oracle check of the pack's own answers
    l5: tuple[EvalRun, ...]  # agent runs, newest first


class ErrorBody(Frozen):
    error: str


def _summary(adp: Adp, attention: int) -> DatasetSummary:
    return DatasetSummary(
        dataset_id=adp.dataset_id,
        title=adp.title,
        source_id=adp.source_id,
        build_id=str(adp.build_id),
        arl=int(adp.readiness.level),
        arl_name=adp.readiness.level.name,
        tables={t.name: t.rows for t in adp.tables},
        license=adp.access.license.spdx,
        ai_use=adp.access.license.ai_use.value,
        access_class=adp.access.access_class.value,
        training_export_allowed=adp.access.training_export_allowed,
        attention=attention,
    )


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def build_eval_report(eval_dir: Path) -> EvalReport:
    """Reads committed eval outputs. Every file is optional; a missing or broken one is left out."""
    raw = _read_json(eval_dir / "v0" / "results.json")
    try:
        l3 = L3Report.model_validate(raw, strict=False) if raw is not None else None
    except ValueError:
        l3 = None
    runs: list[EvalRun] = []
    for f in sorted((eval_dir / "runs").glob("*.json")):
        d = _read_json(f)
        if not d or not isinstance(d.get("records"), list):
            continue
        items = {str(r.get("id")): str(r.get("status")) for r in d["records"]}
        runs.append(
            EvalRun(
                file=f.name,
                model=str(d.get("model", "")),
                ran_at=str(d.get("ran_at", "")),
                passed=sum(v == "pass" for v in items.values()),
                total=len(items),
                items=items,
            )
        )
    runs.sort(key=lambda r: r.ran_at, reverse=True)
    return EvalReport(l3=l3, l5=tuple(runs))


def _tool_route(app: FastAPI, name: str, fn: Callable) -> None:
    sig = inspect.signature(fn)
    fields: dict[str, Any] = {
        p.name: (p.annotation, ... if p.default is p.empty else p.default)
        for p in sig.parameters.values()
    }
    body_model = create_model(f"{name}_args", __config__=ConfigDict(extra="forbid"), **fields)

    async def endpoint(body):
        return fn(**{k: getattr(body, k) for k in fields})

    endpoint.__annotations__ = {"body": body_model}
    app.post(
        f"/tools/{name}",
        name=name,
        summary=name,
        description=inspect.getdoc(fn),
        response_model=sig.return_annotation,
        responses={400: {"model": ErrorBody}},
        tags=["tools"],
    )(endpoint)


CHAT_OFF = "chat is not enabled: start the server with --chat-model <provider>:<name> (ollama, openai, anthropic)"


def build_app(
    catalog: Catalog,
    *,
    intake: Callable[[str], IntakeResponse] | None = None,
    chat: Chat | None = None,
    chat_info: ChatInfo | None = None,
    eval_dir: Path | None = None,
    static_dir: Path = STATIC,
) -> FastAPI:
    """`intake`: DOI / URL -> downloaded and onboarded datasets (`bojagi.intake.http_intake`). Without it
    `POST /intake` answers 400, so a read-only server cannot be made to fetch anything.
    `chat`: the agent behind `POST /chat` (`bojagi.serve.chat.build_chat`); without it the route answers 400."""
    app = FastAPI(
        title="airt",
        description="Agent-ready data products. The tool routes mirror the MCP tools one to one.",
    )

    @app.exception_handler(AgentError)
    async def agent_error(_, exc: AgentError) -> JSONResponse:
        return JSONResponse({"error": str(exc)}, status_code=400)

    for name, fn in catalog.tools().items():
        _tool_route(app, name, fn)

    @app.get("/datasets", tags=["operator"])
    async def datasets() -> list[DatasetSummary]:
        return [_summary(a, len(catalog.attention(d))) for d, a in sorted(catalog.datasets.items())]

    @app.get(
        "/datasets/{dataset_id:path}",
        tags=["operator"],
        responses={400: {"model": ErrorBody}},
    )
    async def dataset(dataset_id: str) -> DatasetDetail:
        description = catalog.describe_dataset(DatasetId(dataset_id))
        adp = catalog.datasets[DatasetId(dataset_id)]
        attention = catalog.attention(dataset_id)
        return DatasetDetail(
            summary=_summary(adp, len(attention)),
            dictionary=description,
            column_meta={
                t.name: {
                    c.name: ColumnMeta(
                        concept=c.concept,
                        nullable=c.nullable,
                        lineage=tuple(
                            f"{ln.source_slot} <- {ln.source_column}" for ln in c.lineage
                        ),
                    )
                    for c in t.columns
                }
                for t in adp.tables
            },
            arl=description.readiness,
            attention=attention,
        )

    @app.get(
        "/croissant/{dataset_id:path}",
        tags=["operator"],
        responses={400: {"model": ErrorBody}, 200: {"content": {"application/ld+json": {}}}},
    )
    async def croissant_doc(dataset_id: str) -> Response:
        """Croissant 1.1 + RAI JSON-LD of the current build, derived from its manifest."""
        catalog.describe_dataset(DatasetId(dataset_id))
        return Response(
            croissant_bytes(catalog.datasets[DatasetId(dataset_id)]),
            media_type="application/ld+json",
        )

    @app.get("/invariants", tags=["operator"], responses={400: {"model": ErrorBody}})
    async def invariants(dataset_id: str) -> list[InvariantRow]:
        """The invariant results recorded when the dataset was built (what get_provenance summarizes as ok)."""
        catalog.describe_dataset(DatasetId(dataset_id))
        report = catalog.datasets[DatasetId(dataset_id)].provenance.verification
        return [
            InvariantRow(
                table=r.table,
                invariant=r.invariant,
                violations=r.violations,
            )
            for r in report.results
        ]

    @app.get("/resolve", tags=["operator"], responses={400: {"model": ErrorBody}})
    async def resolve(dataset_id: str, record_id: str) -> RecordTables:
        """Which tables of a dataset hold this record_id, so a UI can open provenance from a query result."""
        adp = catalog.datasets.get(DatasetId(dataset_id))
        if adp is None:
            catalog.describe_dataset(
                DatasetId(dataset_id)
            )  # raises the standard unknown-dataset error
            return RecordTables(tables=())
        found = []
        for t in adp.tables:
            try:
                catalog.get_provenance(DatasetId(dataset_id), t.name, record_id)
            except AgentError:
                continue
            found.append(t.name)
        return RecordTables(tables=tuple(found))

    @app.get("/report", tags=["operator"])
    async def report() -> Report:
        return build_report(catalog.store)

    @app.get("/eval", tags=["operator"])
    async def evaluations() -> EvalReport:
        return build_eval_report(eval_dir if eval_dir is not None else REPO_EVAL)

    @app.post("/intake", tags=["operator"], responses={400: {"model": ErrorBody}})
    def add(body: IntakeRequest) -> IntakeResponse:
        """Resolve a DOI or repository URL, download its open tabular files and onboard each as a dataset."""
        if intake is None:
            raise AgentError("this server is read-only: intake is not enabled")
        out = intake(body.ref)
        catalog.refresh()
        return out

    events = TypeAdapter(ChatEvent)

    @app.post(
        "/chat",
        tags=["operator"],
        response_class=StreamingResponse,
        responses={
            200: {"model": ChatEventSchema, "content": {"text/event-stream": {}}},
            400: {"model": ErrorBody},
        },
    )
    async def chat_stream(body: ChatRequest) -> StreamingResponse:
        """Ask the catalog agent. The answer streams as server-sent events, one ChatEvent JSON per `data:` line:
        text deltas, each tool call and its result (the evidence), then done or error."""
        if chat is None:
            raise AgentError(CHAT_OFF)
        agent = chat

        async def sse():
            async for ev in agent(body):
                yield f"data: {events.dump_json(ev).decode()}\n\n"

        return StreamingResponse(sse(), media_type="text/event-stream")

    @app.get("/chat/info", tags=["operator"], responses={400: {"model": ErrorBody}})
    async def chat_about() -> ChatInfo:
        """Which model answers in the chat, whether it runs outside this machine, and what it is not shown."""
        if chat is None:
            raise AgentError(CHAT_OFF)
        return chat_info or ChatInfo(model="unknown", locality="local", hidden_datasets=())

    @app.get("/healthz", tags=["operator"])
    async def healthz() -> dict[str, Any]:
        return {"status": "ok", "datasets": len(catalog.datasets)}

    @app.get("/", include_in_schema=False)
    async def root() -> RedirectResponse:
        return RedirectResponse("/ui/")

    app.mount("/ui", StaticFiles(directory=static_dir, html=True), name="ui")
    return app
