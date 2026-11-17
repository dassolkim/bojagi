"""The chat wire format: what the web app sends to `POST /chat` and the server-sent events it gets back. No
dependency on an agent framework, so the HTTP adapter can describe it without pydantic-ai installed."""

from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any, Literal

from pydantic import Field, RootModel

from bojagi._types import Frozen


class ChatTurn(Frozen):
    role: Literal["user", "assistant"]
    content: str


class ChatInfo(Frozen):
    model: str  # e.g. openai:gpt-4o
    locality: Literal["local", "external"]
    hidden_datasets: tuple[str, ...]  # restricted datasets this model is not shown (ADR-003)


class ChatRequest(Frozen):
    messages: tuple[
        ChatTurn, ...
    ]  # the conversation so far; the last turn is the user's new question


class TextDelta(Frozen):
    type: Literal["text"] = "text"
    delta: str


class ToolCall(Frozen):
    type: Literal["tool_call"] = "tool_call"
    call_id: str
    tool: str
    args: dict[str, Any]


class ToolResult(Frozen):
    type: Literal["tool_result"] = "tool_result"
    call_id: str
    tool: str
    ok: bool  # False: the tool refused (bad SQL, unknown dataset) and the agent was told why
    summary: str  # one line for the UI, e.g. "12 rows" or the refusal text
    content: Any  # the tool's answer as JSON, rows capped for display; None when too large to show


class Done(Frozen):
    type: Literal["done"] = "done"
    tool_calls: int
    input_tokens: int | None
    output_tokens: int | None


class Failed(Frozen):
    type: Literal["error"] = "error"
    message: str


ChatEvent = Annotated[
    TextDelta | ToolCall | ToolResult | Done | Failed, Field(discriminator="type")
]


class ChatEventSchema(RootModel[ChatEvent]):
    """One `data:` line of the `POST /chat` event stream."""


Chat = Callable[[ChatRequest], AsyncIterator[ChatEvent]]
