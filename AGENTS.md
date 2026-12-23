# AGENTS.md - Rescue Dog Aggregator

## Mission

Build an open-source platform aggregating rescue dogs from multiple organizations.

## Tech Stack

- Backend: Python 3.12+/FastAPI/PostgreSQL 16/Alembic
- Frontend: Next.js 16 (App Router)/React 19/TypeScript 5
- Testing: pytest (backend), Jest (frontend)
- AI: OpenRouter, pinned to `openai/gpt-6-luna` for LLM enrichment
- Browser Automation: Playwright (Browserless v2 in production)
- Monitoring: Sentry (dev/prod) for errors; PostHog (EU, cookieless) for
  product analytics and session replay. All events go through
  `frontend/src/lib/analytics.ts`; `adoption_link_clicked` is the conversion event
- Package Management: **uv** (backend), **pnpm** (frontend)
- Linting: **ruff** (replaces black/isort/flake8)

## Status

- Site live at www.rescuedogs.me
- ~1,400 active dogs from 12 organizations (2026-10-01)
- Deployment: Vercel (frontend), Railway (backend + PostgreSQL + cron)
- Scrapers: Railway cron (Mon/Thu/Sat 3pm UTC)
- Traffic: 20+ daily users, growing steadily

## Overall Guidelines

### 1. Think Before Coding

**"Don't hide confusion. Surface tradeoffs."**

- Make routine judgment calls yourself and state the assumption; check in
  only when different readings would lead to materially different work
- If a simpler or better approach exists, say so in a sentence, then do the
  task as asked

### 2. Simplicity First

**"Minimum code that solves the problem. Nothing speculative."**

- Write only what was requested—no extra features, unnecessary abstractions, unrequested configurability
- No error handling for impossible scenarios
- If code could be 50 lines instead of 200, rewrite it
- Ask: would a senior engineer call this overcomplicated?

### 3. Goal-Driven Execution

**"Define success criteria. Loop until verified."**

- Transform vague tasks into verifiable goals
- For multi-step tasks, outline a brief plan with verification steps
- Strong success criteria enable independent iteration without constant clarification
- Don't mark complete until verification passes

## Core Rules

### PR Workflow (Required)

**Never commit directly to main.** Always use PRs:

1. Create branch: `git checkout -b type/description`
2. Make changes
3. Pre-commit validation: run the commands under Quality Gates below
4. Commit to branch: `git commit -m "type(scope): description"`
5. Push & create PR: `git push -u origin HEAD && gh pr create`
6. Get an independent review: `/code-review <PR#>` in a fresh subagent. Rate
   each finding yourself by real likelihood x impact; fix the medium and high
   ones and review again. Nits, rare edge cases and accepted trade-offs don't
   block
7. Once CI is green and no medium or high issue remains, squash-merge
   (`gh pr merge --squash`); no human review needed (the `weekly-devops`
   skill keeps its own `needs-human` gate)

Branch naming: `feat/`, `fix/`, `chore/`, `docs/`, `refactor/`

### Product Rules (settled; don't re-ask)

