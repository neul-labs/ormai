"""
``ormai mcp``: serve an existing database as an MCP server over stdio.

The database schema is reflected with SQLAlchemy automap, so no Python model
code is needed. Tools are read-only unless ``--allow-writes`` is given.

Requires the ``sqlalchemy`` and ``mcp`` extras::

    pip install 'ormai[sqlalchemy,mcp]'
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from typing import Any

PROFILES = ("prod", "internal", "dev")
TRUE_VALUES = ("1", "true", "yes", "on")


class CliError(Exception):
    """A user-facing error: printed to stderr without a traceback."""


@dataclass
class McpOptions:
    """Options for ``ormai mcp``."""

    database_url: str
    tables: list[str] = field(default_factory=list)
    profile: str = "prod"
    allow_writes: bool = False
    deny_fields: list[str] = field(default_factory=list)
    mask_fields: list[str] = field(default_factory=list)
    tenant_field: str | None = None
    tenant_id: str = "local"
    user_id: str = "local"
    tool_names: str = "underscore"


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in TRUE_VALUES


def add_mcp_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the ``ormai mcp`` options to a parser."""
    parser.add_argument(
        "--database-url",
        default=os.environ.get("ORMAI_DATABASE_URL"),
        help=(
            "SQLAlchemy database URL, e.g. sqlite:///app.db or "
            "postgresql+psycopg://user@host/db. Defaults to $ORMAI_DATABASE_URL, "
            "which keeps credentials out of MCP client config files."
        ),
    )
    parser.add_argument(
        "--tables",
        help="Comma-separated tables to expose (default: every table with a primary key)",
    )
    parser.add_argument(
        "--profile",
        choices=PROFILES,
        default=os.environ.get("ORMAI_POLICY_PRESET", "prod"),
        help="Defaults profile for budgets and guards (default: prod, or $ORMAI_POLICY_PRESET)",
    )
    parser.add_argument(
        "--allow-writes",
        action="store_true",
        default=_env_flag("ORMAI_ENABLE_WRITES"),
        help="Also expose create/update/delete tools (default: read-only, or $ORMAI_ENABLE_WRITES)",
    )
    parser.add_argument(
        "--deny-fields",
        help="Comma-separated field patterns to hide, e.g. '*token*,ssn'",
    )
    parser.add_argument(
        "--mask-fields",
        help="Comma-separated field names to mask, e.g. 'email,phone'",
    )
    parser.add_argument(
        "--tenant-field",
        help="Column used to scope every query to --tenant-id (default: no tenant scoping)",
    )
    parser.add_argument(
        "--tenant-id",
        default=os.environ.get("ORMAI_TENANT_ID", "local"),
        help="Tenant of the principal for this server (default: local, or $ORMAI_TENANT_ID)",
    )
    parser.add_argument(
        "--user-id",
        default=os.environ.get("ORMAI_USER_ID", "local"),
        help="User id recorded for this server's calls (default: local, or $ORMAI_USER_ID)",
    )
    parser.add_argument(
        "--tool-names",
        choices=("underscore", "dotted"),
        default="underscore",
        help="List tools as db_query (default, works on every MCP host) or db.query",
    )


def options_from_args(args: argparse.Namespace) -> McpOptions:
    """Convert parsed arguments to McpOptions, validating required values."""
    if not args.database_url:
        raise CliError("a database URL is required: pass --database-url or set ORMAI_DATABASE_URL")
    if args.profile not in PROFILES:
        raise CliError(f"unknown profile {args.profile!r}; choose one of {', '.join(PROFILES)}")
    return McpOptions(
        database_url=args.database_url,
        tables=_split(args.tables),
        profile=args.profile,
        allow_writes=args.allow_writes,
        deny_fields=_split(args.deny_fields),
        mask_fields=_split(args.mask_fields),
        tenant_field=args.tenant_field,
        tenant_id=args.tenant_id,
        user_id=args.user_id,
        tool_names=args.tool_names,
    )


