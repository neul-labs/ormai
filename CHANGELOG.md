# Changelog

All notable changes to OrmAI are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **`ormai mcp` command** — Serve an existing database as an MCP server over stdio with no Python code: the schema is reflected with SQLAlchemy automap, tools are read-only unless `--allow-writes`, and the URL can come from `ORMAI_DATABASE_URL`. `ormai-mcp` is a shortcut. `McpServer.to_mcp_server()` takes an optional `context` passed to every tool call (#117).

### Fixed
- **LangGraph/LangChain CI tests** — Include the `langgraph` extra in `ormai[all]` and require `langchain-core>=0.3` so LangGraph/LangChain integration tests execute in CI instead of being skipped (#167).
- **Remote audit fallback** — When `control_plane_url` is set, `ControlPlaneClient` warns that remote sync is unavailable and writes buffered audit records to the local audit store if one is configured (#156).
- **JSONL audit log rewrite** — `JsonlAuditStore.delete_before` writes the kept records to a temp file in the same directory, fsyncs it, then swaps it in with `os.replace`. A crash or full disk during cleanup no longer truncates the audit log (#155).
- **Rate limit `retry_after`** — `RateLimiter.check` reports the time left in the exceeded key's own window, from the new `RateLimitBackend.ttl()` (implemented by `InMemoryBackend`; other backends get the full window length), instead of 1 s for the 10 s burst window and wall-clock minute or hour boundaries. Docstrings now say the windows are fixed, not sliding (#157).
- **LangChain tool output** — The LangGraph/LangChain adapter now returns JSON text as the tool content and keeps the structured result as the `ToolMessage` artifact (`response_format="content_and_artifact"`), instead of letting LangChain stringify the Python dict into a repr the model cannot parse (#170).
- **Quickstart field policies (security)** — `mount_sqlalchemy`, `mount_sqlmodel`, `mount_tortoise`, `mount_peewee` and `mount_django` now apply deny/mask field patterns. The policy used to be built before the schema was known, so neither the built-in patterns (`*password*`, `*secret*`, `*token*`, ...) nor `deny_fields` / `mask_fields` took effect and those columns were returned (#146).
- **Optional Django store** — `import ormai.store` (and so every quickstart) no longer fails with `ImproperlyConfigured` when Django is installed but its settings are not configured; the Django audit store is skipped instead (#142).
- **Tool names** — Dotted tool names (`db.query`) also answer to their underscore form (`db_query`) in `ToolRegistry`, and the MCP server lists tools under underscore names by default (`tool_name_style="dotted"` keeps the old listing). Fixes tool calls failing on MCP hosts that rewrite or reject dots (#140).
- **MCP SDK 2.x** — `McpServer.to_mcp_server()` now works with MCP SDK 2.x (handler API) as well as 1.x (decorator API); it previously raised `AttributeError` on 2.x. The `mcp` extra is bounded to `mcp>=1.28.1,<3` (#138).
- **Budget enforcement** — Unified `Budget.max_includes_depth` checks under `BudgetEnforcer.check_include_limit` so `QueryBudgetExceededError` consistently reports `budget_type="max_includes_depth"` across `BudgetEnforcer`, `PolicyValidator`, and `GetTool`.

## [0.2.1] - 2026-05-09

### Fixed
- **CI/CD** — All GitHub Actions workflows now pass (test, lint, typecheck, validate, security audit, CodeQL, secrets scan).
- **Python type checking** — Reduced mypy errors from 1200+ to zero in production code; added per-file overrides for deep legacy type debt.
- **Pytest failures** — Fixed `Principal` roles type mismatch (list to tuple conversion), Django adapter `_model_map` initialization, SQLModel `total_count` assertion, and `FrozenInstanceError` on `RunContext` mutation.
- **Security workflows** — Fixed TruffleHog base ref on push to main; fixed `npm ci` vs `npm install` lockfile sync issues.
- **Publish workflow** — Switched to OIDC trusted publishing for PyPI; added job-level environments for protection rules.

### Changed
- **README** — Completely rewritten with equal Python and TypeScript coverage, architecture diagrams, feature matrices, and SEO-friendly keywords.
- **Dependencies** — Bumped TypeScript to 6.0.3, Vitest to 4.1.5, and Zod to 4.4.3.

### Security
- Added CodeQL analysis for Python and JavaScript/TypeScript.
- Added pip-audit and npm audit to scheduled security scans.
- Added TruffleHog secrets scanning on every push and PR.

## [0.2.0] - 2025-01-08

### Added

#### Production Readiness
- **Environment Detection**: `ORMAI_ENV` environment variable for production vs development mode
- **Rate Limiting**: New `ormai.middleware` module with `RateLimiter` supporting per-tenant/user limits
- **Health Checks**: New `ormai.health` module with `HealthChecker`, `/health`, `/health/live`, `/health/ready` endpoints
- **Structured Logging**: New `ormai.logging` module with JSON and text formatters, context injection
- **Audit Retention**: `RetentionPolicy` and `RetentionManager` for automated log cleanup
- **Security Scanning**: GitHub Actions workflow for pip-audit, CodeQL, and Gitleaks
- **Dependabot**: Automated dependency update configuration

#### Security Improvements
- Production-safe authentication defaults (enforced by default in production)
- Warnings when running without authentication in production mode
- Rate limiting integration in MCP server and FastAPI

### Changed
- `enforce_auth` in `McpServerFactory` now auto-detects based on `ORMAI_ENV` (defaults to True in production)
- Development principals renamed from `DEFAULT_DEV_*` to `_DEV_*` (internal use only)
- Improved error logging in background tasks (policy sync, heartbeat, audit flush)
- Fixed test fixture naming issues across test suite

### Breaking Changes
- MCP server now requires authentication by default. Set `ORMAI_ENV=development` for local development or provide an `auth` function.

### Migration from 0.1.x
1. Set `ORMAI_ENV=development` for local development environments
2. Configure authentication for production deployments
3. Consider enabling rate limiting for production

## [0.1.0] - 2025-01-08

### Added

#### Core Features
- ORM-native capability runtime for AI agents
- Policy-based access control with tenant isolation
- Field-level redaction for sensitive data
- Budget enforcement for query cost control
- Cursor-based pagination (offset and keyset)

#### ORM Adapters
- SQLAlchemy adapter with sync/async support
- Tortoise ORM adapter (async)
- Peewee adapter (sync)
- Full CRUD operations (create, update, delete, bulk_update) for all adapters

#### Audit Logging
- Audit logging infrastructure with multiple store backends
- JSONL file-based store for development
- SQLAlchemy-based store for production
- Peewee-based store
- Tortoise ORM-based store
- Audit middleware for automatic logging

#### Integrations
- MCP (Model Context Protocol) server for AI agent integration
- FastAPI integration
- LangGraph integration

#### Tools
- Generic query, get, and aggregate tools
- Domain-specific tool generation
- Deferred execution with approval workflows

#### Control Plane
- Policy registry with versioning
- Instance management
- Federated audit aggregation
- Health monitoring

#### Developer Experience
- Code generation for views and domain tools
- Comprehensive type annotations
- Property-based testing with Hypothesis

### Security
- Automatic tenant_id injection into all queries
- Field masking and redaction based on policy
- Policy validation before query execution
- Audit trail for all operations

See [ormai-ts/CHANGELOG.md](./ormai-ts/CHANGELOG.md) for TypeScript package changes.
  - Rich split-screen CLI with live progress
  - Concurrent execution across GPT-4 and Claude
  - Safety metrics (policy blocks, unsafe query detection)
  - Spider dataset auto-download and caching
- **Benchmark dependencies**: New `ormai[benchmark]` extra with `rich`, `openai`, `anthropic`

## [0.2.0] - 2025-01-08

### Added

#### Production Readiness
- **Environment Detection**: `ORMAI_ENV` environment variable for production vs development mode
- **Rate Limiting**: New `ormai.middleware` module with `RateLimiter` supporting per-tenant/user limits
- **Health Checks**: New `ormai.health` module with `HealthChecker`, `/health`, `/health/live`, `/health/ready` endpoints
- **Structured Logging**: New `ormai.logging` module with JSON and text formatters, context injection
- **Audit Retention**: `RetentionPolicy` and `RetentionManager` for automated log cleanup
- **Security Scanning**: GitHub Actions workflow for pip-audit, CodeQL, and Gitleaks
- **Dependabot**: Automated dependency update configuration

#### Security Improvements
- Production-safe authentication defaults (enforced by default in production)
- Warnings when running without authentication in production mode
- Rate limiting integration in MCP server and FastAPI

### Changed
- `enforce_auth` in `McpServerFactory` now auto-detects based on `ORMAI_ENV` (defaults to True in production)
- Development principals renamed from `DEFAULT_DEV_*` to `_DEV_*` (internal use only)
- Improved error logging in background tasks (policy sync, heartbeat, audit flush)
- Fixed test fixture naming issues across test suite

### Breaking Changes
- MCP server now requires authentication by default. Set `ORMAI_ENV=development` for local development or provide an `auth` function.

### Migration from 0.1.x
1. Set `ORMAI_ENV=development` for local development environments
2. Configure authentication for production deployments
3. Consider enabling rate limiting for production

## [0.1.0] - 2025-01-08

### Added

#### Core Features
- ORM-native capability runtime for AI agents
- Policy-based access control with tenant isolation
- Field-level redaction for sensitive data
- Budget enforcement for query cost control
- Cursor-based pagination (offset and keyset)

#### ORM Adapters
- SQLAlchemy adapter with sync/async support
- Tortoise ORM adapter (async)
- Peewee adapter (sync)
- Full CRUD operations (create, update, delete, bulk_update) for all adapters

#### Audit Logging
- Audit logging infrastructure with multiple store backends
- JSONL file-based store for development
- SQLAlchemy-based store for production
- Peewee-based store
- Tortoise ORM-based store
- Audit middleware for automatic logging

#### Integrations
- MCP (Model Context Protocol) server for AI agent integration
- FastAPI integration
- LangGraph integration

#### Tools
- Generic query, get, and aggregate tools
- Domain-specific tool generation
- Deferred execution with approval workflows

#### Control Plane
- Policy registry with versioning
- Instance management
- Federated audit aggregation
- Health monitoring

#### Developer Experience
- Code generation for views and domain tools
- Comprehensive type annotations
- Property-based testing with Hypothesis

### Security
- Automatic tenant_id injection into all queries
- Field masking and redaction based on policy
- Policy validation before query execution
- Audit trail for all operations

## TypeScript

See [ormai-ts](./ormai-ts/CHANGELOG.md) for TypeScript package changes.
