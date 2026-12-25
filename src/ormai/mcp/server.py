"""
MCP server factory.

Creates MCP servers that expose OrmAI tools.
"""

from __future__ import annotations

import json
import logging
import os
import warnings
from collections.abc import Callable
from typing import Any

from ormai.core.context import Principal, RunContext
from ormai.core.errors import AuthenticationError
from ormai.middleware.rate_limit import RateLimiter
from ormai.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

# Environment detection
ORMAI_ENV = os.getenv("ORMAI_ENV", "production").lower()
IS_PRODUCTION = ORMAI_ENV == "production"
IS_DEVELOPMENT = ORMAI_ENV == "development"

# Default principal constants for development use only
# WARNING: These should NEVER be used in production
_DEV_TENANT = "dev-default"
_DEV_USER = "dev-anonymous"


def _is_production_environment() -> bool:
    """
    Detect if running in a production environment.

    Checks ORMAI_ENV environment variable:
    - "production" (default): Returns True
    - "development": Returns False
    - Any other value: Returns True (fail-safe)
    """
    return not IS_DEVELOPMENT


class McpServerFactory:
    """
    Factory for creating MCP servers from OrmAI toolsets.

    The MCP server exposes all registered tools with their JSON schemas,
    handles authentication, and routes tool calls to implementations.

    Security Note:
        By default, enforce_auth is automatically determined based on ORMAI_ENV:
        - production (default): enforce_auth=True (requires auth function)
        - development: enforce_auth=False (allows anonymous access with warnings)

        Always provide an auth function in production. Set ORMAI_ENV=development
        only for local development and testing.

    Example:
        # Production (requires auth)
        server = McpServerFactory(
            toolset=toolset,
            auth=jwt_auth,
            context_builder=default_context_builder,
        ).build()

        # Development (set ORMAI_ENV=development)
        server = McpServerFactory(toolset=toolset).build()
    """

    def __init__(
        self,
        toolset: ToolRegistry,
        auth: Callable[[dict[str, Any]], Principal] | None = None,
        context_builder: Callable[[Principal, Any], RunContext] | None = None,
        enforce_auth: bool | None = None,
        rate_limiter: RateLimiter | None = None,
        tool_name_style: str = "underscore",
    ) -> None:
        """
        Initialize the factory.

        Args:
            toolset: The tool registry to expose
            auth: Optional auth function that extracts Principal from request
            context_builder: Optional function to build RunContext from Principal
            enforce_auth: If True, require auth function. If None (default),
                         auto-detect based on ORMAI_ENV environment variable.
            rate_limiter: Optional rate limiter for request throttling
            tool_name_style: How tools are listed to MCP clients:
                ``"underscore"`` (default, ``db_query``) works on every MCP
                host; ``"dotted"`` keeps the registered names (``db.query``).
                Calls are accepted under either name.
        """
        self.toolset = toolset
        self.tool_name_style = tool_name_style
        self.auth = auth
        self.context_builder = context_builder
        self.rate_limiter = rate_limiter

        # Auto-detect enforce_auth based on environment if not explicitly set
        if enforce_auth is None:
            self.enforce_auth = _is_production_environment()
            if self.enforce_auth and not auth:
                logger.warning(
                    "Running in production mode (ORMAI_ENV=%s) without auth function. "
                    "Set ORMAI_ENV=development for local development, or provide an "
                    "auth function for production use.",
                    ORMAI_ENV,
                )
        else:
            self.enforce_auth = enforce_auth
            if not enforce_auth and _is_production_environment():
                warnings.warn(
                    "enforce_auth=False in production environment. This is insecure. "
                    "Consider setting ORMAI_ENV=development for local development.",
                    UserWarning,
                    stacklevel=2,
                )

    def build(self) -> McpServer:
        """
        Build the MCP server.

        Returns an McpServer instance ready to handle requests.
        """
        return McpServer(
            toolset=self.toolset,
            auth=self.auth,
            context_builder=self.context_builder,
            enforce_auth=self.enforce_auth,
            rate_limiter=self.rate_limiter,
            tool_name_style=self.tool_name_style,
        )


