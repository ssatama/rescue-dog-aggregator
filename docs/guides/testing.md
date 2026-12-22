# Testing

The rules (what must pass before a commit, what CI runs, the marker table) are
in `AGENTS.md`. This page is how to run and write tests.

## Backend

Set up the test database first: `docs/guides/installation.md`.

```bash
uv run pytest -m "unit"                                  # no database
uv run pytest -m "not browser"                           # what CI runs
uv run pytest -m "unit" -n 4                             # in parallel, unit tests only
uv run pytest tests/api/test_swipe_endpoint.py -v        # one file
uv run pytest --lf                                       # what failed last time
uv run pytest -m "unit" --durations=10                   # the slowest
```

- Tests that use the database share `test_rescue_dogs`, so never run two such
  runs at the same time, and `-n` only with `-m "unit"`.
- **Markers say what a test needs, not how fast it is.** An unknown marker is
  an error, on a test and in `-m`.
- `tests/conftest.py` protects every test: `config.py` stops the run when
  `TESTING` is on and the database isn't `test_rescue_dogs`, the scrapers'
  database writes are mocked, and `time.sleep` is recorded instead of waited
  for (`stub_clock`; `real_clock` opts out).
- Scraper tests read pages saved in `tests/fixtures/`, never the live site.
- A new scraper gets a case in `tests/scrapers/test_scraped_dog_contract.py`.
- A schema change goes in a migration and in `schema.sql`;
  `tests/database/test_migrations_match_schema.py` compares them.

## Frontend

```bash
cd frontend
pnpm jest --watchAll=false                               # everything
pnpm jest --testPathPatterns "DogSchema"                 # matching files
pnpm jest --testNamePattern "renders JSON-LD"            # matching names
pnpm test:watch                                          # reruns on change
pnpm jest --clearCache
```

Tests sit in `__tests__` folders or next to their component. They cover logic
and rendering with a mocked API. How a page looks is checked in a real
browser. From the repo root, with both servers running:

```bash
(cd frontend && pnpm exec playwright install chromium)   # once
node scripts/visual-check.cjs / /dogs
```
