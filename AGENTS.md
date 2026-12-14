# AGENTS.md

Guidance for coding agents working on OrmAI. Humans should read [CONTRIBUTING.md](CONTRIBUTING.md) too.

OrmAI gives AI agents scoped, policy-checked and audited access to a database through ORM adapters. There are two implementations in this repository: Python (`src/ormai/`) and TypeScript (`ormai-ts/`).

## Commands

These mirror `.github/workflows/ci.yml`. Run them before opening a PR.

Python (uses [uv](https://github.com/astral-sh/uv)):

```bash
uv sync --extra all --dev          # install
uv run pytest                      # tests (config in pyproject.toml: testpaths=tests, asyncio_mode=auto)
uv run ruff check src examples tests
uv run ruff format src examples tests
uv run mypy .                      # strict mode, config in pyproject.toml
```

TypeScript (npm workspaces, run from `ormai-ts/`):

```bash
npm install
npm run build        # builds every package under packages/
npm run test         # vitest
npm run lint
npm run typecheck
```

## Layout

```
src/ormai/
  core/          query DSL, run context, cursors, errors, shared types
  adapters/      ORM adapters: sqlalchemy, sqlmodel, tortoise, peewee, django
  policy/        policy engine, scoping, redaction, budgets, costs
  tools/         tool definitions and registry exposed to agents
  store/         audit stores (JSONL, SQL backends), retention, sanitising
  mcp/           MCP server
  integrations/  FastAPI router, LangGraph/LangChain tools
  utils/, views/, codegen/, eval/, health/, logging/, middleware/, control_plane/, quickstart/
tests/           pytest suite, one directory per module (tests/test_<module>/)
examples/        example apps (linted in CI)
ormai-ts/
  packages/*/    the published @ormai/* packages (core, prisma, drizzle, typeorm, tools, store, mcp, integrations, utils)
  tests/         vitest suite; imports resolve to packages/*/src via vitest.config.ts
documentation/   MkDocs site
```

`ormai-ts/src/` is an older copy of the TypeScript code that is not built or tested; edit `ormai-ts/packages/*/src/` instead (see issue #102).

## Conventions

- Python: type hints everywhere (mypy strict), ruff for lint and format, async tests run automatically under pytest-asyncio.
- New Python modules get tests under `tests/test_<module>/`.
- Keep Python and TypeScript behaviour aligned when changing shared concepts (DSL, policy, audit records).
- Optional dependencies belong in an extra in `pyproject.toml`; do not import them at module top level in core code.

## What not to touch

- `README.md`, benchmark figures and performance claims: do not change them without a reproducible benchmark.
- Release and publishing workflows (`.github/workflows/publish.yml`, the version-check jobs in `ci.yml`) and version numbers.
- Security-sensitive behaviour in `policy/` and `mcp/`: do not weaken a check to make a test pass. If you think you have found a vulnerability, do not open a public issue; follow [SECURITY.md](SECURITY.md).

## Picking work

Open issues labelled [`agent-ready`](https://github.com/neul-labs/ormai/issues?q=is%3Aopen+label%3Aagent-ready) name the files involved and have "Done when" criteria. All work is tracked on the public roadmap board: https://github.com/orgs/neul-labs/projects/1. Comment on the issue to claim it, and link it from your PR.
