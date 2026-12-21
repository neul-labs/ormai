"""
OrmAI command-line interface.

Commands:
    ormai mcp   Serve an existing database as an MCP server over stdio.

``ormai-mcp`` is a shortcut for ``ormai mcp``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from ormai.cli.mcp import add_mcp_arguments, run_mcp


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level ``ormai`` argument parser."""
    parser = argparse.ArgumentParser(
        prog="ormai",
        description="OrmAI: policy-enforced, audited database tools for AI agents.",
    )
    subcommands = parser.add_subparsers(dest="command", metavar="COMMAND")
    mcp_parser = subcommands.add_parser(
        "mcp",
        help="Serve a database as an MCP server over stdio",
        description=(
            "Reflect an existing database with SQLAlchemy automap and serve OrmAI's "
            "policy-checked tools over MCP on stdio. Read-only unless --allow-writes."
        ),
    )
    add_mcp_arguments(mcp_parser)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``ormai`` command."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "mcp":
        return run_mcp(args)
    parser.print_help(sys.stderr)
    return 2


def mcp_main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``ormai-mcp`` command (same as ``ormai mcp``)."""
    return main(["mcp", *(sys.argv[1:] if argv is None else argv)])


__all__ = ["build_parser", "main", "mcp_main"]
