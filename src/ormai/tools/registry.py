"""
Tool registry for managing available tools.
"""

from __future__ import annotations

from typing import Any

from ormai.core.context import RunContext
from ormai.tools.base import Tool, ToolResult


def underscore_name(name: str) -> str:
    """
    Return the underscore form of a tool name (``db.query`` -> ``db_query``).

    Some MCP hosts and LLM APIs only accept ``[a-zA-Z0-9_-]`` in tool names
    and rewrite or reject dotted names, so every dotted tool name also answers
    to its underscore form.
    """
    return name.replace(".", "_")


class ToolRegistry:
    """
    Registry for managing OrmAI tools.

    The registry:
    - Stores available tools by name
    - Provides tool discovery for LLMs
    - Routes tool calls to implementations

    Tool names: a tool registered as ``db.query`` can also be looked up and
    called as ``db_query``. The canonical (registered) name always wins if a
    different tool is registered under the underscore name itself.
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool."""
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        """Unregister a tool by its name or its underscore alias."""
        tool = self.get(name)
        if tool is not None:
            self._tools.pop(tool.name, None)

    def resolve(self, name: str) -> str | None:
        """
        Resolve a tool name or underscore alias to the registered name.

        Returns None if no tool matches.
        """
        if name in self._tools:
            return name
        for registered in self._tools:
            if underscore_name(registered) == name:
                return registered
        return None

    def get(self, name: str) -> Tool | None:
        """Get a tool by name or by its underscore alias (``db_query``)."""
        resolved = self.resolve(name)
        return self._tools[resolved] if resolved is not None else None

    def list(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    def all(self) -> list[Tool]:
        """Get all registered tools."""
        return list(self._tools.values())

    async def execute(
        self,
        name: str,
        input: dict[str, Any],
        ctx: RunContext,
    ) -> ToolResult:
        """
        Execute a tool by name.

        Returns a ToolResult with the output or error.
        """
        tool = self.get(name)
        if tool is None:
            return ToolResult.fail(
                {
                    "code": "TOOL_NOT_FOUND",
                    "message": f"Tool '{name}' not found",
                    "retry_hints": [f"Available tools: {', '.join(self.list())}"],
                }
            )

        return await tool.run(input, ctx)

    def get_schemas(self, name_style: str = "dotted") -> list[dict[str, Any]]:
        """
        Get JSON schemas for all registered tools.

        Used for LLM tool descriptions and MCP exposure.

        Args:
            name_style: ``"dotted"`` (default) lists tools under their
                registered names (``db.query``); ``"underscore"`` lists them
                under underscore names (``db_query``), which every MCP host
                and LLM API accepts. Both forms can be called.
        """
        if name_style not in ("dotted", "underscore"):
            raise ValueError(f"name_style must be 'dotted' or 'underscore', got {name_style!r}")
        schemas = [tool.get_json_schema() for tool in self._tools.values()]
        if name_style == "underscore":
            for schema in schemas:
                schema["name"] = underscore_name(schema["name"])
        return schemas

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return self.resolve(name) is not None