class McpServer:
    """
    MCP server implementation.

    Handles MCP protocol requests and routes them to OrmAI tools.
    """

    def __init__(
        self,
        toolset: ToolRegistry,
        auth: Callable[[dict[str, Any]], Principal] | None = None,
        context_builder: Callable[[Principal, Any], RunContext] | None = None,
        enforce_auth: bool | None = None,
        rate_limiter: RateLimiter | None = None,
        tool_name_style: str = "underscore",
    ) -> None:
        if tool_name_style not in ("dotted", "underscore"):
            raise ValueError(
                f"tool_name_style must be 'dotted' or 'underscore', got {tool_name_style!r}"
            )
        self.toolset = toolset
        self.tool_name_style = tool_name_style
        self.auth = auth
        self.context_builder = context_builder
        self.rate_limiter = rate_limiter
        # Use provided value or auto-detect from environment
        self.enforce_auth = (
            enforce_auth if enforce_auth is not None else _is_production_environment()
        )

    def get_tools(self) -> list[dict[str, Any]]:
        """
        Get the list of available tools with their schemas.

        Returns tool definitions in MCP format, named according to
        ``tool_name_style``. Either name form can be passed to ``call_tool``.
        """
        return self.toolset.get_schemas(name_style=self.tool_name_style)

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Call a tool by name.

        Args:
            name: Tool name
            arguments: Tool arguments
            context: Optional context (auth info, session, etc.)

        Returns the tool result.
        """
        # Build principal from auth
        if self.auth:
            if not context:
                raise AuthenticationError(
                    "Auth function configured but no request context was passed. "
                    "Provide the request context so the auth function can verify the caller."
                )
            principal = self.auth(context)
        else:
            if self.enforce_auth:
                raise AuthenticationError(
                    "Authentication required but no auth function provided. "
                    "Set ORMAI_ENV=development for local development, or provide "
                    "an auth function for production use."
                )
            # Default principal for development only
            if _is_production_environment():
                logger.error(
                    "SECURITY WARNING: Using development principal in production! "
                    "Set ORMAI_ENV=development or provide an auth function."
                )
            else:
                logger.info(
                    "Using development principal (tenant_id=%r, user_id=%r). "
                    "This is expected in development mode (ORMAI_ENV=development).",
                    _DEV_TENANT,
                    _DEV_USER,
                )
            principal = Principal(
                tenant_id=_DEV_TENANT,
                user_id=_DEV_USER,
            )

        # Check rate limits if enabled
        if self.rate_limiter:
            await self.rate_limiter.check_and_raise(principal, tool_name=name)

        # Build run context
        if self.context_builder and context:
            ctx = self.context_builder(principal, context.get("db"))
        else:
            ctx = RunContext(
                principal=principal,
                db=context.get("db") if context else None,
            )

        # Execute tool
        result = await self.toolset.execute(name, arguments, ctx)
        return result.model_dump()

    def to_mcp_server(self, context: dict[str, Any] | None = None) -> Any:
        """
        Convert to an MCP SDK server instance.

        Requires the 'mcp' package to be installed. Both MCP SDK 1.x
        (decorator API) and 2.x (``on_list_tools`` / ``on_call_tool``
        handler API) are supported.

        Args:
            context: Optional context passed to ``call_tool`` for every MCP
                tool call (and so to the ``auth`` function). Use it for
                single-user transports such as stdio, where there is no
                per-request auth information.

        Returns an ``mcp.server.Server`` instance configured with OrmAI tools.
        """
        try:
            from mcp.server import Server
        except ImportError as err:
            raise ImportError("MCP SDK not installed. Install with: uv add ormai[mcp]") from err

        if hasattr(Server, "list_tools"):
            return self._build_sdk_v1_server(Server, context)
        return self._build_sdk_v2_server(Server, context)

    def _mcp_tools(self) -> list[Any]:
        from mcp.types import Tool as McpTool

        return [
            McpTool(
                name=schema["name"],
                description=schema["description"],
                inputSchema=schema["parameters"],
            )
            for schema in self.get_tools()
        ]

    def _build_sdk_v1_server(self, server_cls: Any, context: dict[str, Any] | None) -> Any:
        """Build a server with the MCP SDK 1.x decorator API."""
        server = server_cls("ormai")

        @server.list_tools()
        async def list_tools() -> list[Any]:
            return self._mcp_tools()

        @server.call_tool()
        async def call_tool(name: str, arguments: dict[str, Any]) -> Any:
            return await self.call_tool(name, arguments, context)

        return server

    def _build_sdk_v2_server(self, server_cls: Any, context: dict[str, Any] | None) -> Any:
        """Build a server with the MCP SDK 2.x handler API."""
        from mcp import types

        async def on_list_tools(_ctx: Any, _params: Any) -> Any:
            return types.ListToolsResult(tools=self._mcp_tools())

        async def on_call_tool(_ctx: Any, params: Any) -> Any:
            result = await self.call_tool(params.name, dict(params.arguments or {}), context)
            return types.CallToolResult(
                content=[
                    types.TextContent(
                        type="text",
                        text=json.dumps(result, indent=2, default=str),
                    )
                ],
                structuredContent=result,
                isError=not result.get("success", True),
            )

        return server_cls(
            "ormai",
            on_list_tools=on_list_tools,
            on_call_tool=on_call_tool,
        )
