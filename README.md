# Rescue Dog Aggregator

An open-source platform that aggregates rescue dog listings from multiple European and UK organizations into a single searchable interface.

**Live at [www.rescuedogs.me](https://www.rescuedogs.me)**

| Metric        | Value                                 |
| ------------- | ------------------------------------- |
| Active Dogs   | 1,500+                                |
| Organizations | 12 active                             |
| AI Profiling  | 97%+ success rate                     |
| Test Coverage | 133 backend + 270 frontend test files |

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
| Backend            | Python 3.12+ / FastAPI / PostgreSQL 15 / Alembic  |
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
PostgreSQL 15 (JSONB for metadata)
    ↑ Data collection
Scrapers (14 organizations)
    ↑ Configuration
YAML configs + LLM prompts
```

### Project Structure

```
api/                    # FastAPI backend
├── routes/             # 8 route modules (animals, swipe, llm, etc.)
services/               # 16 core services
├── llm/                # LLM profiling pipeline (20 files)
scrapers/               # 14 organization scrapers
frontend/src/
├── app/                # Next.js App Router pages
├── components/         # Feature-organized UI (22 dirs)
configs/organizations/  # YAML configs (14 orgs)
tests/                  # 133 backend test files
frontend/src/           # 270 frontend test files (colocated)
migrations/             # Alembic database migrations
management/             # CLI tools (19 scripts)
```

### Active Organizations

| Organization                 | Based in | Technology           |
| ---------------------------- | -------- | -------------------- |
| Dogs Trust                   | UK       | Playwright           |
| Many Tears Rescue            | UK       | Playwright           |
| REAN                         | UK       | Playwright           |
| Woof Project                 | Cyprus   | HTTP                 |
| MISIs Animal Rescue          | Serbia   | Playwright           |
| Daisy Family Rescue          | Germany  | Playwright           |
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
/api/enhanced_animals  # AI-enriched data, semantic search
/api/swipe            # Tinder-like discovery interface
/api/organizations    # Organization management
/api/llm              # Enrichment, translation, batch processing
/api/monitoring       # Health checks, scraper status
/docs                 # Interactive API documentation
```

---

## Quick Start

### Prerequisites

- Python 3.12+
- PostgreSQL 15+
- Node.js 18+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- [pnpm](https://pnpm.io/) (Node.js package manager)

### Installation

```bash
# Clone repository
git clone https://github.com/ssatama/rescue-dog-aggregator.git
cd rescue-dog-aggregator

# Setup backend
uv sync

# Setup database (local schema comes from schema.sql, not Alembic)
createdb rescue_dogs
uv run python database/db_setup.py

# Configure environment
cp .env.example .env
# Edit .env with your database credentials

# Start backend
uv run uvicorn api.main:app --reload
# API at http://localhost:8000

# Setup frontend (new terminal)
cd frontend
pnpm install
pnpm dev
# Frontend at http://localhost:3000
```

---

## Testing

The project follows strict test-driven development.

### Backend Tests

```bash
# Tier 1: Quick feedback (2-3 min)
uv run pytest -m "unit or fast" --maxfail=5

# Tier 2: CI tests (5-8 min)
uv run pytest -m "not slow and not browser" --maxfail=3

# Tier 3: Full suite (10-15 min)
uv run pytest

# Single test
uv run pytest tests/api/test_swipe_endpoint.py::test_name -v
```

### Frontend Tests

```bash
cd frontend

pnpm test              # Unit tests
pnpm test -- --watch   # Watch mode
pnpm build             # Build verification
```

### Test Markers

Markers say what a test **needs**, not how fast it is. `--strict-markers` is
on, so an unregistered marker is an error rather than a silent no-op.

- `@pytest.mark.database` - Requires a PostgreSQL database
- `@pytest.mark.browser` - Requires a real browser (Playwright)
- `@pytest.mark.external` - Requires external APIs or credentials
- `@pytest.mark.real_clock` - Must observe real elapsed time
- `@pytest.mark.unit` - Pure logic, no I/O
- `@pytest.mark.integration` - Exercises more than one internal component
- `@pytest.mark.benchmark` - Measures performance rather than asserting behaviour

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

# Cost report
uv run python management/llm_commands.py cost-report
```

### Adding a New Organization

1. Create YAML config: `configs/organizations/[slug].yaml`
2. Create scraper: `scrapers/[slug]/scraper.py` (extend `BaseScraper`)
3. Add LLM prompt: `prompts/organizations/[slug].yaml`
4. Sync: `uv run python management/config_commands.py sync`
5. Test: `uv run pytest tests/scrapers/test_[slug].py -v`

---

## Production Operations

### Deployment

- **Frontend**: Vercel (automatic from main branch)
- **Backend**: Railway (automatic from main branch)
- **Database**: Railway PostgreSQL (no automated backups; `pg_dump` by hand)
- **Scrapers**: Railway cron job (Mon/Thu/Sat 3pm UTC)

### Monitoring

- **Sentry**: Error tracking for both frontend and backend
- **Health checks**: `/api/monitoring/health` endpoint
- **Metrics**: Performance and business metrics collection

### Environment Variables

```bash
# Backend
DATABASE_URL=postgresql://user:pass@localhost/rescue_dogs
OPENROUTER_API_KEY=xxx
SENTRY_DSN_BACKEND=xxx

# Browser automation (production)
BROWSERLESS_WS_ENDPOINT=wss://chrome.browserless.io
BROWSERLESS_TOKEN=xxx

# Frontend
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SENTRY_DSN=xxx
```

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
   uv run pytest -m 'not slow and not browser' --maxfail=3 && \
   cd frontend && pnpm lint && pnpm test -- --passWithNoTests --watchAll=false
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
