# Rescue Dog Aggregator

An open-source platform that aggregates rescue dog listings from multiple European and UK organizations into a single searchable interface.

**Live at [www.rescuedogs.me](https://www.rescuedogs.me)**

| Metric        | Value                                 |
| ------------- | ------------------------------------- |
| Active Dogs   | 1,500+                                |
| Organizations | 12 active                             |
| AI Profiling  | 97%+ success rate                     |

---

## Problem Statement

Finding rescue dogs requires visiting multiple websites with different interfaces, search capabilities, and data formats. This platform solves that problem by aggregating listings from multiple organizations into one searchable interface with AI-powered personality profiling.

## Features

### Search & Discovery

- Unified search across 12 rescue organizations (UK and Europe)
- Filter by breed, size, age, energy level, and personality traits
- Swipe interface for browsing dogs (Tinder-style discovery)
- Breed directory with statistics
- Organization profiles with dog counts

### AI/LLM Integration

- Personality profiling from descriptions (energy, trainability, compatibility)
- Automatic trait extraction and standardization
- Multi-language support (German, French, Spanish, Italian, etc.)
- Cost-efficient processing (~$0.0085 per dog)
- 97%+ success rate with Gemini Flash via OpenRouter

### Data Processing

- Automated scraping from rescue websites (HTTP + Playwright)
- Standardization of breed names, ages, and sizes
- Multi-language description translation
- Availability tracking with confidence scoring
- Duplicate detection across organizations

### MCP Server Integration

Claude users can discover rescue dogs through natural conversation. Add the
connector from the [Claude Connectors Directory](https://claude.ai/directory/connectors/rescue-dogs),
or in Claude Code:

```bash
claude mcp add --transport http rescuedogs https://mcp.rescuedogs.me/mcp
```

8 tools available: search, details, breeds, stats, filters, organizations, preferences matching, adoption guide.

---

## Architecture

### Tech Stack

| Layer              | Technology                                        |
| ------------------ | ------------------------------------------------- |
| Backend            | Python 3.12+ / FastAPI / PostgreSQL 16 / Alembic  |
| Frontend           | Next.js 16 (App Router) / React 19 / TypeScript 5 |
| AI                 | OpenRouter, pinned to Gemini 3.8 Flash            |
| Browser Automation | Playwright (Browserless v2 in production)         |
| Monitoring         | Sentry (dev + prod)                               |
| Hosting            | Vercel (frontend) + Railway (backend + DB + cron) |
| Package Management | uv (backend) + pnpm (frontend)                    |
| Linting            | ruff (Python) + ESLint (TypeScript)               |

### System Overview

```
Frontend (Next.js 16)
    ↓ API calls
Backend (FastAPI)
    ↓ Routes → Services → Database
PostgreSQL 16 (JSONB for metadata)
    ↑ Data collection
Scrapers (14 organizations)
    ↑ Configuration
YAML configs + LLM prompts
```

### Project Structure

```
api/                    # FastAPI backend
├── routes/             # Endpoints (animals, organizations, search, swipe, etc.)
services/               # What a scrape uses (database, photos, sessions)
├── llm/                # LLM profiling pipeline
scrapers/               # 14 organization scrapers
frontend/src/
├── app/                # Next.js App Router pages
├── components/         # Feature-organized UI
configs/organizations/  # YAML configs (14 orgs)
tests/                  # Backend tests (frontend tests sit in frontend/src)
migrations/             # Alembic database migrations
management/             # CLI tools
```

### Active Organizations

| Organization                 | Based in | Technology           |
| ---------------------------- | -------- | -------------------- |
| Dogs Trust                   | UK       | Playwright           |
| Many Tears Rescue            | UK       | Playwright           |
| REAN                         | UK       | HTTP                 |
| Woof Project                 | Cyprus   | HTTP                 |
| MISIs Animal Rescue          | Serbia   | Playwright           |
| Daisy Family Rescue          | Germany  | HTTP                 |
| Tierschutzverein Europa      | Germany  | HTTP                 |
| Hunderettung Europa          | Germany  | HTTP (WordPress API) |
| The Underdog                 | UK       | HTTP                 |
| Pets in Turkey               | Turkey   | HTTP                 |
| Animal Rescue Bosnia         | Bosnia   | HTTP                 |
| Santer Paws Bulgarian Rescue | Bulgaria | HTTP                 |

Galgos del Sol (Spain) and Furry Rescue Italy have scrapers but are disabled.

### API Endpoints

```
/api/animals           # Browse and filter dogs
/api/dogs/swipe       # Tinder-like discovery interface
/api/organizations    # Rescues and their dogs
/api/search           # Search suggestions
/health               # Health check
/docs                 # Interactive API documentation
```

---

## Quick Start

### Prerequisites

- Python 3.12+
- PostgreSQL 16+
- Node.js 20+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- [pnpm](https://pnpm.io/) (Node.js package manager)

### Installation

```bash
# Clone repository
git clone https://github.com/ssatama/rescue-dog-aggregator.git
cd rescue-dog-aggregator

# Setup backend
uv sync --python 3.12

# Configure environment, with your Postgres role as DB_USER and DB_PASSWORD
cp .env.example .env

# Setup database (local schema comes from schema.sql, not Alembic)
createdb rescue_dogs   # "role does not exist"? See Installation, below
uv run python database/db_setup.py
uv run python management/config_commands.py sync
uv run python management/seed_dev_data.py   # made-up dogs with real photos

# Start backend
uv run uvicorn api.main:app --reload
# API at http://localhost:8000

# Setup frontend (new terminal)
cd frontend
pnpm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
pnpm dev
# Frontend at http://localhost:3000
```

More, including the test database: [Installation](docs/guides/installation.md).

---

## Testing

The project follows strict test-driven development.

```bash
uv run pytest -m "unit"             # Quick feedback, no database needed
uv run pytest -m "not browser"      # What CI runs

cd frontend
pnpm jest --watchAll=false          # Unit tests
pnpm build                          # Build verification
```

Markers say what a test needs, not how fast it is. The test database, the
markers and how to write tests: [Testing](docs/guides/testing.md).

---

## Configuration Management

Organizations are managed through YAML configuration files.

```bash
# List all organizations
uv run python management/config_commands.py list

# Sync configs to database
uv run python management/config_commands.py sync

# Run LLM enrichment
uv run python management/config_commands.py profile --org-id 11
uv run python management/llm_commands.py generate-profiles

# Profile coverage per rescue
uv run python management/llm_commands.py stats
```

A new rescue: [Adding a New Rescue](docs/technical/scraper-architecture.md#adding-a-new-rescue).

---

## Production Operations

### Deployment

- **Frontend**: Vercel (automatic from main branch)
- **Backend**: Railway (automatic from main branch)
- **Database**: Railway PostgreSQL (no automated backups; `pg_dump` by hand)
- **Scrapers**: Railway cron job (Mon/Thu/Sat 3pm UTC)

### Monitoring

- **Sentry**: Error tracking for both frontend and backend
- **Health check**: `/health`
- **Metrics**: Performance and business metrics collection

`.env.example` lists the main environment variables the backend reads.

---

## Documentation

- [System Architecture](docs/technical/architecture.md) - Complete system design
- [MCP Server](docs/technical/mcp-server.md) - Claude integration guide
- [Scraper Architecture](docs/technical/scraper-architecture.md) - Scraper patterns
- [LLM Enrichment](docs/features/llm-data-enrichment.md) - AI profiling system

---

## Contributing

We welcome contributions to help rescue dogs find homes.

### Development Workflow

1. Fork the repository
2. Create a feature branch
3. **Write tests first** (TDD required)
4. Implement the feature
5. Run pre-commit validation:
   ```bash
   uv run ruff check . --fix && uv run ruff format . && \
   uv run pytest -m 'not browser' --maxfail=3 && \
   cd frontend && pnpm tsc --noEmit && pnpm lint && pnpm jest --watchAll=false
   ```
6. Submit a pull request

### Code Standards

- Test-driven development required
- Pure functions, no side effects
- Small, focused functions
- Type hints (Python) and strict TypeScript
- No commented-out code or dead code

---

## License

MIT License - see [LICENSE](LICENSE) for details.

---

**Built to help rescue dogs find their forever homes.**
