"""T12: the web chat streams the agent's text, every tool call and its result (the evidence) as server-sent events.
A scripted FunctionModel stands in for the LLM, so the stream is deterministic and needs no Ollama."""

import asyncio
import json

import httpx
import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

from bojagi.serve.chat import build_chat
from bojagi.serve.http import build_app

SQL = "SELECT dataset_id, count(*) AS n FROM measurement GROUP BY 1 ORDER BY 1"


def _tool_returns(messages: list[ModelMessage]) -> int:
    return sum(p.part_kind in ("tool-return", "retry-prompt") for m in messages for p in m.parts)


async def scripted(messages: list[ModelMessage], info: AgentInfo):
    """First a query that fails, then the right one, then the answer."""
    step = _tool_returns(messages)
    if step == 0:
        yield {
            0: DeltaToolCall(
                name="query_sql", json_args='{"sql": "SELECT * FROM nope"}', tool_call_id="a"
            )
        }
    elif step == 1:
        yield {
            0: DeltaToolCall(name="query_sql", json_args=json.dumps({"sql": SQL}), tool_call_id="b")
        }
    else:
        yield "Six datasets "
        yield "have measurements."


def _events(body: str) -> list[dict]:
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


def _post(app, payload: dict) -> httpx.Response:
    async def go():
        t = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=t, base_url="http://airt.test") as c:
            return await c.post("/chat", json=payload)

    return asyncio.run(go())


@pytest.fixture(scope="module")
def chat_app(onboarded):
    cat = onboarded[0].catalog()
    return build_app(cat, chat=build_chat(cat, FunctionModel(stream_function=scripted)))


def test_the_stream_shows_the_refused_query_the_evidence_and_the_answer(chat_app) -> None:
    r = _post(
        chat_app, {"messages": [{"role": "user", "content": "몇 개 데이터셋에 측정값이 있나?"}]}
    )

    assert r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r.text)
    assert [e["type"] for e in ev] == [
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "text",
        "text",
        "done",
    ]
    refused, evidence = ev[1], ev[3]
    assert refused["ok"] is False and "nope" in refused["summary"]
    assert evidence["ok"] is True and evidence["summary"] == "6 rows"
    assert evidence["content"]["columns"] == ["dataset_id", "n"]
    assert (
        "".join(e["delta"] for e in ev if e["type"] == "text") == "Six datasets have measurements."
    )
    assert ev[-1]["tool_calls"] == 2


def test_a_conversation_must_end_with_the_users_question(chat_app) -> None:
    r = _post(chat_app, {"messages": [{"role": "assistant", "content": "hi"}]})

    assert _events(r.text) == [
        {"type": "error", "message": "the last message must be the user's question"}
    ]


def test_a_server_without_a_chat_model_says_how_to_enable_it(onboarded) -> None:
    r = _post(build_app(onboarded[0].catalog()), {"messages": [{"role": "user", "content": "x"}]})

    assert r.status_code == 400 and "--chat-model" in r.json()["error"]


def test_an_external_model_needs_a_catalog_opened_for_it(
    onboarded, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bojagi.serve.models import ModelSpec

    ws = onboarded[0]
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-used")
    with pytest.raises(ValueError, match="is external"):
        build_chat(ws.catalog(), "openai:gpt-5")
    assert build_chat(ws.catalog(sink=ModelSpec.parse("openai:gpt-5").sink), "openai:gpt-5")


def test_chat_info_names_the_model_and_what_it_cannot_see(onboarded) -> None:
    from bojagi.serve.http import ChatInfo

    cat = onboarded[0].catalog()

    async def get(app):
        t = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=t, base_url="http://airt.test") as c:
            return await c.get("/chat/info")

    assert asyncio.run(get(build_app(cat))).status_code == 400
    info = ChatInfo(model="openai:gpt-5", locality="external", hidden_datasets=("kbds/x",))
    chat = build_chat(cat, FunctionModel(stream_function=scripted))
    got = asyncio.run(get(build_app(cat, chat=chat, chat_info=info))).json()
    assert got == {"model": "openai:gpt-5", "locality": "external", "hidden_datasets": ["kbds/x"]}