def _session_server_class() -> type[Any]:
    from sqlalchemy.orm import Session

    from ormai.mcp.server import McpServer

    class SessionMcpServer(McpServer):
        """McpServer that runs every tool call in its own SQLAlchemy session."""

        def __init__(self, *, engine: Any, commit: bool, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.engine = engine
            self.commit = commit

        async def call_tool(
            self,
            name: str,
            arguments: dict[str, Any],
            context: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            with Session(self.engine) as session:
                result = await super().call_tool(
                    name, arguments, {**(context or {}), "db": session}
                )
                # Writes are committed only when they succeed and --allow-writes is on;
                # leaving the block rolls back anything uncommitted.
                if self.commit and result.get("success"):
                    session.commit()
                return result

    return SessionMcpServer


def build_mcp_server(options: McpOptions) -> tuple[Any, Any]:
    """
    Reflect the database and build the OrmAI MCP server.

    Returns ``(McpServer, mcp SDK server)``. The SDK server is ready to run on
    any MCP transport; ``run_mcp`` runs it on stdio.
    """
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.ext.automap import automap_base
    except ImportError as err:
        raise CliError(
            "SQLAlchemy is not installed. Install with: pip install 'ormai[sqlalchemy,mcp]'"
        ) from err

    from ormai.adapters.sqlalchemy import SQLAlchemyAdapter
    from ormai.adapters.sqlalchemy.introspection import SQLAlchemyIntrospector
    from ormai.core.context import Principal
    from ormai.utils.builder import PolicyBuilder
    from ormai.utils.defaults import DEFAULT_DEV, DEFAULT_INTERNAL, DEFAULT_PROD
    from ormai.utils.factory import ToolsetFactory

    try:
        engine = create_engine(options.database_url)
    except Exception as err:
        raise CliError(f"cannot use database URL: {err}") from err

    base: Any = automap_base()
    try:
        base.prepare(autoload_with=engine)
    except Exception as err:
        raise CliError(f"cannot reflect the database schema: {err}") from err

    models: dict[str, type[Any]] = {cls.__table__.name: cls for cls in base.classes}
    if options.tables:
        missing = [name for name in options.tables if name not in models]
        if missing:
            raise CliError(
                f"table(s) not found or without a primary key: {', '.join(missing)}; "
                f"available: {', '.join(sorted(models)) or '(none)'}"
            )
        models = {name: models[name] for name in options.tables}
    if not models:
        raise CliError("no tables with a primary key were found in the database")

    profile = {"prod": DEFAULT_PROD, "internal": DEFAULT_INTERNAL, "dev": DEFAULT_DEV}[
        options.profile
    ]
    model_list = list(models.values())

    # Introspect first: PolicyBuilder only applies deny/mask field patterns
    # (including the built-in *password*, *secret*, *token* ones) to the
    # fields it can see in a schema.
    schema = SQLAlchemyIntrospector(model_list).introspect()

    builder = PolicyBuilder(profile, schema=schema)
    builder.register_models(model_list)
    if options.tenant_field:
        builder.tenant_scope(options.tenant_field)
    if options.deny_fields:
        builder.deny_fields(*options.deny_fields)
    if options.mask_fields:
        builder.mask_fields(options.mask_fields)
    if options.allow_writes:
        builder.enable_writes()
    policy = builder.build()

    _SessionMcpServer = _session_server_class()
    adapter = SQLAlchemyAdapter(engine=engine, models=model_list, policy=policy)
    toolset = ToolsetFactory(adapter=adapter, policy=policy, schema=schema).create(
        include_writes=options.allow_writes
    )

    principal = Principal(tenant_id=options.tenant_id, user_id=options.user_id)
    server = _SessionMcpServer(
        engine=engine,
        commit=options.allow_writes,
        toolset=toolset,
        auth=lambda _context: principal,
        enforce_auth=True,
        tool_name_style=options.tool_names,
    )
    return server, server.to_mcp_server(context={"transport": "stdio"})


async def serve_stdio(sdk_server: Any) -> None:
    """Run an MCP SDK server on stdin/stdout until the client disconnects."""
    try:
        from mcp.server.stdio import stdio_server
    except ImportError as err:
        raise CliError("MCP SDK not installed. Install with: pip install 'ormai[mcp]'") from err

    async with stdio_server() as (read_stream, write_stream):
        await sdk_server.run(read_stream, write_stream, sdk_server.create_initialization_options())


def run_mcp(args: argparse.Namespace) -> int:
    """Run ``ormai mcp``. Messages go to stderr; stdout carries the MCP protocol."""
    try:
        try:
            import anyio
        except ImportError as err:
            raise CliError(
                "MCP SDK not installed. Install with: pip install 'ormai[sqlalchemy,mcp]'"
            ) from err
        options = options_from_args(args)
        server, sdk_server = build_mcp_server(options)
        tools = ", ".join(t["name"] for t in server.get_tools())
        mode = "read-write" if options.allow_writes else "read-only"
        print(f"ormai mcp: serving {tools} ({mode}, profile {options.profile})", file=sys.stderr)
        anyio.run(serve_stdio, sdk_server)
    except CliError as err:
        print(f"ormai mcp: error: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
