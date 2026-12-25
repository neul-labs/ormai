"""Tests for the LangChain/LangGraph integration."""

import json
from datetime import datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

pytest.importorskip("langchain_core")

from langchain_core.messages import ToolMessage
from pydantic import BaseModel

from ormai.core.context import RunContext
from ormai.core.dsl import QueryResult
from ormai.core.types import FieldMetadata, ModelMetadata, SchemaMetadata
from ormai.integrations.langgraph import create_ormai_toolkit, ormai_to_langchain_tool
from ormai.policy.models import ModelPolicy, Policy
from ormai.tools.base import Tool
from ormai.tools.generic import QueryTool
from ormai.tools.registry import ToolRegistry


def make_query_tool():
    schema = SchemaMetadata(
        models={
            "Order": ModelMetadata(
                name="Order",
                table_name="orders",
                primary_key="id",
                fields={"id": FieldMetadata(name="id", field_type="integer", nullable=False)},
            )
        }
    )
    policy = Policy(models={"Order": ModelPolicy(allowed=True)})
    adapter = MagicMock()
    adapter.compile_query.return_value = object()
    adapter.execute_query = AsyncMock(return_value=QueryResult(data=[{"id": 1}]))
    return QueryTool(adapter=adapter, policy=policy, schema=schema)


class SampleInput(BaseModel):
    query: str


class SampleTool(Tool):
    name = "sample"
    description = "A sample tool for testing"
    input_schema = SampleInput

    async def execute(
        self,
        _input: SampleInput,
        _ctx: RunContext,
    ) -> dict:
        return {"success": True, "message": "Tool executed"}


def test_create_ormai_toolkit_get_tools():
    registry = ToolRegistry()
    registry.register(SampleTool())

    toolkit = create_ormai_toolkit(registry)
    tools = toolkit.get_tools()

    assert len(tools) == 1
    assert tools[0].name == "sample"
    assert toolkit.get_tool("sample") is tools[0]
    assert toolkit.get_tool("missing") is None


@pytest.mark.asyncio
async def test_langchain_tool_invocation():
    registry = ToolRegistry()
    registry.register(SampleTool())

    toolkit = create_ormai_toolkit(registry)
    tools = toolkit.get_tools()

    message = await tools[0].ainvoke(
        {"name": "sample", "args": {"query": "hello"}, "id": "call-1", "type": "tool_call"}
    )

    assert isinstance(message, ToolMessage)
    assert message.artifact["success"] is True
    assert message.artifact["data"] == {"success": True, "message": "Tool executed"}
    assert json.loads(message.content) == message.artifact


class RichInput(BaseModel):
    query: str


class RichTool(Tool):
    name = "rich"
    description = "Returns datetimes and decimals"
    input_schema = RichInput

    async def execute(
        self,
        _input: RichInput,
        _ctx: RunContext,
    ) -> dict:
        return {
            "created": datetime(2026, 1, 2, 3, 4, 5),
            "price": Decimal("12.50"),
        }


@pytest.mark.asyncio
async def test_langchain_tool_content_is_json():
    """The model must see JSON text, not a Python repr, and keep the structured artifact."""
    registry = ToolRegistry()
    registry.register(RichTool())

    toolkit = create_ormai_toolkit(registry)
    tools = toolkit.get_tools()

    message = await tools[0].ainvoke(
        {"name": "rich", "args": {"query": "hello"}, "id": "call-2", "type": "tool_call"}
    )

    assert isinstance(message, ToolMessage)
    parsed = json.loads(message.content)
    assert parsed["data"]["created"] == "2026-01-02T03:04:05"
    assert parsed["data"]["price"] == "12.50"
    assert message.artifact == parsed  # JSON-safe artifact for downstream nodes


def test_langchain_tool_uses_tool_input_schema():
    lc_tool = ormai_to_langchain_tool(make_query_tool())

    where = lc_tool.args_schema.model_json_schema()["properties"]["where"]
    where_types = [option.get("type") for option in where.get("anyOf", [where])]
    assert "array" in where_types
    assert "string" not in where_types


@pytest.mark.asyncio
async def test_langchain_tool_accepts_optional_list_input():
    lc_tool = ormai_to_langchain_tool(make_query_tool())

    result = await lc_tool.ainvoke(
        {"model": "Order", "where": [{"field": "id", "op": "eq", "value": 1}]}
    )

    payload = json.loads(result)
    assert payload["success"] is True
    assert payload["data"]["data"] == [{"id": 1}]


def test_langchain_tool_sync_invoke_raises_clear_error():
    lc_tool = ormai_to_langchain_tool(make_query_tool())

    with pytest.raises(NotImplementedError, match="sync invocation"):
        lc_tool.invoke({"model": "Order"})