The goal is the adoption click: a visitor finds a dog and clicks through to
the rescue. From the 2026 UX refresh (epic #484):

- **Browsing all dogs is the default.** The visitor's country (Vercel IP
  header, read per request, never stored) may preselect "I live in", but it
  only *labels* dogs "Adoptable to you". Hiding dogs by location is an opt-in
  switch, with an "Anywhere" option. Never silently filter by location.
  "Adoptable to" a country means the rescue's `ships_to`, not where its dogs
  live, for the badge, the filter and every count (#539).
- **Never say "adopted" or "found a home".** Adoption can't be detected; dogs
  just vanish from rescue sites. The wording is "no longer listed".
- **No fee or adoption-process block on dog pages.** Rescues don't publish
  fees consistently; the dog page links out to the rescue.
- **Missing data is left out, not apologised for.** No "Unknown", empty bars
  or placeholder chips (details in `docs/technical/design-system.md`).
- **Dogs first.** The mobile home stays dogs-only; rescues are reachable via
  the nav and from every dog. Swipe is for phones, not a desktop header CTA.
- **Privacy first, free forever.** No accounts; nothing typed into search goes
  to analytics.
- Look and feel (Bricolage Grotesque + Figtree, colour, photos):
  `docs/technical/design-system.md`.

## Project Structure

```
api/              # FastAPI backend with async routes
├── routes/       # animals, organizations, swipe, llm, monitoring
services/         # Core services
├── llm/          # AI profiling pipeline
scrapers/         # Organization scrapers
frontend/         # Next.js 16 App Router
├── src/app/      # Pages: dogs/, swipe/, favorites/, breeds/, guides/
├── src/components/  # UI components organized by feature
tests/            # Backend tests with fixtures
configs/          # Organization YAMLs (14: 12 enabled, all LLM-profiled)
migrations/railway/  # Alembic migrations for production
management/       # CLI tools
docs/
├── features/     # Feature documentation
├── technical/    # Architecture docs
```

## Key Services

- `services/database_service.py`: What a scrape reads and writes, through the
  process's one pool (`utils/db_connection.get_database_pool`)
- `services/llm/dog_profiler.py`: AI personality profiling pipeline
- `services/metrics_collector.py`: Performance monitoring
- `services/session_manager.py`: Scrape sessions and stale-data detection

## Quality Gates (Required for ANY commit)

- All tests passing (backend + frontend)
- Linting/formatting clean (ruff, ESLint)
- No new type errors
- Test count stable or increasing
- **No JSX/TSX duplicate files** (`cd frontend && pnpm check:duplicates`)
- **Database isolation in tests** (global conftest.py fixture)

### Pre-Commit Validation (MANDATORY)

**Run this before every commit:**

```bash
# Backend
uv run ruff check . --fix
uv run ruff format .
uv run pytest -m "not browser" --maxfail=3

# Frontend
cd frontend
pnpm tsc --noEmit
pnpm lint
pnpm jest --passWithNoTests --watchAll=false
```

**Do not commit if any command fails.**

### CI Requirements Table

| Gate                      | Push (`ci-push`) | PR (`ci-pr`) | main (`ci-pr`) |
| ------------------------- | ---------------- | ------------ | -------------- |
| Backend lint (ruff)       | ✅               | ✅           | ✅             |
| Backend unit tests        | ✅               | ✅           | ✅             |
| Backend full suite        | -                | ✅           | ✅             |
| Frontend type check (tsc) | ✅               | ✅           | -              |
| Frontend lint (eslint)    | ✅               | ✅           | -              |
| Frontend unit tests       | ✅               | ✅           | -              |
| Frontend build            | -                | ✅           | -              |
| Dependency audit          | -                | ⚠️ warn      | -              |

There is no pre-merge tier. `ci-pr` runs the whole backend suite
(`-m "not browser"`) on every PR, which takes a minute or two, and again
on main after each merge: two PRs that pass separately can break main
together. Railway doesn't wait for that run, so if it fails, fix or revert
before the next cron run.
`compatibility.yml` runs weekly against the next Python version and is not a
merge gate.

## Testing Commands

### Frontend

```bash
cd frontend
pnpm test                                        # All unit tests (watch mode)
pnpm jest --watchAll=false                       # All tests (CI mode, no watch)
pnpm jest --testPathPatterns "DogSchema"         # Tests matching file pattern
pnpm jest --testNamePattern "renders JSON-LD"    # Tests matching test name
pnpm build                                       # Build verification
pnpm tsc --noEmit                                # Type check
```

**Important:** Use `pnpm jest` directly (not `pnpm test --`) when passing options.
Jest 30+ uses `--testPathPatterns` (plural) for file patterns.

### Backend

```bash
uv run pytest -m "unit" --maxfail=5   # Quick feedback, no database needed
uv run pytest -m "not browser"        # What CI runs on every PR
uv run pytest                         # Everything, including browser tests
```

### Pytest Markers (7 essential)

| Marker        | Purpose                                    |
| ------------- | ------------------------------------------ |
| `database`    | Requires a PostgreSQL database             |
| `browser`     | Requires a real browser (Playwright)       |
| `external`    | Requires external APIs or credentials      |
| `real_clock`  | Must observe real elapsed time             |
| `unit`        | Pure logic, no I/O                         |
| `integration` | Exercises more than one internal component |
| `benchmark`   | Measures performance rather than asserting |

Markers say what a test **needs**, so a runner can decide whether it can run
one. They are not speed labels. `slow` claimed ">1s" while every test carrying
it finished in milliseconds, and because CI deselected on it, it became a
quarantine: seven failing tests hid behind it for seven months. Measure speed
with `--durations`, do not assert it with a decorator. `--strict-markers` is on,
so an unregistered marker is an error rather than a silent no-op.

Sleeps are stubbed suite-wide by the autouse `stub_clock` fixture, so a
test that needs real elapsed time — thread overlap, a timing bound — must
carry `real_clock` or it will pass without observing anything. Assert on
the delay `stub_clock.calls` records wherever that is enough.

## Cloud Sessions

Claude Code cloud sessions (claude.ai/code) set themselves up; nothing to do
by hand.

- **Setup**: the environment's setup script installs system packages. The
  SessionStart hook in `.claude/settings.json` runs `scripts/cloud-setup.sh`
  on every start and resume: it starts Postgres, creates `rescue_dogs` and
  `test_rescue_dogs`, runs `uv sync` and `pnpm install`, applies the schema,
  syncs organizations and seeds dogs. It exits at once outside the cloud
  (`CLAUDE_CODE_REMOTE != true`). Log: `/tmp/cloud-setup.log`.
- **Ports**: API on 8000 (`uv run uvicorn api.main:app --port 8000`), web
  on 3000 (`cd frontend && pnpm dev`).
- **Checks**: the cloud VM is slow, so run only the tests relevant to the
  change (`uv run pytest tests/path/test_x.py`,
  `pnpm jest --testPathPatterns <name>`) plus ruff, tsc and eslint. CI runs
  the full suites on every PR; don't repeat them here.
- **psql**: the local database needs a password:
  `PGPASSWORD=$DB_PASSWORD psql -h localhost -U postgres -d rescue_dogs`.
- **Seed data**: `management/seed_dev_data.py` adds about 250 synthetic
  available dogs with real photos from images.rescuedogs.me. One
  organization has dogs without AI profiles and one has no dogs, so the
  missing-data paths are exercised. It refuses to run unless `DB_HOST` is
  localhost.
- **Visual checks**: `node scripts/visual-check.cjs / /dogs` screenshots
  each path at 390/820/1180/1440px in light and dark, and reports overflow
  and console errors.
- **Credentials**: sessions call these APIs without seeing the keys (the
  agent proxy adds them per host). All are read-only:
  - PostHog personal API key (`eu.posthog.com`): funnel and event queries,
    e.g. `scripts/posthog-funnel.sh`
  - Sentry token (`de.sentry.io`): issues and events, where no Sentry
    connector is attached
  - `ADMIN_API_KEY` (`api.rescuedogs.me`, `X-API-Key`): the GET-only
    `/api/monitoring/*` and `/api/llm/*` endpoints (e.g. scraper health), and
    `POST /api/admin/query`, read-only SQL on production as `claude_ro`
  - GitHub goes through the built-in GitHub tools; `gh` may be missing
- **Production data**: the cloud can't reach Postgres directly, so the
  `postgres` MCP server (`.mcp.json`, shared with the laptop) sends its
  `query` tool to `POST /api/admin/query` over HTTPS. Same tool, same
  read-only role as on the laptop.
- **Never set `DATABASE_URL` or `RAILWAY_DATABASE_URL` in a cloud
  environment.** `config.py` prefers `DATABASE_URL` over `DB_*`, so tests
  and the dev API would run against production, and the backfill and
  migration commands write to `RAILWAY_DATABASE_URL`. The setup script and
  the seed refuse to run when either is set. Monitoring stays off because
  the Sentry DSNs and PostHog token are unset; keep it that way.
- **`next dev` rewrites `tsconfig.json`** (adds `.next/dev/dev/types`)
  when `NODE_ENV` isn't `development`. `pnpm dev` pins it; if you run
  `next dev` directly, don't set `NODE_ENV`.

## Where Knowledge Lives

Work happens both on a laptop and in cloud sessions, and agent memory
doesn't travel between them. Anything the next session needs goes in the
repo, in the same PR as the work:

- Production quirks, incidents and runbooks: `docs/technical/operational-knowledge.md`
- Rules for every change: this file
- Epic-scoped decisions: `docs/epics/<issue>-<slug>.md`. When the epic
  closes, move what lasts into permanent docs and delete the epic file.

Agent memory is only for things specific to one machine.

## Config Management

```bash
uv run python management/config_commands.py list      # List organizations
uv run python management/config_commands.py sync      # Sync to database
uv run python management/config_commands.py profile --org-id 11  # LLM profiling
uv run python management/llm_commands.py generate-profiles       # Batch enrichment
```

## Database Schema Highlights

```sql
animals: columns include id, name, breed, standardized_breed, properties(JSONB),
         dog_profiler_data(JSONB), status, availability_confidence, slug, blur_data_url
organizations: columns include id, name, slug, config_id, active, ships_to(JSONB),
               website_url, country, city, social_media(JSONB)
-- animals has no GIN index: a filter on its JSONB columns scans the table
-- See database/schema.sql, explained in docs/reference/database-schema.md
```

## Emergency Commands

```bash
# Database
psql -d rescue_dogs -c "SELECT COUNT(*) FROM animals WHERE active = true;"
# Or use Postgres MCP: mcp__postgres__query tool
# Backups and hung cron runs: docs/technical/operational-knowledge.md

# Frontend rebuild
cd frontend && rm -rf node_modules .next && pnpm install && pnpm build

# Python environment rebuild
rm -rf .venv && uv sync --python 3.12

# Single test
uv run pytest tests/api/test_swipe_endpoint.py::test_name -v
pnpm jest --testNamePattern="PersonalityTraits" --watchAll=false
```

## API Endpoints

- `/api/animals`: CRUD + filtering, search, stats, breeds
- `/api/dogs/swipe`: Tinder-like discovery interface
- `/api/llm`: Enrichment coverage stats (admin-key gated; enrichment itself runs in the cron)
- `/api/organizations`: Org management, metrics, stats
- `/api/monitoring`: Scraper status, metrics (admin key). The health check is `/health`
- `/api/sentry-test`: Error tracking debug endpoints (not in production)

## LLM Integration

- Model: pinned to `openai/gpt-6-luna` via `LLM_DEFAULT_MODEL` on the cron
  service `thriving-appreciation` ($0.0012/dog, 48/48 on a like-for-like test
  with the fewest invented facts, 2026-12-23). The code default is the same
  model (#858)
- Tuning: `LLM_DEFAULT_MODEL` (and `LLM_COST_TIER`, which only applies to
  `openrouter/auto`). Profiling takes its model from these alone; only the
  unused default of `RetryConfig` still hardcodes one
- Why pinned: the auto-router caused two silent failure classes - 400s from
  reasoning-only endpoints (123 dogs unprofiled) and reasoning models spending
  the budget so the JSON answer was truncated (#409). Re-check for a better
  model roughly monthly, judging invented facts, not only success and price
- Reasoning is capped at `effort: low`, never disabled; profile requests get
  8000 tokens / 60s so reasoning cannot crowd out the answer. A completion cut
  off by the limit raises `TruncatedLLMResponseError` (or
  `EmptyLLMResponseError` if nothing came back at all)
- Config: `configs/llm_organizations.yaml`
- Prompts: `prompts/organizations/*.yaml`. The tagline rule is shared:
  `services/llm/tagline.py` (one true detail, or none)
- Details: `docs/features/llm-data-enrichment.md`

## Documentation

This file is the single source of truth for agent instructions. `CLAUDE.md`
imports it; do not duplicate content between them.

- Architecture: `docs/technical/architecture.md`
- Scrapers: `docs/technical/scraper-architecture.md`
- LLM pipeline: `docs/features/llm-data-enrichment.md`
- Product analytics (PostHog): `docs/features/product-analytics.md`
- Production quirks, incidents, runbooks: `docs/technical/operational-knowledge.md`
- Design system (type, colour, photos, image sizes): `docs/technical/design-system.md`
- Setup: `docs/guides/installation.md`
- Deployment: `docs/guides/deployment.md`
- Testing: `docs/guides/testing.md`
- Operational runbooks: the `ops-commands` skill
