"""A chat agent over the catalog for the web app: the same tools MCP serves, called in process, streamed as
`ChatEvent`s. Needs the `agents` extra (pydantic-ai). An external model (openai:, anthropic:) is accepted only
with a catalog opened for that model's sink, so restricted datasets never reach it (ADR-003).

    chat = build_chat(ws.catalog(sink=ModelSpec.parse(m).sink), m)
    async for event in chat(ChatRequest(messages=(ChatTurn(role="user", content="..."),))): ...
"""

import functools
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry, Tool
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.run import AgentRunResultEvent
from pydantic_ai.usage import UsageLimits

from bojagi.serve._catalog import AgentError, Catalog
from bojagi.serve._chat import (
    Chat,
    ChatEvent,
    ChatRequest,
    Done,
    Failed,
    TextDelta,
    ToolCall,
    ToolResult,
)
from bojagi.serve.models import ModelSpec, make_model

SHOW_ROWS = 50  # rows of a query result the UI shows; the agent always gets the full result
SHOW_CHARS = 60_000

CHAT_RULES = (
    "Answer in the user's language. Use the tools; never invent numbers. After a query, state the result and "
    "name the dataset_id and record_id of the rows it rests on so the user can open their provenance."
)


def _tool(fn: Callable) -> Tool:
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AgentError as e:
            raise ModelRetry(str(e)) from e

    return Tool(run, takes_ctx=False, max_retries=5)


def _system(catalog: Catalog) -> str:
    """Read per run, so a dataset added through intake is known to the next question."""
    cards = [
        (catalog.store.build_dir(a.build_id) / "SKILL.md").read_text()
        for _, a in sorted(catalog.datasets.items())
    ]
    return "\n\n---\n\n".join([catalog.instructions(), CHAT_RULES, *cards])


def _shown(content: Any) -> tuple[str, Any]:
    data = content.model_dump(mode="json") if isinstance(content, BaseModel) else content
    if isinstance(content, list):
        data = [c.model_dump(mode="json") if isinstance(c, BaseModel) else c for c in content]
        summary = f"{len(content)} items"
    elif isinstance(data, dict) and "rows" in data:
        n = len(data["rows"])
        summary = f"{n} rows" + (" (truncated)" if data.get("truncated") else "")
        data = {**data, "rows": data["rows"][:SHOW_ROWS]}
    else:
        summary = "ok"
    if len(json.dumps(data, default=str)) > SHOW_CHARS:
        return summary, None
    return summary, data


def _history(req: ChatRequest) -> list[ModelMessage]:
    return [
        ModelRequest(parts=[UserPromptPart(t.content)])
        if t.role == "user"
        else ModelResponse(parts=[TextPart(t.content)])
        for t in req.messages[:-1]
    ]


def build_chat(catalog: Catalog, model: Model | str, *, max_tool_calls: int = 16) -> Chat:
    if isinstance(model, str):
        spec = ModelSpec.parse(model)
        if spec.sink.locality == "external" and (
            catalog.sink is None or catalog.sink.locality != "external"
        ):
            raise ValueError(f"{spec} is external: open the catalog with sink={spec.sink}")
        model = make_model(spec)
    agent = Agent(
        model,
        tools=[_tool(fn) for fn in catalog.tools().values()],
    )

    async def chat(req: ChatRequest) -> AsyncIterator[ChatEvent]:
        if not req.messages or req.messages[-1].role != "user":
            yield Failed(message="the last message must be the user's question")
            return
        calls = 0
        try:
            async with agent.run_stream_events(
                req.messages[-1].content,
                message_history=_history(req),
                instructions=_system(catalog),
                usage_limits=UsageLimits(
                    tool_calls_limit=max_tool_calls, request_limit=max_tool_calls * 2
                ),
            ) as events:
                async for ev in events:
                    if (
                        isinstance(ev, PartStartEvent)
                        and isinstance(ev.part, TextPart)
                        and ev.part.content
                    ):
                        yield TextDelta(delta=ev.part.content)
                    elif isinstance(ev, PartDeltaEvent) and isinstance(ev.delta, TextPartDelta):
                        yield TextDelta(delta=ev.delta.content_delta)
                    elif isinstance(ev, FunctionToolCallEvent):
                        calls += 1
                        yield ToolCall(
                            call_id=ev.part.tool_call_id,
                            tool=ev.part.tool_name,
                            args=ev.part.args_as_dict(),
                        )
                    elif isinstance(ev, FunctionToolResultEvent):
                        part = ev.part
                        if part.outcome == "success":
                            summary, content = _shown(part.content)
                            yield ToolResult(
                                call_id=part.tool_call_id,
                                tool=part.tool_name,
                                ok=True,
                                summary=summary,
                                content=content,
                            )
                        else:
                            yield ToolResult(
                                call_id=part.tool_call_id,
                                tool=part.tool_name,
                                ok=False,
                                summary=part.content
                                if isinstance(part.content, str)
                                else part.model_response_str(),
                                content=None,
                            )
                    elif isinstance(ev, AgentRunResultEvent):
                        usage = ev.result.usage
                        yield Done(
                            tool_calls=calls,
                            input_tokens=usage.input_tokens,
                            output_tokens=usage.output_tokens,
                        )
        except UsageLimitExceeded:
            yield Failed(message=f"stopped after {max_tool_calls} tool calls without an answer")
        except Exception as e:  # the stream is already open: report instead of a broken connection
            yield Failed(message=f"{type(e).__name__}: {str(e)[:500]}")

    return chat
