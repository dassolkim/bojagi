"""bojagi 명령행 진입점."""

import importlib
import json
from pathlib import Path
from typing import Annotated

import typer

from bojagi import __version__
from bojagi._types import BuildId
from bojagi.domains import DomainPack
from bojagi.intake import IntakeError, http_intake, intake, looks_remote
from bojagi.plan import Plan
from bojagi.serve import build_report
from bojagi.sources import AccessClass, DatasetMeta, Source
from bojagi.store import Store
from bojagi.workspace import OnboardResult, Workspace

# A local file nobody vouched for: restricted (only D0/D1 leave the machine, ADR-003), license unknown.
UNKNOWN_LOCAL = Source(
    id="local", title="Local file, source not given", access=AccessClass.RESTRICTED
)

app = typer.Typer(help="AI-ready data transformation framework (bojagi)", no_args_is_help=True)

PACKS = {"bio": "bojagi.domains.bio"}  # pack name -> module exposing PACK

Root = Annotated[Path, typer.Option("--root", help="워크스페이스 디렉터리")]
DEFAULT_ROOT = Path(".airt")


def _pack(name: str) -> DomainPack:
    if name not in PACKS:
        raise typer.BadParameter(f"unknown pack {name!r}; available: {sorted(PACKS)}")
    return importlib.import_module(PACKS[name]).PACK


@app.callback()
def main() -> None:
    """하위 명령을 그룹으로 유지하기 위한 루트 콜백."""


@app.command()
def version() -> None:
    """패키지 버전을 출력한다."""
    typer.echo(__version__)


@app.command()
def onboard(
    inputs: Annotated[
        list[str],
        typer.Argument(
            help="파일·디렉터리(디렉터리 1개 = Dataset 1개), 또는 DOI·저장소 URL(Zenodo, figshare, OpenAIRE, 파일 URL)"
        ),
    ],
    source: Annotated[
        str | None,
        typer.Option(
            "--source",
            help="로컬 경로일 때 팩에 등록된 소스 id (tdc, chembl, ...). 없으면 출처 미상: 제한 데이터, 라이선스 미상으로 다룬다",
        ),
    ] = None,
    root: Root = DEFAULT_ROOT,
    pack: Annotated[str, typer.Option("--pack")] = "bio",
    title: Annotated[str | None, typer.Option("--title", help="데이터셋 제목")] = None,
    description: Annotated[str, typer.Option("--description", help="데이터셋 설명")] = "",
    keyword: Annotated[
        list[str] | None, typer.Option("--keyword", help="검색 키워드 (반복 가능)")
    ] = None,
    identifier: Annotated[
        list[str] | None, typer.Option("--identifier", help="DOI 등 식별자 (반복 가능)")
    ] = None,
    landing_page: Annotated[
        str | None, typer.Option("--landing-page", help="데이터셋 소개 페이지 URL")
    ] = None,
    planner: Annotated[
        str | None,
        typer.Option(
            "--planner",
            help="레시피가 없는 구조를 계획할 모델(openai:gpt-6-luna, ollama:<name>). 키는 .env. 외부 모델은 제한 데이터셋을 D1(구조)까지만 본다",
        ),
    ] = None,
) -> None:
    """원본을 ADP로 변환한다. 같은 입력의 재실행은 아무것도 쓰지 않는다.
    DOI·URL은 저장소 API로 파일을 찾아 받아(<root>/raw/) 검증한 뒤 변환한다. 공개가 아닌 기록은 받지 않는다.
    메타데이터는 옵션으로 주거나, 데이터 옆 사이드카 파일(디렉터리면 _dataset.json, 파일이면 _<파일명>.dataset.json)에 둔다."""
    p = _pack(pack)
    given = DatasetMeta(
        title=title,
        description=description,
        keywords=tuple(keyword or ()),
        identifiers=tuple(identifier or ()),
        landing_page=landing_page,
    )
    meta = None if given == DatasetMeta() else given
    if meta is not None and len(inputs) > 1:
        raise typer.BadParameter(
            "메타데이터 옵션은 입력 하나에만 줄 수 있다; 여러 개는 사이드카 파일을 쓴다"
        )
    local = [i for i in inputs if not looks_remote(i)]
    ids = sorted(s.id for s in p.sources)
    if local and source is not None and source not in ids:
        raise typer.BadParameter(
            f"unknown source {source!r}; available in pack {pack}: {ids}", param_hint="--source"
        )
    if planner:
        from bojagi.planning import load_env

        load_env(Path(".env"))
    ws = Workspace(root, pack=p, planner_model=planner)
    for item in inputs:
        if looks_remote(item):
            try:
                rep = intake(ws, item)
            except IntakeError as e:
                typer.echo(f"failed  {item}: {e}", err=True)
                raise typer.Exit(1) from e
            for rec in rep.records:
                for r in rec.onboarded:
                    _echo(r)
                for what, why in rec.skipped:
                    typer.echo(
                        f"skipped {rec.record.repository}/{rec.record.record_id} {what}: {why}"
                    )
            continue
        _echo(ws.onboard(Path(item), source=source or UNKNOWN_LOCAL, meta=meta))


