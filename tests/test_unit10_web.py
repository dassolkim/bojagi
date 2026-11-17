"""L6 browser E2E: the researcher flows (search, dictionary, SQL, provenance) in headless Chromium against a real
uvicorn server over a workspace onboarded from data/raw. The web app is a client of the HTTP API only."""

import re
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from playwright.sync_api import Browser, Page, expect, sync_playwright
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from bojagi.domains.bio import PACK
from bojagi.intake import http_intake
from bojagi.serve.chat import build_chat
from bojagi.serve.http import ChatInfo, build_app
from bojagi.workspace import Workspace

CH = "chembl/CHEMBL240_IC50"


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """Module-scoped on purpose: the sync API runs an event loop on this thread until it is stopped, so stopping
    it with the module leaves later tests free to call asyncio.run."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    ctx = browser.new_context()
    yield ctx.new_page()
    ctx.close()


def _serve(app: FastAPI) -> Iterator[str]:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="session")
def web_url(onboarded) -> Iterator[str]:
    yield from _serve(build_app(onboarded[0].catalog()))


CSV = b"SMILES,PIC50\nCCO,6.1\nCCN,5.2\n"
ZENODO = {
    "/api/records/5807719": {
        "id": 5807719,
        "doi": "10.5281/zenodo.5807719",
        "metadata": {"title": "Highly curated hERG dataset", "license": {"id": "cc-by-4.0"}},
        "files": [
            {
                "key": "hERG.csv",
                "size": len(CSV),
                "links": {"self": "https://zenodo.org/api/records/5807719/files/hERG.csv/content"},
            },
            {"key": "README.pdf", "size": 1, "links": {"self": "https://zenodo.org/r.pdf"}},
        ],
    },
    "/api/records/5807719/files/hERG.csv/content": CSV,
}


def _zenodo(req: httpx.Request) -> httpx.Response:
    body = ZENODO.get(req.url.path)
    if body is None:
        return httpx.Response(404)
    return (
        httpx.Response(200, content=body)
        if isinstance(body, bytes)
        else httpx.Response(200, json=body)
    )


@pytest.fixture
def intake_url(tmp_path: Path) -> Iterator[str]:
    ws = Workspace(tmp_path / ".airt", pack=PACK)
    client = httpx.Client(transport=httpx.MockTransport(_zenodo))
    yield from _serve(build_app(ws.catalog(), intake=http_intake(ws, client=client)))


def test_search_to_dictionary(page: Page, web_url: str) -> None:
    page.goto(f"{web_url}/ui/")
    page.get_by_label("검색어").fill("hERG IC50")
    page.get_by_role("button", name="검색").click()
    card = page.locator(f'.card[data-dataset="{CH}"]')
    expect(card).to_be_visible()
    expect(card.get_by_test_id("arl")).to_have_text(re.compile(r"ARL L[0-4]"))
    expect(card).to_contain_text("CC-BY-SA-3.0")
    expect(card).to_contain_text("measurement 19,130행")
    card.get_by_role("link", name="CHEMBL240_IC50").first.click()

    expect(page.get_by_test_id("attention").first).to_be_visible()
    measurement = page.locator('section[data-table="measurement"]')
    value_nm = measurement.get_by_test_id("dictionary").locator("tr", has_text="value_nM")
    expect(value_nm.first).to_contain_text("nM")
    relation = measurement.get_by_test_id("dictionary").locator("tr", has_text="censored")
    expect(relation.first).to_contain_text("relation")
    expect(measurement.get_by_test_id("caveat").first).to_contain_text("not comparable")


def test_example_to_provenance(page: Page, web_url: str) -> None:
    page.goto(f"{web_url}/ui/dataset.html?id={quote(CH)}")
    measurement = page.locator('section[data-table="measurement"]')
    measurement.get_by_role("link", name="SQL 놀이터에서 열기").first.click()
    expect(page).to_have_url(re.compile(r"sql\.html\?sql="))
    result = page.get_by_test_id("result")
    expect(result.locator("tbody tr").first).to_be_visible()
    row = result.locator("tbody tr", has_text=CH).first
    row.get_by_test_id("record-link").click()

    expect(page).to_have_url(re.compile(r"provenance\.html"))
    expect(page.get_by_test_id("evidence-document")).to_have_attribute(
        "href", re.compile(r"^https://www\.ebi\.ac\.uk/chembl/explore/document/CHEMBL\d+$")
    )
    expect(page.get_by_test_id("evidence-assay")).to_have_attribute(
        "href", re.compile(r"/chembl/explore/assay/CHEMBL\d+$")
    )
    expect(page.get_by_test_id("location")).to_have_text(re.compile(r"^page_\d+\.json:.*\[\d+\]$"))
    expect(page.get_by_test_id("verification")).to_have_text("모두 통과")


def test_sql_refusal_then_valid(page: Page, web_url: str) -> None:
    page.goto(f"{web_url}/ui/sql.html")
    sql = page.get_by_label("SQL")
    sql.fill("SELECT * FROM read_csv('/etc/passwd')")
    page.get_by_role("button", name="실행").click()
    error = page.get_by_test_id("error")
    expect(error).to_contain_text("access refused")
    expect(page.locator("table")).to_have_count(0)

    sql.fill("SELECT dataset_id, count(*) AS n FROM measurement GROUP BY 1 ORDER BY 1")
    sql.press("ControlOrMeta+Enter")
    expect(page.locator("table")).to_have_count(1)
    expect(error).to_have_count(0)
    expect(page.locator("tbody tr").first).to_contain_text("chembl/CHEMBL240_IC50")


def test_truncated_notice(page: Page, web_url: str) -> None:
    page.goto(f"{web_url}/ui/sql.html")
    page.get_by_label("SQL").fill("SELECT dataset_id, record_id FROM measurement")
    page.locator("#max_rows").fill("5")
    page.get_by_role("button", name="실행").click()
    expect(page.get_by_test_id("truncated")).to_contain_text("max_rows 도달")
    expect(page.locator("tbody tr")).to_have_count(5)


def test_report_shows_metrics_and_eval(page: Page, web_url: str) -> None:
    page.goto(f"{web_url}/ui/report.html")
    expect(page.get_by_test_id("데이터셋")).to_have_text("6")
    expect(page.locator(".bars .bar")).to_have_count(5)
    expect(page.get_by_text("오라클 평가")).to_be_visible()


def test_every_page_loads_clean(page: Page, web_url: str) -> None:
    problems: list[str] = []
    page.on(
        "console", lambda m: problems.append(f"console {m.text}") if m.type == "error" else None
    )
    page.on("pageerror", lambda e: problems.append(f"pageerror {e}"))
    page.on("requestfailed", lambda r: problems.append(f"failed {r.url}"))
    page.on(
        "response",
        lambda r: problems.append(f"http {r.status} {r.url}") if r.status >= 400 else None,
    )
    urls = [
        "/ui/",
        f"/ui/dataset.html?id={quote(CH)}",
        "/ui/dataset.html?id=tdc/herg",
        "/ui/sql.html?sql=" + quote("SELECT dataset_id, record_id FROM measurement LIMIT 3"),
        f"/ui/provenance.html?dataset={quote(CH)}&record=305156",
        "/ui/report.html",
    ]
    for u in urls:
        page.goto(web_url + u, wait_until="networkidle")
        expect(page.locator("nav.top")).to_be_visible()
        expect(page.locator("h1")).to_be_visible()
    assert problems == []
    assert page.goto(web_url + "/").url.endswith("/ui/")


def test_add_by_doi_then_open_the_new_dataset(page: Page, intake_url: str) -> None:
    page.goto(f"{intake_url}/ui/intake.html")
    page.get_by_label("DOI 또는 URL").fill("doi:10.5281/zenodo.5807719")
    page.get_by_role("button", name="가져오기").click()

    expect(page.get_by_test_id("intake-summary")).to_have_text("레코드 1개, 데이터셋 1개 등록")
    card = page.locator('.card[data-record="zenodo/5807719"]')
    expect(card).to_contain_text("CC-BY-4.0")
    expect(card).to_contain_text("README.pdf: not a tabular file")
    card.get_by_role("link", name="zenodo/5807719").click()
    expect(page).to_have_url(re.compile(r"dataset\.html\?id=zenodo%2F5807719"))
    expect(page.get_by_test_id("arl").first).to_be_visible()

    page.goto(f"{intake_url}/ui/intake.html")
    page.get_by_label("DOI 또는 URL").fill("https://example.org/page")
    page.get_by_role("button", name="가져오기").click()
    expect(page.get_by_test_id("error")).to_contain_text("supported")


async def _two_step_agent(messages, info: AgentInfo):
    done = sum(p.part_kind == "tool-return" for m in messages for p in m.parts)
    if done == 0:
        sql = "SELECT dataset_id, count(*) AS n FROM measurement GROUP BY 1 ORDER BY 1"
        yield {
            0: DeltaToolCall(name="query_sql", json_args=f'{{"sql": "{sql}"}}', tool_call_id="q")
        }
    else:
        yield "측정값이 있는 데이터셋은 "
        yield "6개입니다."


@pytest.fixture(scope="module")
def chat_url(onboarded) -> Iterator[str]:
    cat = onboarded[0].catalog()
    chat = build_chat(cat, FunctionModel(stream_function=_two_step_agent))
    info = ChatInfo(model="openai:gpt-5", locality="external", hidden_datasets=("kbds/x",))
    yield from _serve(build_app(cat, chat=chat, chat_info=info))


def test_chat_streams_the_answer_with_its_query_as_evidence(page: Page, chat_url: str) -> None:
    page.goto(f"{chat_url}/ui/chat.html")
    expect(page.get_by_test_id("chat-model")).to_contain_text("openai:gpt-5 (외부 API)")
    expect(page.get_by_test_id("chat-model")).to_contain_text("kbds/x")
    page.get_by_label("질문").fill("측정값이 있는 데이터셋은 몇 개?")
    page.get_by_role("button", name="보내기").click()

    answer = page.get_by_test_id("answer")
    expect(answer).to_contain_text("6개입니다.")
    call = answer.get_by_test_id("tool-call")
    expect(call).to_contain_text("query_sql")
    expect(call).to_contain_text("6 rows")
    expect(answer.get_by_test_id("done")).to_contain_text("도구 호출 1회")
    call.get_by_text("인자와 결과").click()
    expect(call.locator("tbody tr")).to_have_count(6)
    call.get_by_role("link", name="SQL 놀이터에서 열기").click()
    expect(page).to_have_url(re.compile(r"sql\.html\?sql=SELECT"))
