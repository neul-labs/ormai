"""
Tests for underscore aliases of dotted tool names (db.query <-> db_query).
"""

from typing import Any

import pytest
from pydantic import BaseModel

from ormai.core.context import Principal, RunContext
from ormai.mcp.server import McpServer
from ormai.tools.base import Tool
from ormai.tools.registry import ToolRegistry, underscore_name


class EmptyInput(BaseModel):
    pass


def make_tool(tool_name: str, payload: str) -> Tool:
    class _Tool(Tool):
        name = tool_name
        description = f"{tool_name} tool"
        input_schema = EmptyInput

        async def execute(self, input: EmptyInput, ctx: RunContext) -> Any:
            return payload

    return _Tool()


@pytest.fixture
def ctx() -> RunContext:
    return RunContext(principal=Principal(tenant_id="t", user_id="u"), db=None)


@pytest.fixture
def registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(make_tool("db.query", "query"))
    reg.register(make_tool("db.describe_schema", "schema"))
    return reg


def test_underscore_name() -> None:
    assert underscore_name("db.query") == "db_query"
    assert underscore_name("db.bulk_update") == "db_bulk_update"
    assert underscore_name("plain") == "plain"


def test_get_and_contains_accept_alias(registry: ToolRegistry) -> None:
    assert registry.get("db_query") is registry.get("db.query")
    assert "db_query" in registry
    assert "db.query" in registry
    assert "db_missing" not in registry
    assert registry.resolve("db_describe_schema") == "db.describe_schema"
    assert registry.resolve("nope") is None


async def test_execute_accepts_alias(registry: ToolRegistry, ctx: RunContext) -> None:
    result = await registry.execute("db_query", {}, ctx)
    assert result.success
    assert result.data == "query"


def test_list_keeps_registered_names(registry: ToolRegistry) -> None:
    assert registry.list() == ["db.query", "db.describe_schema"]


def test_get_schemas_name_style(registry: ToolRegistry) -> None:
    assert [s["name"] for s in registry.get_schemas()] == ["db.query", "db.describe_schema"]
    assert [s["name"] for s in registry.get_schemas(name_style="underscore")] == [
        "db_query",
        "db_describe_schema",
    ]
    # The tool's own schema is not mutated by the underscore listing.
    assert registry.get_schemas()[0]["name"] == "db.query"
    with pytest.raises(ValueError):
        registry.get_schemas(name_style="camel")


def test_exact_name_wins_over_alias(ctx: RunContext) -> None:
    reg = ToolRegistry()
    reg.register(make_tool("db.query", "dotted"))
    reg.register(make_tool("db_query", "underscore"))
    tool = reg.get("db_query")
    assert tool is not None and tool.name == "db_query"


def test_unregister_by_alias(registry: ToolRegistry) -> None:
    registry.unregister("db_query")
    assert "db.query" not in registry


async def test_mcp_server_lists_underscore_names_and_accepts_both(
    registry: ToolRegistry,
) -> None:
    server = McpServer(toolset=registry, enforce_auth=False)
    assert [t["name"] for t in server.get_tools()] == ["db_query", "db_describe_schema"]
    for name in ("db_query", "db.query"):
        result = await server.call_tool(name, {})
        assert result["success"] is True
        assert result["data"] == "query"


def test_mcp_server_dotted_style(registry: ToolRegistry) -> None:
    server = McpServer(toolset=registry, enforce_auth=False, tool_name_style="dotted")
    assert [t["name"] for t in server.get_tools()] == ["db.query", "db.describe_schema"]
    with pytest.raises(ValueError):
        McpServer(toolset=registry, enforce_auth=False, tool_name_style="camel")
