# Database Schema Management

## Current Architecture (2026-02-16)

### Single Source of Truth: `schema.sql`

`database/schema.sql` is the **sole source of truth** for database structure in dev and CI.
It contains all tables, columns, constraints, and indexes synced with production.

**Production migrations** use Alembic in `migrations/railway/` — the only migration system.

**A schema change goes in both**, in one PR: a new migration and the same change in
`schema.sql`. `tests/database/test_migrations_match_schema.py` builds a database from
each and fails when they differ (#864). It needs a role that may create databases, so
it skips where the local one can't; CI always runs it.

### Setup Workflow

1. `python database/db_setup.py` — creates tables and indexes from schema.sql
2. `python management/config_commands.py sync` — syncs organization configs
3. `python management/config_commands.py run [org-id]` — runs scrapers

### Core Tables

- **organizations** — rescue organizations with metadata and configuration
- **animals** — dogs available for adoption with standardized fields
- **scrape_logs** — detailed scraping metrics and monitoring
- **service_regions** — geographic service areas per organization

## Migration History (Archived)

### Previous Migration Systems (Removed)

The project previously had 3 coexisting migration systems from organic growth:

1. **`database/migrations/*.sql`** — 13 incremental SQL files (removed 2026-02-16, consolidated into schema.sql)
2. **Root `migrations/*.sql`** — 4 orphaned SQL files (removed 2026-02-16)
3. **`schema_migrations` table** — dead migration tracking table (removed from schema.sql 2026-02-16)

Supporting code also removed:
- `ensure_migration_tracking()`, `add_organization()`, `setup_initial_data()`, `verify_index_performance()` from db_setup.py
- CI step that ran `database/migrations/*.sql` after schema.sql

### Evolution Timeline

- **2024-06-07**: Production-ready availability management added
- **2025-05-31**: Cleanup and standardization (dogs -> animals)
- **2025-07-09**: Migration files first consolidated into schema.sql
- **2026-02-16**: Full rationalization — single source of truth established, all orphaned files deleted
- **2026-08-20**: Alembic history reconciled — a second, never-applied root branch was
  removed, leaving `45c123f68726` (the revision production is stamped at) as the single
  root and head. `migrations/railway/versions/` was also un-gitignored; the rule
  contradicted the tracked files and silently dropped new migrations
- **2026-12-22**: The root migration builds production's real schema of August 2026, so the
  migrations work on an empty database (#864). Production is stamped past it and never runs it

## Troubleshooting

### Common Issues

**"Table already exists" errors:**
- Normal behavior — schema.sql uses `CREATE TABLE IF NOT EXISTS`
- Safe to run multiple times

**Missing columns:**
- Drop and recreate database: `dropdb rescue_dogs && createdb rescue_dogs`
- Re-run: `python database/db_setup.py`

**Schema drift from production:**
- Query prod indexes: `SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'animals';`
- Compare with schema.sql and update as needed. Last compared 2026-12-22 (#864): equal, except that
  production still has the unused `schema_migrations` table and `animals_external_id_org_unique`,
  a second copy of the unique index on `(external_id, organization_id)`
- Use Alembic in `migrations/railway/` for production schema changes
