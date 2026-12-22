# Contributing

Thanks for helping rescue dogs get seen. Be kind and constructive with each
other; that is the whole code of conduct.

## Before you start

1. Set up the project: [Installation](docs/guides/installation.md).
2. Read [`AGENTS.md`](AGENTS.md). It is written for coding agents, and it is
   the one place for the project's rules: product decisions, quality gates and
   the PR workflow.
3. For anything larger than a small fix, open an issue first.

## Making a change

Fork the repository, branch from `main` (`feat/`, `fix/`, `docs/`, `chore/` or
`refactor/`), and write commit messages as `type(scope): description`:

```
fix(frontend): resolve image loading race condition
```

Write the test with the change. Before each commit, from the repo root:

```bash
uv run ruff check . --fix && uv run ruff format .
uv run pytest -m "not browser" --maxfail=3
cd frontend && pnpm tsc --noEmit && pnpm lint && pnpm jest --watchAll=false
```

CI runs the same checks and the frontend build on every pull request. More on
tests: [Testing](docs/guides/testing.md).

- **Python**: ruff decides the style (`pyproject.toml`). Type hints on new code.
- **TypeScript**: strict types. Text from rescues goes through `sanitizeText()`
  (`frontend/src/utils/security.ts`).
- **Database**: a schema change is an Alembic migration in
  `migrations/railway/versions/` plus the same change in `database/schema.sql`,
  noted in `database/migration_history.md`. Start one with
  `uv run alembic -c migrations/railway/alembic.ini revision -m "what it does"`.
- **A new rescue**: [Adding a New Rescue](docs/technical/scraper-architecture.md#adding-a-new-rescue).
  It starts disabled.

## Reporting

Use the issue templates for bugs and ideas. Report security problems
privately: [`SECURITY.md`](SECURITY.md).
