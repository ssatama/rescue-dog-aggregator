# Architecture

How the parts fit together. Details live next to this file:
`scraper-architecture.md`, `design-system.md`, `operational-knowledge.md`,
`../features/llm-data-enrichment.md`, `../reference/database-schema.md`.

```
Rescue websites
   ↓  scrapers/, Railway cron, Mon/Thu/Sat 15:00 UTC
   ↓  standardize → save → photos to Cloudflare R2 → AI profile (OpenRouter)
PostgreSQL 16 (Railway)
   ↓  api/, FastAPI on Railway (api.rescuedogs.me)
Next.js 16 on Vercel (www.rescuedogs.me)      MCP server (mcp.rescuedogs.me, own repo)
```

After a scrape, the cron tells Vercel which cached pages to drop
(`services/revalidation_client.py` → `frontend/src/app/api/revalidate`).

## Folders

| Path | What |
| --- | --- |
| `api/` | FastAPI: `routes/`, and the queries in `services/` |
| `scrapers/` | `base_scraper.py` and its mixins, one folder per rescue |
| `services/` | What a scrape uses: database, photos, sessions, metrics, browser |
| `services/llm/` | AI profiles |
| `utils/` | Shared rules: breeds, sizes, ages, R2, YAML loading |
| `configs/organizations/` | One YAML per rescue; `configs/llm_organizations.yaml` maps prompts |
| `prompts/organizations/` | Profile prompts |
| `management/` | Command line tools and the cron's entry point |
| `database/`, `migrations/railway/` | `schema.sql` for laptops and CI, Alembic for production |
| `frontend/src/` | `app/` (pages), `components/`, `services/` (API calls), `utils/` |
| `tests/` | Backend tests. Frontend tests sit in `frontend/src` |

## Data

Four tables (`database/schema.sql`): `animals`, `organizations`, `scrape_logs`
(one row per run) and `service_regions`. On `animals`, `breed_raw` keeps the
rescue's own words and the standardized columns are derived from it;
`properties` (JSONB) holds the scraped texts and `dog_profiler_data` (JSONB)
the AI profile.

A dog missing from its rescue's listing becomes "no longer listed" after three
runs. Nothing records an adoption: it can't be seen from outside.

## API

`/api/animals`, `/api/organizations`, `/api/search`, `/api/dogs/swipe` and
`/health` are public. `/api/llm`, `/api/admin` and `/api/monitoring` (but for
the pool's health) need `X-API-Key`. `/api/sentry-test` is off in production.
Every endpoint is at `/docs` on a running API.

The queries are plain SQL through psycopg2, from one connection pool per
process (`api/database/connection_pool.py`, `services/connection_pool.py`).
Routes that use it are `def`, not `async def`: psycopg2 blocks, and would stop
every other request.

## Services on Railway

`start.sh` runs the API, or the cron where `SERVICE_TYPE=cron`. Browser
scrapers connect to Browserless there and to a local Chromium on a laptop
(`services/playwright_browser_service.py`). Migrations are run by hand:
`docs/guides/deployment.md`.

## Images

`FallbackImage` tries, in order:

1. next/image through the custom loader (`src/utils/r2ImageLoader.ts`), which
   serves the pre-generated WebP variant of an R2 photo
   (`<key>_w{320,640,1200}.webp`)
2. The original R2 file, unoptimized (a variant is missing)
3. Local placeholder (`/placeholder_dog.svg`)
4. An emoji (🐕)

Variants are written next to each original when it is uploaded
(`utils/image_variants.py`, `R2Service.upload_variants`), and
`ensure_variants` creates missing ones whenever a scrape sees a photo already
stored. `management/backfill_image_variants.py` covers everything referenced
from the database. A photo hardcoded in the frontend needs its variants made
by hand (`R2Service.ensure_variants`). Nothing uses Cloudflare's
`/cdn-cgi/image/` resizing: it is billed per transformation (#761).

## Decisions worth knowing

- **The AI model is pinned** to `google/gemini-3.8-flash`. OpenRouter's
  auto-router caused silent failures and cost more: `AGENTS.md`, "LLM Integration".
- **Playwright is the only browser path.** Browserless v2 dropped Selenium (#566).
- **JSONB for what each rescue says in its own way**, columns for what the
  site filters and sorts on.
