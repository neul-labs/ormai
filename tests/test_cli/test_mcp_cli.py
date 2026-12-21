"""
Tests for ``ormai mcp`` (serve an existing database over MCP).
"""

import os
import sqlite3
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")
pytest.importorskip("sqlalchemy")

from ormai.cli import build_parser, main  # noqa: E402
from ormai.cli.mcp import CliError, build_mcp_server, options_from_args  # noqa: E402

READ_TOOLS = ["db_describe_schema", "db_query", "db_get", "db_aggregate"]


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    path = tmp_path / "app.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT, password_hash TEXT)"
    )
    conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, total REAL)")
    conn.execute("CREATE TABLE audit_no_pk (message TEXT)")
    conn.execute("INSERT INTO customers VALUES (1, 'Ann', 'ann@example.com', 'secret')")
    conn.execute("INSERT INTO orders VALUES (10, 1, 42.5)")
    conn.commit()
    conn.close()
    return f"sqlite:///{path}"


def options(*argv: str) -> Any:
    return options_from_args(build_parser().parse_args(["mcp", *argv]))


def field(obj: Any, camel: str, snake: str) -> Any:
    """Read a result field; SDK 2.x client models use snake_case attribute names."""
    return getattr(obj, snake) if hasattr(obj, snake) else getattr(obj, camel)


@asynccontextmanager
async def connect(server: Any) -> AsyncIterator[Any]:
    """In-process client session for either MCP SDK major version."""
    try:
        from mcp import Client  # MCP SDK 2.x
    except ImportError:
        from mcp.shared.memory import create_connected_server_and_client_session

        async with create_connected_server_and_client_session(server) as session:
            yield session
        return
    async with Client(server) as client:
        yield client


@asynccontextmanager
async def connect_stdio(args: list[str], env: dict[str, str]) -> AsyncIterator[Any]:
    """Launch ``python -m ormai.cli`` and connect over stdio, for either SDK version."""
    from mcp import StdioServerParameters

    params = StdioServerParameters(command=sys.executable, args=["-m", "ormai.cli", *args], env=env)
    try:
        from mcp import Client  # MCP SDK 2.x
    except ImportError:
        from mcp import ClientSession
        from mcp.client.stdio import stdio_client

        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            yield session
        return
    async with Client(params) as client:
        yield client


async def test_lists_read_only_tools_by_default(db_url: str) -> None:
    server, sdk_server = build_mcp_server(options("--database-url", db_url))
    async with connect(sdk_server) as client:
        result = await client.list_tools()
    assert [t.name for t in result.tools] == READ_TOOLS


async def test_query_runs_against_the_reflected_table(db_url: str) -> None:
    _, sdk_server = build_mcp_server(options("--database-url", db_url))
    async with connect(sdk_server) as client:
        result = await client.call_tool(
            "db_query",
            {
                "model": "customers",
                "where": [{"field": "id", "op": "eq", "value": 1}],
                "select": ["id", "name"],
            },
        )
    data = field(result, "structuredContent", "structured_content")
    assert data["success"] is True, data
    assert data["data"]["data"] == [{"id": 1, "name": "Ann"}]


async def test_sensitive_and_denied_fields_are_hidden(db_url: str) -> None:
    server, _ = build_mcp_server(options("--database-url", db_url))
    result = await server.call_tool("db_get", {"model": "customers", "id": 1})
    assert result["success"] is True, result
    # The prod profile's built-in deny patterns hide password_hash.
    assert "password_hash" not in result["data"]["data"]
    assert result["data"]["data"]["email"]

    server, _ = build_mcp_server(options("--database-url", db_url, "--deny-fields", "email"))
    result = await server.call_tool("db_get", {"model": "customers", "id": 1})
    assert "email" not in result["data"]["data"]
    denied = await server.call_tool(
        "db_get", {"model": "customers", "id": 1, "select": ["id", "email"]}
    )
    assert denied["success"] is False


async def test_writes_are_committed_only_with_allow_writes(db_url: str) -> None:
    server, _ = build_mcp_server(options("--database-url", db_url, "--allow-writes"))
    created = await server.call_tool(
        "db_create",
        {"model": "orders", "data": {"id": 11, "customer_id": 1, "total": 5.0}, "reason": "test"},
    )
    assert created["success"] is True, created
    path = db_url.removeprefix("sqlite:///")
    rows = sqlite3.connect(path).execute("SELECT id FROM orders ORDER BY id").fetchall()
    assert rows == [(10,), (11,)]

    read_only, _ = build_mcp_server(options("--database-url", db_url))
    assert read_only.toolset.get("db_create") is None


def test_allow_writes_adds_write_tools(db_url: str) -> None:
    server, _ = build_mcp_server(options("--database-url", db_url, "--allow-writes"))
    names = [t["name"] for t in server.get_tools()]
    assert "db_create" in names
    assert "db_update" in names


def test_tables_filter_and_errors(db_url: str) -> None:
    server, _ = build_mcp_server(options("--database-url", db_url, "--tables", "orders"))
    assert list(server.toolset.get("db.describe_schema").schema.models) == ["orders"]
    with pytest.raises(CliError, match="audit_no_pk"):
        build_mcp_server(options("--database-url", db_url, "--tables", "audit_no_pk"))


def test_database_url_from_environment(db_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ORMAI_DATABASE_URL", db_url)
    assert options().database_url == db_url


def test_missing_database_url_is_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("ORMAI_DATABASE_URL", raising=False)
    assert main(["mcp"]) == 1
    captured = capsys.readouterr()
    assert "ORMAI_DATABASE_URL" in captured.err
    assert captured.out == ""


def test_no_command_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "mcp" in capsys.readouterr().err


async def test_stdio_end_to_end(db_url: str) -> None:
    src = str(Path(__file__).resolve().parents[2] / "src")
    env = {
        **os.environ,
        "ORMAI_DATABASE_URL": db_url,
        "PYTHONPATH": os.pathsep.join([src, os.environ.get("PYTHONPATH", "")]),
    }
    env.pop("DJANGO_SETTINGS_MODULE", None)
    async with connect_stdio(["mcp"], env) as client:
        tools = await client.list_tools()
        result = await client.call_tool(
            "db_get", {"model": "orders", "id": 10, "select": ["id", "total"]}
        )
    assert [t.name for t in tools.tools] == READ_TOOLS
    data = field(result, "structuredContent", "structured_content")
    assert data["success"] is True, data
