# Deployment

A merge to `main` deploys what it changed: Vercel the frontend, Railway the
API and the scraper cron. Nothing else is needed for an ordinary change. How
production is set up, what breaks and how to fix it is in
`docs/technical/operational-knowledge.md` (services, secrets, the database
tunnel, backups, hung cron runs, caching).

| Part | Where | Runs |
| --- | --- | --- |
| Frontend | Vercel | `frontend/` |
| API | Railway | `start.sh` |
| Scrapers | Railway cron, Mon/Thu/Sat 15:00 UTC | `start.sh` with `SERVICE_TYPE=cron` |
| Database | Railway, PostgreSQL 16 | |
| Browser | Railway, Browserless | |

Don't merge scraper or service changes from two hours before a cron run until
it has finished.

`.env.example` lists the backend's main variables. Production gets the database as
`DATABASE_URL`, and needs `ENVIRONMENT=production` and `ALLOWED_ORIGINS`: the
API doesn't start without the origins. The frontend's are in
`frontend/.env.example`.

## Applying migrations

Migrations are **not** run on deploy. `start.sh` launches either uvicorn or the
scraper cron and never invokes Alembic, so a schema change reaches production
only when someone runs it by hand.

Apply the migration **before** merging code that depends on the new column, or
the next scraper run fails on every animal. Additive nullable columns are safe
to apply ahead of the code.

```bash
# Through the tunnel: "Railway" in docs/technical/operational-knowledge.md
export RAILWAY_DATABASE_URL="<the Railway Postgres connection string, with the tunnel's host and port>"
uv run alembic -c migrations/railway/alembic.ini current   # confirm the target
uv run alembic -c migrations/railway/alembic.ini upgrade head
```

`migrations/railway/env.py` reads `RAILWAY_DATABASE_URL`; `alembic.ini` holds
only a placeholder, so a missing variable fails loudly rather than silently
migrating a local database.

The same two commands build an empty production database, without
`schema.sql`.

## Checking a deploy

```bash
curl https://api.rescuedogs.me/health
curl "https://api.rescuedogs.me/api/animals/?limit=1"
```

Sentry shows new errors. To undo a deploy, revert the pull request; both hosts
can also go back to an earlier build from their dashboards.
