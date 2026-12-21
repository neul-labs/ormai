# Serve a Database over MCP (`ormai mcp`)

`ormai mcp` points OrmAI at an existing database and serves its policy-checked tools to an MCP client (Claude Code, Claude Desktop, Cursor, VS Code) over stdio. You do not write any Python: the schema is reflected with SQLAlchemy automap.

It is read-only unless you pass `--allow-writes`.

## Install

```bash
pip install 'ormai[sqlalchemy,mcp]'
# plus the driver for your database, e.g. psycopg for PostgreSQL
```

The command is new after release 0.2.1. Until the next release is on PyPI, install from the repository:

```bash
pip install 'ormai[sqlalchemy,mcp] @ git+https://github.com/neul-labs/ormai'
```

## Add it to an MCP client

Keep the database URL in the environment (`ORMAI_DATABASE_URL`) rather than on the command line, so credentials do not end up in client config files.

Claude Code:

```bash
claude mcp add ormai --env ORMAI_DATABASE_URL=sqlite:///app.db -- ormai mcp
```

Claude Desktop (`claude_desktop_config.json`), Cursor (`.cursor/mcp.json`) and other clients that use the `mcpServers` format:

```json
{
  "mcpServers": {
    "ormai": {
      "command": "ormai",
      "args": ["mcp", "--profile", "prod"],
      "env": { "ORMAI_DATABASE_URL": "postgresql+psycopg://reader@localhost/app" }
    }
  }
}
```

VS Code (`.vscode/mcp.json`):

```json
{
  "servers": {
    "ormai": {
      "type": "stdio",
      "command": "ormai",
      "args": ["mcp"],
      "env": { "ORMAI_DATABASE_URL": "sqlite:///app.db" }
    }
  }
}
```

`ormai-mcp` is a shortcut for `ormai mcp`, and `python -m ormai.cli mcp` works too.

## Options

| Option | Environment variable | Default | What it does |
|--------|---------------------|---------|--------------|
| `--database-url URL` | `ORMAI_DATABASE_URL` | required | SQLAlchemy URL of the database (sync driver) |
| `--tables a,b` | | every table with a primary key | Only expose these tables |
| `--profile prod\|internal\|dev` | `ORMAI_POLICY_PRESET` | `prod` | Budgets and guards from the defaults profiles |
| `--allow-writes` | `ORMAI_ENABLE_WRITES=true` | off | Also expose `db_create`, `db_update`, `db_delete` |
| `--deny-fields '*token*,ssn'` | | | Extra field patterns to hide, on top of the built-in ones (`*password*`, `*secret*`, `*token*`, ...) |
| `--mask-fields email,phone` | | | Extra fields to mask |
| `--tenant-field tenant_id` | | none | Scope every query to `--tenant-id` by this column |
| `--tenant-id ID` | `ORMAI_TENANT_ID` | `local` | Tenant of the principal this server acts as |
| `--user-id ID` | `ORMAI_USER_ID` | `local` | User id of that principal |
| `--tool-names underscore\|dotted` | | `underscore` | List tools as `db_query` or `db.query` (see [Tool Names](../api-reference/mcp.md#tool-names)) |

## What to expect

- Tools: `db_describe_schema`, `db_query`, `db_get`, `db_aggregate`, and with `--allow-writes` the write tools.
- The `prod` profile refuses broad queries: `db_query` needs at least one filter. Use `--profile dev` to relax this on a local database.
- Each tool call runs in its own database session. With `--allow-writes`, a successful write is committed; anything else is rolled back.
- Tables without a primary key cannot be reflected by automap and are skipped.
- Status messages go to stderr; stdout carries only the MCP protocol.
- This is a single-user, local server: every call runs as the principal given by `--tenant-id` / `--user-id`. For multi-user or remote access, build the server in Python with an `auth` function (see [MCP API Reference](../api-reference/mcp.md)).
