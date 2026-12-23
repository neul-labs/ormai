# Contributing to Ormai

Thank you for your interest in contributing to Ormai! This document provides guidelines and information for contributors.

## Development Setup

### Prerequisites

- Python 3.10+
- Node.js 18+
- [uv](https://github.com/astral-sh/uv) package manager

### Getting Started

```bash
# Clone the repository
git clone https://github.com/neul-labs/ormai.git
cd ormai

# Install Python dependencies
uv sync --dev

# Install TypeScript dependencies
cd ormai-ts && npm ci && cd ..

# Run Python tests to verify setup
uv run pytest tests/ -v

# Run TypeScript tests
cd ormai-ts && npm run test && cd ..
```

## Development Workflow

### Code Style

We use the following tools for code quality:

- **ruff** - Linting and formatting
- **mypy** - Type checking
- **pytest** - Testing

```bash
# Run linting
uv run ruff check src/ tests/

# Auto-fix lint issues
uv run ruff check src/ tests/ --fix

# Format code
uv run ruff format src/ tests/

# Type checking
uv run mypy src/ormai --ignore-missing-imports

# Run tests
uv run pytest tests/ -v

# Run tests with coverage
uv run pytest tests/ --cov=src/ormai --cov-report=html

# TypeScript linting and type checking
cd ormai-ts
npm run lint
npm run typecheck
npm run test
cd ..
```

### Pre-commit Hooks

We recommend setting up pre-commit hooks:

```bash
uv run pre-commit install
```

## Making Changes

### 1. Create a Branch

```bash
git checkout -b feature/your-feature-name
# or
git checkout -b fix/your-bug-fix
```

### 2. Make Your Changes

- Follow the existing code style
- Add type hints to all functions
- Write docstrings for public APIs
- Add tests for new functionality

### 3. Test Your Changes

```bash
# Run all tests
uv run pytest tests/ -v

# Run specific test file
uv run pytest tests/test_your_module.py -v

# Run with coverage
uv run pytest tests/ --cov=src/ormai
```

### 4. Submit a Pull Request

- Ensure all tests pass
- Ensure linting passes
- Write a clear PR description
- Reference any related issues

## Project Structure

```
ormai/
├── src/ormai/             # Main Python source code
│   ├── adapters/          # ORM adapters (sqlalchemy, sqlmodel, tortoise, peewee, django)
│   ├── core/              # Query DSL, run context, cursors, errors
│   ├── policy/            # Policy engine, scoping, redaction, budgets
│   ├── tools/             # Tools and registry exposed to agents
│   ├── store/             # Audit stores and retention
│   ├── mcp/               # MCP server
│   ├── integrations/      # FastAPI, LangChain/LangGraph
│   ├── cli/               # CLI commands
│   └── ...                # utils, views, codegen, eval, health, middleware, control_plane
├── tests/                 # Python test suite, one directory per module (tests/test_<module>/)
│   ├── test_integration/  # End-to-end flows
│   └── test_property/     # Property-based tests
├── examples/              # Example applications
├── docs/                  # Documentation
└── ormai-ts/              # TypeScript package
    ├── src/               # TypeScript source code
    │   ├── adapters/      # Prisma, Drizzle, TypeORM adapters
    │   ├── core/          # Context, DSL, errors, types
    │   ├── policy/        # Policy engine, scoping, redaction
    │   ├── tools/         # Database tools
    │   ├── store/          # Audit logging
    │   ├── mcp/            # MCP server
    │   └── integrations/   # Agent framework adapters
    └── tests/             # TypeScript test suite
```

## Adding New Features

### Adding a New ORM Adapter (Python)

1. Create `src/ormai/adapters/your_adapter/` directory
2. Implement the `OrmAdapter` interface from `ormai.adapters.base`
3. Add to `src/ormai/adapters/__init__.py`
4. Add tests in `tests/test_adapters/`
5. Add optional dependency in `pyproject.toml`

### Adding a New ORM Adapter (TypeScript)

1. Create `ormai-ts/src/adapters/your_adapter/` directory
2. Implement the `BaseOrmAdapter` interface from `ormai-ts/src/adapters/base.ts`
3. Add to `ormai-ts/src/adapters/index.ts`
4. Add tests in `ormai-ts/tests/adapters/`
5. Add optional peer dependency in `ormai-ts/package.json`

### Adding a New Integration (Python)

1. Create `src/ormai/integrations/your_integration.py`
2. Implement the hook or provider interface
3. Add to `src/ormai/integrations/__init__.py`
4. Add tests and documentation

### Adding CLI Commands

1. Edit `src/ormai/cli/main.py`
2. Add command with `@app.command()` decorator
3. Update documentation

## Testing Guidelines

### Test Structure

- Place tests in `tests/` directory
- Name test files `test_<module>.py`
- Use descriptive test function names

### Test Categories

- **Unit tests** - Test individual functions/classes
- **Integration tests** - Test component interactions
- **Property tests** - Property-based testing (in `tests/test_property/`)

### Running Tests

```bash
# Run all Python tests
uv run pytest tests/ -v

# Run one module's tests
uv run pytest tests/test_policy/ -v

# Run with coverage
uv run pytest tests/ --cov=src/ormai

# Run type checking
uv run mypy src/ormai

# Run all TypeScript tests
cd ormai-ts && npm run test && cd ..

# Run TypeScript type checking
cd ormai-ts && npm run typecheck && cd ..

# Run TypeScript linting
cd ormai-ts && npm run lint && cd ..
```

## Documentation

- Use Markdown for documentation
- Place docs in the `docs/` directory
- Include code examples where appropriate

## Code Review Process

1. All changes require a pull request
2. PRs need at least one approval
3. CI checks must pass
4. Maintain test coverage

## Reporting Issues

When reporting issues, please include:

- Python version
- Ormai version
- Minimal reproduction steps
- Error messages/stack traces
- Expected vs actual behavior

## Code of Conduct

- Be respectful and inclusive
- Focus on constructive feedback
- Help others learn and grow

## Finding something to work on

Open work for this project is on the Neul Labs public roadmap board: https://github.com/orgs/neul-labs/projects/1 (filter by the `ormai` repository). Each item has a priority (P0 to P2) and a size (S is under two hours, M is about a day, L is several days).

- `good first issue`: small and self-contained, a good way to learn the codebase
- `help wanted`: the maintainers would welcome a contribution
- `agent-ready`: names the files involved and has "Done when" criteria, so it suits a coding agent

Browse the [good first issues](https://github.com/neul-labs/ormai/issues?q=is%3Aopen+is%3Aissue+label%3A%22good+first+issue%22) and [help wanted](https://github.com/neul-labs/ormai/issues?q=is%3Aopen+is%3Aissue+label%3A%22help+wanted%22) lists. Each issue says where to look and has a "Done when" checklist.

**Claiming work:** comment "I'd like to take this" on the issue before you start, so nobody duplicates the work. The issue is yours for 7 days; if there is no PR or update by then, it is released and someone else may pick it up (just comment again if you need more time). One issue per PR, linked with `Fixes #N`. Small PRs are reviewed quickly.

Merged pull requests count towards your public contributor profile on [neul-labs/talent](https://github.com/neul-labs/talent). Ask questions in this repository's [Q&A discussions](https://github.com/neul-labs/ormai/discussions/categories/q-a).

If you'd like ongoing guidance while you contribute, see the [Open Source Mentorship Programme](https://github.com/orgs/neul-labs/discussions/1). The organization-wide [contributing guide](https://github.com/neul-labs/.github/blob/main/CONTRIBUTING.md) and [code of conduct](https://github.com/neul-labs/.github/blob/main/CODE_OF_CONDUCT.md) also apply.

## Releasing

Maintainers only. The Python package and the TypeScript packages are released separately.
- Python: add a `## [X.Y.Z] - YYYY-MM-DD` section to `CHANGELOG.md`, bump the version in `pyproject.toml`, merge to `main`, then tag `vX.Y.Z` and push the tag (`git tag vX.Y.Z && git push origin vX.Y.Z`).
- TypeScript: add the section to `ormai-ts/CHANGELOG.md`, bump the package versions, merge, then tag `ormai-ts-vX.Y.Z` and push it.

The tag push publishes to PyPI or npm (`publish.yml`) and creates the GitHub Release with that changelog section as its notes (`release.yml`, which fails if the section is missing).

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

## Questions?

- Open a GitHub issue for questions
- Check existing documentation in `docs/`
- Review existing examples in `examples/`

Thank you for contributing to Ormai!
