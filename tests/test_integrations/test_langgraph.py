
"""Tests for the LangChain/LangGraph integration."""

import pytest

pytest.importorskip("langchain_core")

from pydantic import BaseModel, ValidationError

from ormai.core.context import RunContext
from ormai.integrations.langgraph import (
    _json_type_to_python,
    _schema_to_pydantic,
    create_ormai_toolkit,
)
from ormai.tools.base import Tool
from ormai.tools.registry import ToolRegistry


@pytest.mark.parametrize(
    ("json_type", "expected"),
    [
        ("string", str),
        ("integer", int),
        ("number", float),
        ("boolean", bool),
        ("array", list),
        ("object", dict),
        ("unknown", str),
    ],
)
def test_json_type_to_python(json_type, expected):
    assert _json_type_to_python(json_type) is expected


def test_schema_to_pydantic_required_and_optional_fields():
    schema = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "The user's name",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of results",
            },
        },
        "required": ["name"],
    }

    model = _schema_to_pydantic(schema)

    instance = model(name="Daniel")

    assert instance.name == "Daniel"
    assert instance.limit is None

    with pytest.raises(ValidationError):
        model()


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

    result = await tools[0].ainvoke({"query": "hello"})

    assert result["success"] is True
    assert result["data"] == {
        "success": True,
        "message": "Tool executed",
    }
