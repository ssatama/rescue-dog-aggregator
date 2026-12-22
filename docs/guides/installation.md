# Installation

Needs Python 3.12+, Node.js 20+, PostgreSQL 16 or newer,
[uv](https://docs.astral.sh/uv/getting-started/installation/) and
[pnpm](https://pnpm.io/installation). Cloud sessions set themselves up; see
`AGENTS.md`, "Cloud Sessions".

## Backend

```bash
git clone https://github.com/ssatama/rescue-dog-aggregator.git
cd rescue-dog-aggregator
uv sync
cp .env.example .env

# The role .env and the tests use. Homebrew has none; Linux has it, without a password
createuser --superuser postgres
psql -d postgres -c "ALTER ROLE postgres PASSWORD 'postgres'"

createdb rescue_dogs
uv run python database/db_setup.py                       # tables, from database/schema.sql
uv run python management/config_commands.py sync         # the rescues, from configs/
uv run python management/seed_dev_data.py                # about 250 made-up dogs with real photos

uv run uvicorn api.main:app --reload                     # http://localhost:8000, docs at /docs
```

## Frontend

```bash
cd frontend
pnpm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
pnpm dev                                                 # http://localhost:3000
```

Check both:

```bash
curl http://localhost:8000/health
curl "http://localhost:8000/api/animals/?limit=1"
```

## Test database

The tests use a second database, which they empty before every test:

```bash
createdb test_rescue_dogs
DB_NAME=test_rescue_dogs uv run python database/db_setup.py
```

Run them as `docs/guides/testing.md` says.

## When something is off

| Symptom | Fix |
| --- | --- |
| A test or the API misses a column | The local database predates a schema change. `dropdb` it, then create and fill it again as above |
| "TESTING is true but DB_CONFIG is set to…" | `DB_NAME` in `.env` won over the test database. Set `DB_NAME=test_rescue_dogs` for that command |
| A browser scraper finds no Chromium | `uv run playwright install chromium` |
| Port 3000 is taken, or stale frontend builds | `cd frontend && rm -rf .next`, then `pnpm dev` |
| An image shows the placeholder | The photo has no R2 variants: "Images" in `docs/technical/architecture.md` |

Production problems: `docs/technical/operational-knowledge.md`.
