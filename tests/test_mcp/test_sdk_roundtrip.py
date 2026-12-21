"""
Round-trip tests for McpServer.to_mcp_server() against the installed MCP SDK.

These run with whichever MCP SDK major version is installed (1.x or 2.x), so
an SDK API change shows up as a test failure instead of an AttributeError at
startup.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from pydantic import BaseModel

from ormai.core.context import RunContext
from ormai.mcp.server import McpServerFactory
from ormai.tools.base import Tool
from ormai.tools.registry import ToolRegistry

pytest.importorskip("mcp")


class EchoInput(BaseModel):
    model: str


class EchoTool(Tool):
    name = "db.query"
    description = "Echo the model name"
    input_schema = EchoInput

    async def execute(self, input: EchoInput, ctx: RunContext) -> dict[str, Any]:
        return {"rows": [input.model]}


@asynccontextmanager
async def connect(server: Any) -> AsyncIterator[Any]:
    """Open an in-process client session for either SDK major version."""
    try:
        from mcp import Client  # MCP SDK 2.x
    except ImportError:
        from mcp.shared.memory import create_connected_server_and_client_session

        async with create_connected_server_and_client_session(server) as session:
            yield session
        return
    async with Client(server) as client:
        yield client


def field(obj: Any, camel: str, snake: str) -> Any:
    """Read a result field; SDK 2.x client models use snake_case attribute names."""
    return getattr(obj, snake) if hasattr(obj, snake) else getattr(obj, camel)


@pytest.fixture
def mcp_server() -> Any:
    registry = ToolRegistry()
    registry.register(EchoTool())
    return McpServerFactory(toolset=registry, enforce_auth=False).build().to_mcp_server()


async def test_list_tools_round_trip(mcp_server: Any) -> None:
    async with connect(mcp_server) as client:
        result = await client.list_tools()
    names = [tool.name for tool in result.tools]
    assert names == ["db_query"]
    assert (
        field(result.tools[0], "inputSchema", "input_schema")["properties"]["model"]["type"]
        == "string"
    )


@pytest.mark.parametrize("name", ["db_query", "db.query"])
async def test_call_tool_round_trip(mcp_server: Any, name: str) -> None:
    async with connect(mcp_server) as client:
        result = await client.call_tool(name, {"model": "Order"})
    assert not field(result, "isError", "is_error")
    structured = field(result, "structuredContent", "structured_content")
    assert structured["success"] is True
    assert structured["data"] == {"rows": ["Order"]}
    assert '"Order"' in result.content[0].text


async def test_dotted_listing_is_still_available() -> None:
    registry = ToolRegistry()
    registry.register(EchoTool())
    server = (
        McpServerFactory(toolset=registry, enforce_auth=False, tool_name_style="dotted")
        .build()
        .to_mcp_server()
    )
    async with connect(server) as client:
        result = await client.list_tools()
    assert [tool.name for tool in result.tools] == ["db.query"]
