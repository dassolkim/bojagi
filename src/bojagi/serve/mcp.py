"""Thin MCP adapter: every @tool method of Catalog becomes an MCP tool. Input schemas come from the signatures,
output schemas from the pydantic return types; nothing is described twice. The one thing it adds: an
AgentError reaches the agent with its message (the SDK hides the text of ordinary exceptions)."""

import functools
from collections.abc import Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from bojagi.serve._catalog import AgentError, Catalog


def _expose(fn: Callable) -> Callable:
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AgentError as e:
            raise ToolError(str(e)) from e

    return run


def build_server(catalog: Catalog) -> MCPServer:
    server = MCPServer("airt", instructions=catalog.instructions())
    for name, fn in catalog.tools().items():
        server.tool(name=name)(_expose(fn))
    return server