def _echo(r: OnboardResult) -> None:
    typer.echo(f"{r.outcome.value:7} ARL{r.arl} {r.dataset_id} build={r.build_id}")
    for a in r.attention:
        typer.echo(f"        ! {a}")


@app.command()
def serve(
    root: Root = DEFAULT_ROOT,
    pack: Annotated[str, typer.Option("--pack")] = "bio",
    http: Annotated[bool, typer.Option("--http", help="MCP 대신 HTTP API(FastAPI)로 제공")] = False,
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port")] = 8765,
    chat_model: Annotated[
        str | None,
        typer.Option(
            "--chat-model",
            help="웹 채팅 모델 (ollama:<name>, openai:<id>, anthropic:<id>). 외부 모델이면 공개 데이터셋만 본다. 없으면 채팅 꺼짐",
        ),
    ] = None,
    for_model: Annotated[
        str | None,
        typer.Option(
            "--for-model",
            help="MCP 클라이언트가 쓰는 모델. 외부 모델이면 제한 데이터셋을 빼고 도구 호출을 이벤트 로그에 남긴다",
        ),
    ] = None,
) -> None:
    """현재 ADP들을 MCP(stdio, 기본) 또는 HTTP API로 제공한다. 키는 작업 디렉터리의 .env에서 읽는다."""
    from bojagi.serve.models import MissingKey, ModelSpec, load_env

    load_env(Path(".env"))
    ws = Workspace(root, pack=_pack(pack))
    if http:
        import uvicorn

        from bojagi.serve.http import build_app

        full = ws.catalog()
        chat, info = None, None
        if chat_model is not None:
            from bojagi.serve.chat import build_chat
            from bojagi.serve.http import ChatInfo

            spec = ModelSpec.parse(chat_model)
            seen = ws.catalog(sink=spec.sink)
            try:
                chat = build_chat(seen, chat_model)
            except MissingKey as e:
                typer.echo(str(e), err=True)
                raise typer.Exit(1) from e
            info = ChatInfo(
                model=str(spec),
                locality=spec.sink.locality,
                hidden_datasets=tuple(sorted(set(full.datasets) - set(seen.datasets))),
            )
        uvicorn.run(
            build_app(full, intake=http_intake(ws), chat=chat, chat_info=info), host=host, port=port
        )
        return
    from bojagi.serve.mcp import build_server

    sink = ModelSpec.parse(for_model).sink if for_model else None
    build_server(ws.catalog(sink=sink)).run("stdio")


@app.command("plan-schema")
def plan_schema(
    out: Annotated[Path | None, typer.Option("--out", help="파일로 쓰기(기본: stdout)")] = None,
) -> None:
    """Plan IR의 JSON Schema(언어 중립 계약)를 출력한다."""
    text = json.dumps(Plan.model_json_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if out is None:
        typer.echo(text, nl=False)
    else:
        out.write_text(text)


@app.command()
def export(
    dataset_ids: Annotated[
        list[str] | None, typer.Argument(help="데이터셋 id (없으면 전부)")
    ] = None,
    root: Root = DEFAULT_ROOT,
) -> None:
    """현재 빌드마다 Croissant 1.1 + RAI 메타데이터(croissant.json)를 manifest.json 옆에 쓴다."""
    from bojagi.adp import croissant_bytes, open_adp

    store = Store(root)
    current: dict[str, str] = dict(store.current_builds())
    want = dataset_ids or sorted(current)
    if unknown := [d for d in want if d not in current]:
        typer.echo(f"unknown dataset ids: {unknown}", err=True)
        raise typer.Exit(1)
    for ds in want:
        build = store.build_dir(BuildId(current[ds]))
        path = build / "croissant.json"
        data = croissant_bytes(open_adp(build))
        same = path.exists() and path.read_bytes() == data
        if not same:
            Store.write_atomic(path, data)
        typer.echo(f"{'same   ' if same else 'written'} {ds} {path}")


@app.command()
def report(
    root: Root = DEFAULT_ROOT, as_json: Annotated[bool, typer.Option("--json")] = False
) -> None:
    """plan 재사용률, 데이터셋당 LLM 호출, ARL 분포(events와 manifest에서 계산)."""
    r = build_report(Store(root))
    if as_json:
        typer.echo(r.model_dump_json(indent=2))
        return
    ratio = "n/a" if r.plan_reuse_ratio is None else f"{r.plan_reuse_ratio:.0%}"
    typer.echo(f"datasets={r.datasets} distinct_plans={r.distinct_plans}")
    typer.echo(f"plan reuse: {r.plan_hits} hit / {r.plans_new} new = {ratio}")
    typer.echo(f"llm calls: {r.llm_calls_total} total ({r.llm_calls_per_dataset})")
    typer.echo("ARL histogram: " + ", ".join(f"L{k}={v}" for k, v in r.arl_histogram.items()))


if __name__ == "__main__":
    app()
