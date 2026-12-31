"""
LangGraph integration for OrmAI.

Provides tools compatible with LangGraph and LangChain.
"""

import json
from collections.abc import Callable
from typing import Any

from ormai.core.context import Principal, RunContext
from ormai.tools.registry import ToolRegistry

try:
    from langchain_core.tools import StructuredTool

    HAS_LANGCHAIN = True
except ImportError:
    HAS_LANGCHAIN = False
    StructuredTool = None  # type: ignore[assignment]


def ormai_to_langchain_tool(
    tool: Any,
    get_context: Callable[[], RunContext] | None = None,
    context: RunContext | None = None,
) -> Any:
    """
    Convert an OrmAI tool to a LangChain/LangGraph tool.

    Args:
        tool: The OrmAI tool instance
        get_context: Function to get RunContext for each call
        context: Static context to use for all calls

    Returns:
        A LangChain StructuredTool
    """
    if not HAS_LANGCHAIN:
        raise ImportError("LangChain is not installed. Install with: pip install langchain-core")

    schema = tool.get_json_schema()

    async def _call_tool(**kwargs: Any) -> tuple[str, dict[str, Any]]:
        """Call the OrmAI tool."""
        # Get context
        if get_context:
            ctx = get_context()
        elif context is not None:
            ctx = context
        else:
            ctx = RunContext(
                principal=Principal(tenant_id="default", user_id="anonymous"),
                db=None,
            )

        # Execute tool and return JSON for the model plus the structured
        # value as the artifact, so LangChain does not str() a Python dict.
        result = await tool.run(kwargs, ctx)
        payload = result.model_dump(mode="json")
        return json.dumps(payload), payload

    return StructuredTool.from_function(
        name=schema["name"],
        description=schema["description"],
        args_schema=tool.input_schema,
        coroutine=_call_tool,
        response_format="content_and_artifact",
    )


def ormai_toolset_to_langchain(
    toolset: ToolRegistry,
    get_context: Callable[[], RunContext] | None = None,
    context: RunContext | None = None,
) -> list[Any]:
    """
    Convert an OrmAI toolset to LangChain/LangGraph tools.

    Args:
        toolset: The OrmAI tool registry
        get_context: Function to get RunContext for each call
        context: Static context to use for all calls

    Returns:
        List of LangChain StructuredTool instances
    """
    if not HAS_LANGCHAIN:
        raise ImportError("LangChain is not installed. Install with: pip install langchain-core")

    tools = []
    for tool in toolset.all():
        lc_tool = ormai_to_langchain_tool(tool, get_context, context)
        tools.append(lc_tool)

    return tools


class OrmAIToolkit:
    """
    LangGraph-compatible toolkit for OrmAI.

    Provides tools for database operations that can be used with LangGraph agents.

    Usage:
        from langgraph.prebuilt import create_react_agent
        from ormai.integrations.langgraph import OrmAIToolkit

        toolkit = OrmAIToolkit(toolset)
        agent = create_react_agent(llm, toolkit.get_tools())
    """

    def __init__(
        self,
        toolset: ToolRegistry,
        get_context: Callable[[], RunContext] | None = None,
    ) -> None:
        """
        Initialize the toolkit.

        Args:
            toolset: The OrmAI tool registry
            get_context: Function to get RunContext for each call
        """
        if not HAS_LANGCHAIN:
            raise ImportError(
                "LangChain is not installed. Install with: pip install langchain-core"
            )

        self.toolset = toolset
        self.get_context = get_context
        self._tools: list[Any] | None = None

    def get_tools(self) -> list[Any]:
        """Get all tools as LangChain tools."""
        if self._tools is None:
            self._tools = ormai_toolset_to_langchain(
                self.toolset,
                get_context=self.get_context,
            )
        return self._tools

    def get_tool(self, name: str) -> Any | None:
        """Get a specific tool by name."""
        for tool in self.get_tools():
            if tool.name == name:
                return tool
        return None


def create_ormai_toolkit(
    toolset: ToolRegistry,
    get_context: Callable[[], RunContext] | None = None,
) -> OrmAIToolkit:
    """
    Create a LangGraph-compatible toolkit from OrmAI toolset.

    Usage:
        from ormai.integrations.langgraph import create_ormai_toolkit

        toolkit = create_ormai_toolkit(toolset)
        tools = toolkit.get_tools()
    """
    return OrmAIToolkit(toolset, get_context)
