# Operational knowledge

Hard-won facts about production that aren't obvious from the code. Each entry
says what is true, why it matters, and what to do. Dates are when it was
verified; re-check anything old before acting on it. Add to this file (in a
PR) whenever you learn something the next session would otherwise rediscover.

## Railway

**Services** in project `jubilant-serenity`: `rescue-dog-aggregator` (API),
`thriving-appreciation` (**the scraper cron**, not the API), `Postgres`,
`Browserless`, `rescuedogs-mcp`. Cron-specific variables go on
`thriving-appreciation`.

**Secrets and where they live** (after the 2026-10-23 rotation). Every one
was rotated after Railway's environment-variable breach of 2026-10-21, in
which an attacker read customer variables, AI keys first.
- API: `ADMIN_API_KEY`, `DB_PASSWORD`, `READONLY_DATABASE_URL` (`claude_ro`),
  `SENTRY_DSN_BACKEND`. The API never touches R2.
- Cron: `OPENROUTER_API_KEY`, `R2_ACCESS_KEY_ID`/`R2_SECRET_ACCESS_KEY` (an
  Object Read & Write token scoped to the images bucket), `DATABASE_URL`,
  `BROWSERLESS_WS_ENDPOINT` (the token is its `?token=`; the code's
  `BROWSERLESS_TOKEN` is unset, and the cron's `BROWSER_TOKEN` copy is unread),
  `REVALIDATION_TOKEN` (also on Vercel), `SENTRY_DSN_BACKEND`.
- Browserless: `TOKEN` and `BROWSER_TOKEN`, the same value.
- Copies elsewhere: laptop `.env` (`OPENROUTER_API_KEY`, `R2_*`,
  `ADMIN_API_KEY`, both database URLs). The claude.ai cloud environment's
  `ADMIN_API_KEY` was **not** updated, so `/api/admin/query` (and the
  Postgres MCP) fail in cloud sessions until it is.

Rotating, learned the hard way:
- Revoke at the provider first; deleting a Railway variable un-leaks nothing.
- A variable change only reaches a service on its next deploy. Use **Deploy
  latest commit**: redeploying a build from before 2026-10-21 errors.
- The API's `DB_PASSWORD` is a literal copy, not a reference. Regenerating
  the Postgres password (Postgres → Database → Credentials → Regenerate)
  updates `PGPASSWORD`, `DATABASE_URL` and the cron's `DATABASE_URL`, but not
  this one, and the API answers 503 on every new connection until it is set
  and redeployed (3 minutes of 503s on 2026-10-23).
- Cloudflare shows three values for a new R2 token. `R2_ACCESS_KEY_ID` is the
  32-character Access Key ID and `R2_SECRET_ACCESS_KEY` the 64-character
  Secret Access Key, never the Token value.

**The production database is private** (since 2026-10-23). The public TCP
proxy (`hopper.proxy.rlwy.net`) is gone; the API and cron use
`postgres.railway.internal`. From the laptop, open a tunnel and keep it
running in its own terminal:

```bash
railway connect Postgres --tunnel-only --port 54329
```

`.env` points `RAILWAY_DATABASE_URL` (as `postgres`) and
`PROD_RO_DATABASE_URL` (as `claude_ro`) at `localhost:54329`, so migrations,
manual production runs and the Postgres MCP work only while it is open.
**The tunnel accepts any password** (it ends inside the container, where local
connections are trusted, and your Railway login is the guard), so a login
through it proves nothing about a password. Check one against the stored
SCRAM verifier in `pg_authid` instead.

**Backups.** The Hobby plan can't create Railway backups. Dump through the
tunnel with a client at least as new as the server (Postgres 16):
`brew install postgresql@17`, then
`/opt/homebrew/opt/postgresql@17/bin/pg_dump -h localhost -p 54329 -U postgres -d railway -Fc -f <file>`.
The database was about 80 MB (12 MB dumped) on 2026-10-23.

Restoring, with `pg_restore` from the same folder:

- **To a laptop** (tested 2026-12-22 with a production dump):
  `pg_restore --clean --if-exists --no-owner --no-acl -d rescue_dogs <file>`.
  It replaces what is in that database.
- **To production** (steps rehearsed on a local database, never run for
  real; only with the maintainer's go-ahead):
  1. Make sure no cron run is active or due soon.
  2. Restore the file to a laptop first and check the row counts.
  3. Open the tunnel and take a fresh dump of production as it is now.
  4. Restore through a SQL file, in one transaction, so a failure changes
     nothing. `pg_restore` 17 writes a setting that Postgres 16 doesn't know,
     which is why it can't restore directly. Don't add `--no-acl`, or
     `claude_ro` loses its access, and don't pipe the steps together: a cut-off
     stream could commit.

     ```bash
     pg_restore --clean --if-exists -f restore.sql <file> &&
     sed -i '' '/^SET transaction_timeout = 0;$/d' restore.sql &&
     psql -X --single-transaction -v ON_ERROR_STOP=1 -h localhost -p 54329 -U postgres -d railway -f restore.sql
     ```
  5. Everything scraped since the dump is gone until the next cron run.
     Purge the site's cache afterwards, or dog pages keep the old data.

**Cron schedule** is Mon/Thu/Sat 15:00 UTC (dashboard, 2026-07-15). Neither
the CLI nor the Railway MCP exposes `cronSchedule`; only the dashboard's Cron
Runs tab does. Repo docs once claimed "Tue/Thu/Sat 6am" and caused a false
"missed run" alarm, so never infer the schedule from docs or log timestamps.

**Don't merge scraper changes in the 2 hours before a cron run** (Mon/Thu/Sat
15:00 UTC), and never while one is running: a merge redeploys the cron
service.

**Requests queue for one of 5 database connections** (#850). Routes take their
cursor with `POOLED_CURSOR` and are plain `def`. Until December 2026 they were
`async def` around blocking queries, so queries ran one at a time while each
waiting request held a connection, and about 50 at once emptied the pool
(503 `POOL_EXHAUSTED`). A bigger pool doesn't help: in a load test 5
connections beat 10 and 20. `DB_POOL_SIZE` changes it.

**The API exits when it can't reach the database at startup** (#854), after
six attempts in about 30 seconds, and Railway restarts it. It used to start
without a pool and answer 503 until someone restarted it. The restart policy
must stay `ALWAYS`: `ON_FAILURE` gives up after 10 restarts, and the API would
stay down after a longer outage. `/health` uses the same pool as the routes, so
it answers 503 when they would, and Railway also restarts a live API whose
`/health` keeps failing. Queries stop after
25 seconds (`statement_timeout`), and after a Postgres restart the dead
connections are replaced without failing a request. Pool failures are logged as
warnings, because every ERROR line is a Sentry event of its own and Sentry
already reports the 503.

**The API's DB pool retries a dropped new connection** (#624). A handshake
the server drops ("server closed the connection unexpectedly") on
`postgres.railway.internal` shows up a few times a week without a Postgres
restart (PYTHON-FASTAPI-2N/3K/3M, 2026-09). `api/database/connection_pool.py`
tries three times, connects with
`connect_timeout` 5s (`DB_POOL_CONNECT_TIMEOUT`, because `getconn` holds the
pool lock while connecting), and answers 503 `CONNECTION_REFUSED` if it never
connects (`POOL_EXHAUSTED` means only a full pool). The scrapers'
pool, `services/connection_pool.py` (#632, one per process, from
`get_database_pool()` in `utils/db_connection.py`), discards stale connections
and retries a dropped connect through `retry_connect`, including the
connections it opens when it is built. No pool retries a permanent failure: a bad password, a missing
database or "too many clients".

**Scraper problems in Sentry** (#855): one issue per kind of problem and
rescue, and one event per problem. Every ERROR log line becomes an event of its
own, so code that alerts Sentry logs at WARNING. A scraper process that dies
without a result, for example out of memory, is reported by the batch run,
which also closes its `scrape_logs` row. The summary lists runs that finished
with a warning in `warning_orgs`.

**A failed cron run usually means one org failed.** The batch reports
`overall_success: false` if *any* org fails; read `failed_orgs`. The commit
shown next to a run is just what was deployed, not the cause. Check
neighbouring runs (green neighbours mean a transient stall) and curl the
rescue's site before blaming code. Scrapers must separate failure altitude: a
*listing* failure must raise (an empty listing fires a false zero-dogs alert,
#215/#216), a *detail page* failure skips that dog. `navigate_with_retry`
returns `False` instead of raising, so check its return. Raise
`ListingIncompleteError` for a listing page that fails or lists no dogs when
the pagination says it exists, and fetch plain-HTTP listings with
`BaseScraper.get_listing_page`, which retries (#559).

**Playwright is the only browser path** (Selenium removed in #566). Tests
patch the scraper module's `get_playwright_service` with
`tests/fixtures/playwright_fakes.py` and serve saved HTML. Nothing reads
`USE_PLAYWRIGHT` any more, and the Railway variable was deleted on 2026-10-22.

**Cron import quirk (#211/#212, reverted in #213).** New modules under
`services/` once failed with `ModuleNotFoundError` in the cron container even
though the file was on disk; the API imported them fine. A module added in
#470 later imported without trouble, so it may be gone. Still import new
cron-side modules lazily behind `except ImportError`, and verify with a real
Run Now, not CI.

**Browserless session drops.** Dogs Trust (up to 47 SPA pages) hit
`TargetClosedError` in ~10% of runs; #259 retries the whole pagination from a
fresh browser. Retry from scratch, never salvage partial pages: partial
results let stale detection mark unseen dogs as gone. The deeper lever is a
session `timeout` param in `playwright_browser_service._build_ws_url`.

**Browserless sleeps between runs (2026-11-14).** Idle all week, it was the
biggest line on the Railway bill (~0.57 GB held 24/7, ~$6 of ~$12 usage), so
Railway Serverless is on for it (dashboard setting; Browserless is outside
`.railway/railway.ts`). It sleeps after ~10 minutes without outbound traffic
and any request wakes it. A cold boot outlasts the CDP connect's own retry,
so the cron calls `PlaywrightBrowserService.wait_until_ready()` once per run
(not in the per-org children): it polls `/json/version` for at most ~3 minutes
and logs "Browserless ready after N attempt(s)", or "rejected the token" on a
401/403 (a stale `BROWSERLESS_WS_ENDPOINT` after a rotation, not a sleep
problem). If the first org of a run fails to connect, look there first;
turning Serverless off restores the old always-on behaviour.

- The setting reaches only a **fresh** deployment. A redeploy (CLI, MCP or
  dashboard "Redeploy") reuses the old deployment's snapshot, which still has
  `sleepApplication: false`; Browserless stayed awake for 40 minutes that way.
  Deploy the template commit instead: `railway api 'mutation {
  serviceInstanceDeployV2(serviceId: "3022fc56-2c98-4d07-8162-df7c7b1b547a",
  environmentId: "cf725ca4-10aa-4dfc-95d6-2028086460d3", commitSha:
  "de69db7b7976932c2a2e1dee2cbbbd336df144b6") }'`. Check with `railway
  deployment list --service Browserless --json` (`meta.serviceManifest.deploy.sleepApplication`).
- `railway deployment list --service Browserless` shows `SLEEPING` while it
  sleeps. Measured 2026-11-14: asleep ~10 minutes after the last request, and
  the first request after that answered 200 in 3.8s.
- Each `/json/version` call launches a Chromium briefly, and Chromium talks
  to Google, which restarts the idle timer. Don't poll it to check sleep.

**Sequence desync after explicit ids.** Inserting rows with explicit ids by hand
doesn't advance pkey sequences. Unreset, the next insert collides
(`duplicate key ... _pkey`); on 2026-07-02 this killed every `scrape_logs`
insert and looked like a build failure. The remedy is
`SELECT setval('<table>_id_seq', (SELECT MAX(id) FROM <table>));`.

**Railway settings live in `.railway/railway.ts` (IaC, #728).** It replaced
`railway.json` / `railway.api.json`, which Railway stops reading on
2026-12-01. It declares only our two services (`partial =
"rescue-dog-aggregator"`); Postgres, Browserless and rescuedogs-mcp are outside
it. Variables are unmanaged, so the file never sees secrets. To change a
setting: edit the file, `cd .railway && pnpm install` once for the SDK, then
`railway config plan` and `railway config apply`. Pushing the file alone
changes nothing on Railway.

- `railway config migrate` only finds `railway.json`; it missed the API's
  custom path `railway.api.json`, so the API service was written by hand.
- `railway config migrate status` reported "no services read Config as
  Code" while both did (the build logs showed Nixpacks and the API's
  `/health` check). Trust the build logs.
- Apply before `railway config migrate cutover`: cutover clears the config
  path and redeploys, and the API's old dashboard start command,
  `python api/main.py`, imports and exits, so production goes down.
- The cron serves no HTTP, so it must not get a `healthcheck` (it would hang
  its deploys). It keeps `restartPolicyType: NEVER` (#367).

**Migrations are manual.** `start.sh` never runs Alembic. Apply a migration to production
**before** merging code that needs it, or the next cron fails on every
animal. From a laptop:

```bash
export RAILWAY_DATABASE_URL="$(grep -E '^RAILWAY_DATABASE_URL=' .env | cut -d= -f2- | tr -d "\"'")"
uv run alembic -c migrations/railway/alembic.ini upgrade head
```

`alembic.ini` holds a placeholder URL, so a missing variable fails loudly.

**Manual production runs from the laptop** (verified 2026-09-26). Run them
from a fresh worktree of `origin/main`, never a feature branch, with the
cron's environment. Keep clear of the cron: not in the hour before
Mon/Thu/Sat 15:00 UTC (a manual run has no timeout), and not while an
execution is still going, since the batch runs the orgs one after another
and can last well past 15:00. Check the Cron Runs tab, and that no log is
open:

```sql
SELECT o.config_id, sl.started_at::text FROM scrape_logs sl
JOIN organizations o ON o.id = sl.organization_id WHERE sl.status = 'running';
```

Then, from the main checkout (the subshell keeps the production URL out of
your shell, and `set -e` stops at the first failure, e.g. a leftover
worktree):

```bash
(
  set -e
  url="$(grep -E '^RAILWAY_DATABASE_URL=' .env | cut -d= -f2- | tr -d "\"'")"
  test -n "$url"
  git fetch origin
  git worktree add ../rda-prod-run origin/main
  trap 'git worktree remove --force ../rda-prod-run' EXIT
  cd ../rda-prod-run
  railway run -p 947b70e4-076f-4288-833a-ed1b1409a01d -e production -s thriving-appreciation -- \
    env DATABASE_URL="$url" TZ=UTC \
    uv run python management/railway_scraper_cron.py --org <config_id>
)
```

- `TZ=UTC` is required, here and in any laptop command that writes
  timestamps. The code writes naive `datetime.now()`, so a laptop run stores
  local time: its `scrape_logs` rows and `last_seen_at` land hours off the
  cron's, which can skip stale detection on either run.
- `DATABASE_URL` is overridden because the service's own points at
  `postgres.railway.internal`, which the laptop can't reach.
- A single `--org` run has no timeout (the #581 limit applies only to the
  batch). Ctrl-C and plain `kill` (SIGINT/SIGTERM) only set a shutdown flag
  that it never checks, and Ctrl-C can kill the subshell, whose trap then
  deletes the worktree under the still-running scraper. Don't Ctrl-C: stop a
  stuck run with `pkill -9 -f railway_scraper_cron`, then close its row
  (below).
- `railway run` brings the cron's `ENVIRONMENT=production` and Sentry DSN, so
  a laptop run's errors show up in Sentry as cron errors.

**A hung cron run.** The CLI can't stop one cron execution. The tested way is
`railway redeploy -p 947b70e4-076f-4288-833a-ed1b1409a01d -e production -s
thriving-appreciation` (not `railway up`, which deploys your checkout): it
ends the running execution without starting a new one, and the next run
comes at the next scheduled time. The GraphQL API has `deploymentStop(id)`
(via `railway api`), not yet tried on a cron execution. Either way, and after
a `kill -9` of a laptop run, nothing closes the in-flight org's log. Close it
by hand, for that org only, with `psql "$RAILWAY_DATABASE_URL"` (the
`postgres` MCP is read-only):

```sql
UPDATE scrape_logs SET status = 'error', completed_at = now() AT TIME ZONE 'UTC',
  error_message = 'Run stopped by hand'
WHERE status = 'running'
  AND organization_id = (SELECT id FROM organizations WHERE config_id = '<config_id>');
```

Since #581 a single hung scraper times out instead of blocking the batch, so
this should be rare.

**What closes a `scrape_logs` row** (#557, 2026-09-26). A run completes once,
with its metrics; a partial failure or a failed session start is a
`warning` with a note in `error_message`. An exception or a
`KeyboardInterrupt`/`SystemExit` closes the row as `error` from the `finally`
in `BaseScraper._run_with_connection`, which also writes a failed completion
once more as it was; the cron closes a timed-out org's row after its SIGKILL. Still open: a
Railway stop or redeploy mid-run (the cron's SIGTERM handler only sets a
flag) and a `kill -9` leave the in-flight row `running`; close it as above.
On 2026-09-26 38 such rows (oldest 2025-07-30) were closed as `error` with
"closed by the #557 cleanup". Check for new ones with
`SELECT count(*) FROM scrape_logs WHERE status = 'running' AND started_at < now() - interval '1 day'`.

## Deploys and caching (Vercel)

**Vercel builds production only when `frontend/` changed** since the last
successful production deploy (`frontend/scripts/vercel-ignore-build.sh`,
#786; `ignoreCommand` is capped at 256 characters, which broke #780). Each new deployment starts the dog pages' ISR cache cold, so a
backend-only deploy cost ~100K ISR write units (#781). Consequences: a
changed Vercel env var (e.g. a rotated `REVALIDATION_TOKEN`) needs a dashboard
Redeploy of the deployment marked Current (a redeploy of a skipped commit
is skipped again), and a backend change that breaks the API shape the frontend reads
no longer fails a prerender; it surfaces when pages re-render.

**Vercel and Railway can deploy on the same push to main.** A prerender failing
with "HTTP 502" usually means the API container was mid-swap, not a broken
dog or commit; check `railway deployment list --service
rescue-dog-aggregator` first. Fixed in #366 (fetch retry in
`frontend/src/utils/serverFetch.ts`, API healthcheck, `overlapSeconds`). The
retry budget must stay under `staticPageGenerationTimeout`.

**ISR caches failed renders.** A page that renders markup after a failed
fetch is cached as a success for the whole revalidate window (the dog page
served 84KB data-less shells for 48h, fixed in #344). In ISR routes a failed
or empty essential fetch must throw or `notFound()`. Spot this class by
comparing page sizes across live URLs.

**`serverAnimalsService` fetches throw; fallbacks are opt-in (#675).** A
failed fetch fails the render, so ISR keeps the last good page and retries on
the next request; a page never rendered before shows the error page, uncached.
A caller that may degrade uses `.orFallback` (`[]`, zero stats): the 404
page, a dog page's similar dogs and breed link, the country sitemap. Only the
GitHub Actions build takes the fallback by default (`buildsWithoutApi` in
`serverFetch.ts`), and `breedImagesService` uses `fallbackInBuildWithoutApi`
for the same. So a 5xx or 4xx from the API now shows as a 500 or a stale
page, not an empty section: read the API log first. Never export
non-component values from `"use client"` files for server use (#497); put
them in `constants/`.

**ISR write fan-out.** Every dog fetch is tagged `["animal", slug]`, so
purging bare `"animal"` invalidates all detail pages. ISR writes ≈ reads is
the signature. Lengthening `revalidate` can't help against a purge (#205
tried); scope purges to changed slugs (#315).

**Dog pages must not carry listing tags (#759).** A page is purged by every tag
any of its fetches carries. The similar-dogs fetch used `getAnimals` (tag
`"animals"`, 24h) and the breed link used `getBreedStats` (`"breed-stats"`).
Every scrape purges both, so all ~11K dog pages (1.6K live, the rest retired)
expired on every scrape and at least daily, and each crawler hit re-rendered
one: 87% of ISR writes, ~1.4M units a month. Dog page fetches now use
`DOG_PAGE_EXTRAS_CACHE` (tag `"dog-page-extras"`) and the 30-day
`DOG_PAGE_REVALIDATE`; changes reach the page through the per-slug purge.
ISR writes can no longer be read on Hobby; a rise shows as Active CPU in
`scripts/vercel_hobby_usage.py`.

**Vercel Hobby quota (epic #758).** rescuedogs and Berlin Sun Seeker share one
Vercel account, on the free Hobby plan since 22 December 2026, where going
over a limit can pause both projects instead of billing them. What keeps ISR
writes down, besides the crawler blocks below: a scrape purges only when a dog
changed, and nothing requests the purged pages (the IndexNow ping and its
warm-up rendered ~130 pages per scrape, so they were removed); retired dogs
get the small `RetiredDogPage`; breed pages use `BREED_PAGE_CACHE` (14 days,
not purged by scrapes); frontend Dependabot runs monthly, because each deploy
starts the cache cold; and `app/not-found.tsx` must never fetch. Next renders it
with every route, so its "recently listed" row put the `animals` tag and a
6-hour window on dog pages, and each scrape expired all of them (found
December 2026). Its "Waiting longest" row (#842) is fetched by the visitor's
browser for that reason. To check, build and look for `animals` in the
`x-next-cache-tags` of `.next/server/app/dogs/*.meta`. The tight Hobby limits are Active CPU (4 h)
and Fast Origin Transfer (10 GB). ISR writes had one too (200K units of 8 KB a
month), but on 2026-12-31 neither the Hobby docs nor `vercel billing usage` listed
ISR any more. Whether they still count is unknown, so keep them low. A firewall rule on both projects ("Deny AI
training crawlers", user-agent regex) returns 403 to GPTBot, ClaudeBot, CCBot,
meta-externalagent, Bytespider, Amazonbot and similar training crawlers. In
November 2026 `meta-externalagent` alone made twice as many requests as all
human visitors. `meta-webindexer` (Meta AI search) and `PetalBot` are blocked
the same way: they caused ~69% of dog-page ISR reads and ~76% of dog-page
renders (cold misses, each ~7 write units) for almost no visitors. Other search and
assistant agents are not blocked.

**`/api/revalidate` expires tags at once** (`{ expire: 0 }`, #735). It used
`"max"`, which is stale-while-revalidate: the page and its fetch share the
slug tag, so the request after a purge rebuilt the page from the still-stale
fetch and cached that for the whole revalidate window. Retired dogs (`robby-12114`) kept a
live, indexable listing for 8+ days that way, and stale detection didn't purge
them at all until #735. The scrapers purge a dog's slug when it is added,
updated, reactivated or retired; the adoption check's status changes and the
bulk `mark_found_animals_as_seen` reactivation still purge nothing. The Vercel
data cache survives deploys. After a production data write: purge, then verify
with `curl` + `grep`. Purges need
`REVALIDATION_TOKEN`, which lives only on `thriving-appreciation` (use
`railway run --service thriving-appreciation`). The sitemap routes are
different: they send `s-maxage=86400`, so Vercel's CDN keeps each one for up
to a day, and `revalidatePath` doesn't clear that copy. A unique cache-busting query
(`?v=$(date +%s)`; a reused one is cached too) shows what the route serves now; the plain URL catches up within a
day (seen after #702 changed the country pages).

**`STATIC_PARAMS_LIMIT = 500`** on `/dogs/[slug]` is tuned: prerendering all
dogs broke builds (#149, reverted by #196), and below 500 on-demand ISR costs
2.4s TTFB. `docs/SEO_ROADMAP.md` Epic 9 is stale on this. Only production
builds use 500; CI and preview builds prerender 10, because they read the
production API too (#849).

**Soft 404s (#441).** Dynamic routes return 200 + `noindex` for unknown slugs,
because the root `app/loading.tsx` streams before `notFound()` runs. Verify
any 404 change with `curl -o /dev/null -w "%{http_code}"` on the deployed URL.

**R2 limits** writes to 1/s *per object key*; there's no bucket-wide limit, so
galleries upload in parallel (5 workers). `get_existing_external_ids` only
skips dogs that have a gallery, so galleries backfill through the normal cron.

**The R2 bucket has 10 GB free**, shared with Berlin Sun Seeker's bucket. It
went over on 2026-12-26, mostly with photos nothing showed. After each batch
the cron now runs `management/image_cleanup.py`: it clears the gallery of dogs
not seen for 14 days (their page shows only the main photo, which stays), and
deletes photos that no row, logo or seed dog has referred to for 30 days, the
longest a cached page can show a replaced one. `cleanup/unused_since.json` in
the bucket holds since when each has been unused. It runs only on
Railway production, because a laptop's `.env` pairs the production bucket with
a local database, and refuses to delete over 10% of the bucket at once (a
Sentry warning; check with a dry run, then `--max-share`). Hardcoded photos are
safe only under `rescue_dogs/organizations/`. Deleted files can't be restored.

**Installable app, no service worker.** The site installs from
`app/manifest.ts` (Chrome/Edge through their own dialog, iOS and Safari on
Mac through the steps in `components/pwa/InstallInstructions.tsx`). None of
these need a service worker, and the last one served stale API data as "No
dogs available" (#159); the root layout still unregisters it for returning
visitors. Don't add one back for install. On iOS a Home Screen app has its own
storage, so favorites saved in Safari don't appear in the app; the steps say
so.

## Data

**The local dev database can lag production's schema.** Alembic only reads
`RAILWAY_DATABASE_URL`, which is production in `.env`, so never run it for a
local fix. On 2026-09-26 the local DB lacked `animals.breed_raw` and every new
dog's save failed locally. Compare `information_schema.columns` on both sides
and add what is missing by hand.

**Rows never self-correct on scrape.** `skip_existing_animals` drops existing
dogs before `save_animal`, and changed data is never re-profiled (only dogs
with no profile are picked up again, #622). A scraper fix
needs an explicit backfill. Query the full population, not just
`status = 'available'`, when sizing a defect.

**Backfills go through `management/backfill_commands.py`** (#556).
- `plan --org X` re-scrapes the rescue's live site with skipping off, saves
  nothing, and diffs what `update_animal` would write
  (`services.database_service.scraped_columns`) against production, read-only:
  per-field counts with examples, dogs new on the site, dogs available in
  production but gone from the site, and dogs whose profile text would change.
  Images are compared by source URL, since a dry run uploads nothing. Reads use
  `PROD_RO_DATABASE_URL` on the laptop and `POST /api/admin/query` in cloud
  sessions. Building the scraper touches no database (#569).
- SQL fixes are registered steps in `management/backfill_steps.py`: a
  read-only query plus a pure planner, planned from fresh rows at apply time,
  so they are idempotent. `clear-fabricated-ages` (formerly `age_commands.py`)
  is the first; it plans 0 rows since it ran.
- `apply --orgs a,b --steps x --confirm` writes to `RAILWAY_DATABASE_URL`: it
  runs `railway_scraper_cron.py --org X --force-rescrape` per rescue, then the
  steps for every rescue, then `generate-profiles --ids` for dogs whose profile text changed
  (only in the `--orgs` it re-scraped: a steps-only apply re-profiles nobody, so
  run `generate-profiles --ids` yourself when a step changes profile text),
  and prints a before/after table. Record that table here in the PR that ran it.
- `apply` runs the scrapers from the local checkout: run it from an
  up-to-date `main`, and don't switch branches until it exits.
- Epic #554 ran every backfill once, in #572 (below).

**No contact details in `properties`.** Rescues put volunteers' emails and phone
numbers in a dog's story. `utils/contact_details.py` replaces them with
`[contact removed]` in the validator, before the database and the profiling
queue get the dog. Rows from before are cleaned by the step `contact-details`,
which covers retired dogs too. `apply` purges nothing, so purge the changed
slugs with `invalidate_sync` afterwards. `plan` prints the contacts it removes:
put only its counts in a PR. The backups keep the old text until they expire.
Run on production on 2026-12-31 at 10:08 UTC with `--reprofile none`: 33 rows (18
Tierschutzverein, 9 MISIs, 6 Dogs Trust), 7 of them available; the 33 slugs were
purged. No AI profile contained a contact.

**The #860 MISIs sizes (2026-12-22, 17:50 UTC).** `apply --steps
misis-adult-size --reprofile none --confirm` from `main` at `6b4b7390`: 121
values on 41 dogs (38 sizes, now the adult's; Nova's age; two weights). A steps-only
apply purges nothing, so the 41 slugs' tags and paths were purged by hand with
`invalidate_sync`.

**The #838 names and breeds (2026-12-23, 13:34-13:42 UTC).** From the laptop,
on `main` at `6a9a5abc`; both dry runs matched what was written.
- `apply --orgs santerpawsbulgarianrescue --reprofile none --confirm`: 71 → 71
  available, no profile inputs changed. Ten names now follow the page's `<h1>`: six
  lost a number that came from the URL ("Sheba 2"), four took the rescue's own
  spelling ("Lilly Lulu" → "Lilly & Fleabag (Lulu)"). Slugs stayed. Ages moved with
  the calendar. The old names remain in `dog_profiler_data.name`, which no page shows.
- `breed_commands.py restandardize --apply`: four Tierschutzverein breeds (Pdenco,
  Mischhling, Malteser, Pyrenäenberghund). It purges nothing. It also wrote
  "Unknown" for "Gos d‘Atura" (Catalan Sheepdog), which the registry lacks;
  `apply --steps unknown-to-null` emptied that row again, and the command no
  longer writes "Unknown" (#917).
- A laptop run has no `REVALIDATION_TOKEN`, so its purge is skipped with only a
  warning: the 67 changed slugs were purged by hand with `invalidate_sync`.

**The epic #844 backfills (2026-12-23, 06:34-07:28 UTC).** From the laptop, on
`main` between `50aa28b5` and `06802a34`. MISIs `misis-adult-size` again (33 rows), then
`apply --orgs X --reprofile none --confirm` for the rescues whose scraper changed:

| rescue | available before → after | profile inputs changed |
| --- | --- | ---: |
| rean | 11 → 13 | 2 new |
| theunderdog | 21 → 22 | 8 |
| animalrescuebosnia | 56 → 56 | 12 |
| daisyfamilyrescue | 64 → 64 | 63 |
| tierschutzverein-europa | 393 → 398 | 27 |

- **Every available dog was then profiled again** with GPT-6 Luna and the
  prompts of #895 and #898 (`generate-profiles --force --confidence all`,
  one process per rescue): 1,522 of 1,531. The other
  nine have under 150 characters of source text (`MIN_SOURCE_TEXT_CHARS`): six
  have no profile, three keep their old one. Afterwards: 1,255 with a tagline, no
  stock phrase outside those three, one dog under the quality score of 65 that swipe
  needs. About half were written before #900 (taglines
  that speak for the dog), so 185 were done once more with it: taglines a
  model judged discouraging, and dogs whose muzzle wasn't mentioned.
- **Daisy's site refused the laptop's IP** after 63 page reads and a burst of
  photo downloads, five at a time. That run was stopped before it saved
  anything. Since #897 her photos are fetched one at a time, 150 a run at
  most, and a photo that can't be fetched never replaces a stored one. The
  second run, from another IP, had no failures: 150 photos fetched, 9 left. The cron
  skips complete dogs, so those 9 come only with another forced re-read.
- **The Railway tunnel drops when the laptop changes network.** A backfill that
  is still reading pages has saved nothing by then: stop it, close its
  `scrape_logs` row, reopen the tunnel and start again.

**The #572 backfill (2026-09-27, 12:5x-14:5x UTC, about 2 h).** All 11
rescues re-scraped with `--force-rescrape`, then all seven steps, then
re-profiling, from `main` at `ec47b9ab` with the cron service's env:

| rescue | available before → after | profile inputs changed |
| --- | --- | ---: |
| dogstrust | 479 → 426 | 260 |
| animalrescuebosnia | 68 → 68 | 0 |
| daisyfamilyrescue | 44 → 44 | 0 |
| misisrescue | 155 → 155 | 155 |
| pets-in-turkey | 33 → 33 | 33 |
| manytearsrescue | 105 → 89 | 37 |
| theunderdog | 32 → 31 | 32 |
| tierschutzverein-europa | 392 → 376 | 0 |
| santerpawsbulgarianrescue | 75 → 75 | 0 |
| rean | 11 → 11 | 0 |
| woof-project | 14 → 15 | 73 |

Steps: clear-fabricated-ages 0, restore-breed-raw 420, derive-birth-dates 329,
pets-in-turkey-listing-url 139, disabled-org-status-unknown 199,
one-description-key 1044, unknown-to-null 1298 rows. Re-profiling: 590 ids
queued, 487 profiled (487/487; the rest inactive or at Pets in Turkey, which
has no LLM profiles), 17 first attempts too short and fixed on retry, no
`TruncatedLLMResponseError`. Cost ≈ $4.15 (487 × $0.0085).
- "Before → after" counts drop for dogs no longer listed: they fade through
  `availability_confidence` as usual (Dogs Trust lists 363-391 a run).
- Child-issue checks after the run: Dogs Trust `breed_raw = standardized_breed`
  479 → 198 (#560); dogs listed over 6 months with `age_max_months <= 12`
  are real by their birth dates (5 Tierschutzverein, 1 Santer Paws; #561);
  MISIs nav-bullet dogs 0, stories over 200 chars 149, no age 7 (#562);
  Tierschutzverein German ages 3, all on dogs the site no longer lists and
  so not re-scraped, `size = 'Medium'` 75 → 204 (sizes now from shoulder
  height), 369 of 376 with a story (#563; the other 7 do have one, which
  #618 found and fixed);
  0 active dogs with a story only under an old key (#568).
- Pets in Turkey had no `description` then: its card's "Ready to fly /
  Currently in" line is where the dog is, not a story (#564). Since #800 the
  story comes from each dog's page and that line is `status_note`.
- Found after the run: `/breeds/with-images` grouped 52 dogs with no breed
  under a NULL `primary_breed` (a missing breed is NULL since #568), and the
  /breeds page's schema rejected the response (JAVASCRIPT-NEXTJS-88). Fixed
  in #572; every other breed grouping already skipped NULL.

**Tierschutzverein story backfill (2026-09-28, 20:58-21:19 UTC).** After #619
(the story is the post up to "Videos"), `backfill apply --orgs
tierschutzverein-europa --reprofile changed` from `main` at `648b1492` with the
cron service's env:

| rescue | available before → after | profile inputs changed |
| --- | --- | ---: |
| tierschutzverein-europa | 373 → 373 | 41 |

41/41 re-profiled: 7 dogs whose story was empty, 27 that gained the updates
above "Beschreibung", 6 that lost a trailing "Videos" line, and Olaf
(rewritten by the rescue). The re-scrape's own LLM phase also profiled Fay,
Fritz and Milo through the #622 backlog. Then `generate-profiles --ids
1151,6593` re-profiled MISIs' Sasha and Margo, grounded by their bullets
since #620. The detail phase took about 14 minutes at the rescue's rate
(plan: 7); `apply` shows no progress while the scraper runs, because the
subprocess's output is block-buffered to a file. Afterwards: 0 TSE dogs
without a story, 0 ending in "Videos".

**Re-slug of the "-unknown-" dogs (2026-09-29, 08:40 UTC, #634).** Before
#610 a missing breed was stored as "Unknown", so 207 dogs (73 active) had
slugs like `sunny-unknown-11687`. After #645 deployed (API and Vercel at
`6c45ddf8`), `backfill apply --steps reslug-unknown --reprofile none` from
`main`: **207 rows updated**. The new slug is
`generate_animal_slug(name, breed, standardized_breed, id)`, as for a new dog:
`sunny-11687`, `feliz-cane-corso-cross-1272`. Afterwards 0 slugs match
`-unknown-[0-9]+$`, an old URL answers 308 to the new one (the API 301s any
slug that ends in a known dog's id), and IndexNow took all 414 URLs.

A slug change needs this order, or old URLs keep serving 200 (or loop) for
up to 48 hours:
1. `backfill_commands.py plan --steps <step> --out plan.json` first: it
   holds every old and new slug (`was`/`now`). `apply` prints only a count,
   and afterwards the step selects nothing, so the old URLs are gone.
2. Deploy the redirect code, then apply outside the cron window. Until the
   apply, a request to a *new* slug gets the API's 301 back to the old one,
   and ISR caches that redirect, so step 3 must purge the new slugs too.
3. Purge the old and new slugs' tags and `/dogs/<slug>` paths, plus
   `animals`: a loop over `invalidate_sync` under
   `railway run --service thriving-appreciation` with logging at INFO. It
   never raises: check for the "cache invalidated" lines. Then verify as the ISR purge
   rule above says (stale-while-revalidate serves one old response).

**Tierschutzverein text and size backfill (2026-09-29, 09:40-10:13 UTC,
#631).** After #646 and #655 (a story keeps the page's own spacing, sizes on the
40/60 cm scale shared with Daisy, a growing puppy marked `size_pending`),
`backfill apply --orgs tierschutzverein-europa --reprofile changed --confirm`
from `main` at `85b7d41f` with the cron service's env
(`LLM_DEFAULT_MODEL=google/gemini-3.8-flash`):

| rescue | available before → after | profile inputs changed |
| --- | --- | ---: |
| tierschutzverein-europa | 373 → 372 | 146 |

146/146 re-profiled (a few first attempts failed validation or hit an
upstream 502 and passed on retry); the plan, an hour earlier, had shown 145
stories, 42 sizes (23 Large → Medium, 19 Medium → Small) and 30 `size_pending`.
Pardo, gone from the site, was retired; Milena (11333) was also missing from
this run's listing (371 found) and is still available at medium confidence, so
the next run may retire her. Afterwards: 27 Small, 206 Medium, 92 Large, 47
without a size (30 pending), 0 unprofiled. Of the 22 stories that still match
`[a-zäöüß][.!?][A-ZÄÖÜ]`, 19 are "z.B." or "e.V." and 3 are glued in the
rescue's own HTML (684 "an.Andreu", 724 "lernen.Was", 997 "Mensch.Hunde"): a
count above 22 would be new. The re-scrape took about 20 minutes at the
rescue's rate (09:40-10:00), and profiling ran 10:09-10:13.

**Breed registry is data.** Breeds and aliases live in
`utils/breed_registry.yaml`. `primary_breed` is the grouping key and omits the
cross (it's the `/breeds/[slug]` key); `standardized_breed` is the display
label and keeps it. `formatBreed` must show `standardized_breed`.
`breed_type` is only `purebred | crossbreed | mixed | unknown`. Breed changes
recompute on the next scrape, so no backfill; run `breed_commands.py
reconcile` against production text before trusting a resolver change.

**Hunderettung Europa quirks** (WordPress, added 2026-10-01, #688).
- The site ignores `orderby` on `/wp-json/wp/v2/categories` (`id`, `slug`
  and `count` all came back in the same unsorted order, probably a
  term-ordering plugin), so pages of the category list overlap and skip
  entries. The first production scrape (2026-10-01 10:52 UTC) failed on it
  with "No category 'hundekategorien'" and saved nothing; the scraper now
  looks categories up by slug in one request (#699). Posts do honour
  `orderby=id`.
- `categories=83,85` misses dogs filed only under a federal state; the
  scraper uses `categories[include_children]=true`.
- **Its firewall bans an IP that fetches too many photos.** The second
  first-scrape (11:06-11:32 UTC, scrape log 2328: 150 dogs added, 149
  profiled, every hero on R2) then fetched ~900 gallery photos five at a
  time with no pacing, as every rescue's galleries are. From 11:09 the site
  stopped answering the laptop (371 gallery photos failed; 116 dogs kept
  only their hero) while it still worked for visitors on a phone. Since
  #700 the rescue sets `pace_photo_downloads: true`: new photos come
  one at a time on the scraper's request clock, at most 150 a run, every
  hero first (since #894 main photos too, with their own 150), stopping after 3 failures in a row; the rest fill in over
  later runs. Run nothing against the site from a banned machine; the cron
  runs from Railway's IPs.
- Pages keep the editors' template in Elementor containers hidden on all
  devices, a few on desktop only; stock photos live under
  `/wp-content/uploads/2023/11/template-*`.
- About a quarter of the stories are only the rescue's template (new
  arrivals, litters). Their profiles are short, and their energy and
  experience are scored low, so the dog page leaves them out (#696), and
  so do the energy and first-time-friendly filters and their counts.
- Profiles leave out where the dog is, its age in numbers and how long it
  has waited (the prompt says why): they are written once and the dogs move.
- Gnadenplatz dogs are seniors up for adoption with a waived fee; the prompt
  keeps the fee and vet costs out.

**Dogs Trust quirks.**
- `_extract_description` uses `h2.find_next("p")`, which walks past the
  section: 385 of 512 dogs got "Everything you need to know about <breed>"
  (2026-08-20), which then poisons their AI profile. Fixing it needs a
  re-profile, not just a re-scrape.
- Compatibility comes from the "May live with" chips since #516: a chip is
  yes, no chip means the rescue didn't say (key left out, not "no").
  Children: preschool is any age (`true`), primary "Yes (5+)", secondary
  "Yes (11+)". The prompt (1.1.0) maps "Yes (5+)"/"Yes (11+)" to
  `older_children`. A page without the card is silent (102 dogs). Each run
  records `detail_pages` and `may_live_with_cards` in
  `scrape_logs.detailed_metrics`, and alerts in Sentry when the share falls
  below half its average over the last 9 successful runs (#628). It needs at
  least 5 detail pages and 3 runs with history. About 9 in 10 new dogs have
  the card (2026-09), so a renamed label drops it to 0.
- The dog page's compatibility answer is the AI profile's, and the rescue's
  "May live with" answer fills in when the AI says "unknown", has none, or
  scored its own answer 0.5 or less (`companionAnswer`, #629, #517). The
  "Good with" filters and their counts use the same rule in SQL
  (`companion_answer` in `api/services/animal_service.py`, #658), and the
  children filter takes the rescue's "Yes (N+)" as it takes `older_children`.

**Woof Project rebuilt its site on Astro in early December 2026** (#807).
The old WordPress parsers found 0 dogs from the 3 Dec run until the rewrite,
and the zero-result guard kept the 14 listed dogs meanwhile. The listing is
now one page of `article.acard` cards with no archive; a "Reserved" or
"Adopted" badge marks an unavailable dog. Dog URLs kept their slugs, so the
`wp-{slug}` ids carried over. Every dog page says it travels to Belgium, the
Netherlands, Luxembourg, Germany or the UK, so `ships_to` is just those five.
Dogs scraped before the rewrite keep their WordPress-era photos and story
until a forced run (`railway_scraper_cron.py --org woof-project
--force-rescrape`), because `skip_existing_animals` skips known ids. Photos on
`media.woofproject.eu` put a 768px resize in `src`; the scraper takes the
widest `srcset` entry.

**Many Tears' `dogs_found` swings with churn, not lost pages.** On 2026-09-26
the listing was 7 pages of 12 (79 dogs, that day's count), and pages 1 and 7
both linked every page, so no sliding window hides pages.

**REAN ids are `rean-{page}-{name}`** since #435 (the shared GoDaddy page has
no per-dog id); 39 rows were re-keyed on 2026-09-23. Any future id-scheme
change needs the same re-key before the next cron. REAN ages come from the
title first because GoDaddy leaks a neighbour's sentence into a block, and count
from the entry's "(Updated 1.4.26)" (#861).

**Pets in Turkey ids are `pit-{page slug}`** since #747. The site left Wix in
late October 2026 (the scraper found 0 dogs from 2026-10-29); every dog now
has its own page, `/dogs/<slug>`, which is also its `adoption_url`, and a
second dog with a taken name gets `-2` (`/dogs/mona-2`). Rows from the Wix era
(#564: `pit-{wix media id}` of the card photo) were re-keyed by name with
`management/pets_in_turkey_rekey.py` (deleted in #847, see git history), which also sets the per-dog link,
because a save never rewrites `adoption_url`. The photo is
`/photos/<n>/large.webp`; any unknown name under `/photos/` answers 200 with
a fallback image, so a 200 there proves nothing. Since #800 the scraper reads
each dog's page too (one fetch per dog, ~30, every run): the story
(`.prose`) is `properties.description`, and the facts the card lacks go to
`status_note` (e.g. "Ready to fly in January 2027"), `height`, `neutered`
("Yes"/"Soon") and `good_to_know`. Some dogs have no story yet; those under
150 characters aren't profiled.
Since #801 the page's carousel (`.carousel-slide img`, 1-9 photos a dog) is
`image_urls`, its first photo the hero (the same one the card shows).

**Santer Paws and Animal Rescue Bosnia ids are WordPress post ids** since
#570: `spbr-{post id}` and `arb-{page id}`. Names and slugs change and repeat;
post ids don't. Listing pages show only links, so each run asks the site's
REST API for the listed slugs (`/wp-json/wp/v2/dog`, `/wp-json/wp/v2/pages`,
50 slugs a request). A listed link the answer lacks (a renamed page WordPress
redirects) is resolved from its page's `<body class>` (`postid-N`,
`page-id-N`); only a link with no page behind it is skipped, with a warning
and no failure count: a 404, or a file. Bosnia's listing links to a few dead
pages (Lexis, Avelina on 2026-09-27), and on 2026-10-01 its "More Info" for
Lucky linked `/lucky/` while the page is `/lucky-8/`. A 2024 photo held the
slug, so WordPress sent the link to `lucky.jpg`, which failed the whole run
until #707 (Lucky stays off the site until the rescue fixes the link). A
failed REST request fails the listing (ListingIncompleteError).
Rows were re-keyed with `management/wordpress_rekey.py` (deleted in #847; path first, then a
unique slug, since Santer Paws moved its pages from `/adoption/` to `/dog/`),
which also rewrites `adoption_url`: updates never refresh it.

**daisyfamilyrescue `age_text`** once held gender text and future dates.
`age_backfill.py` deliberately doesn't clear these, and a test pins that, so
the scraper bug stays visible. Scraper and parser fixed in #433.

**Disabling a rescue retires its dogs** (#630). Every `config_commands.py
sync` of a disabled org sets its dogs to `active = false` and `status =
'unknown'` (keeping `reserved`/`adopted`), as stale detection would, and logs
the count. Nothing scrapes a disabled rescue, so nothing else would. It is
idempotent, so a retire that failed is redone by the next sync.

**Name and location backfills (#505, #702).** Most rescues skip dogs they
already have, so name cleaning, `display_location` and `location_country`
reach stored rows only through a backfill. Both are dry runs unless given
`--apply`, cover active dogs only, and merge just the keys they set into
`properties`. Both ran on production on 2026-09-26 (930 of 1,411 available
dogs got a `display_location`). The location one also prints the dogs per
country, and must rerun when a rescue's `service_regions` or country changes.
Rerun after a cleaner change, outside the cron window (Mon/Thu/Sat 3pm UTC):
```bash
export $(grep -E '^RAILWAY_DATABASE_URL=' .env | xargs)
railway run --service thriving-appreciation -- env RAILWAY_DATABASE_URL="$RAILWAY_DATABASE_URL" TZ=UTC \
  uv run python management/name_commands.py clean-names --apply
railway run --service thriving-appreciation -- env RAILWAY_DATABASE_URL="$RAILWAY_DATABASE_URL" TZ=UTC \
  uv run python management/location_commands.py display-locations --apply
```
The commands load `.env` themselves (through `config.py`), so `unset
RAILWAY_DATABASE_URL` in the shell does not keep them off production. To aim
one at the local database, pass the variable empty:
`RAILWAY_DATABASE_URL= uv run python management/location_commands.py ...`,
and check the `target:` line of a dry run first.
Known gaps: Pets in Turkey writes "Currently in Amsterdam" in free text
(not parsed), and Tierschutzverein's "bald in Leipzig" (soon in Leipzig)
shows as "Leipzig" with "(ab 12.9.26)" dates dropped.

**Quality scores.** Profiles before #320 carry a hardcoded `quality_score` of
80. `llm_commands backfill-quality-scores` rescores them without LLM calls,
but moves ~1.3% of dogs below `MIN_SWIPE_QUALITY_SCORE = 70`, out of the
swipe stack. That's a product decision: confirm before running it. It had not
been run as of 2026-08-19.

## LLM profiling

Model and cost details are in AGENTS.md. Operational points:

- Run backfills **per organization** (the Railway proxy drops a long-lived
  connection) with `--confidence all` (the default `high` silently skips
  others):
  ```bash
  export $(grep -E '^RAILWAY_DATABASE_URL=' .env | xargs)
  railway run --service thriving-appreciation -- \
    env DATABASE_URL="$RAILWAY_DATABASE_URL" TZ=UTC \
    uv run python management/llm_commands.py generate-profiles \
      --organization <ID> --confidence all --batch-size 5
  ```
  `railway run` supplies `REVALIDATION_TOKEN` for the ISR purge; the
  `DATABASE_URL` override is needed because the service's own value is
  Railway-internal.
- `generate-profiles --ids 12,34` re-profiles named dogs (implies `--force`
  and `--confidence all`). It still selects only available dogs at
  LLM-enabled rescues, and prints any id it skipped.
- Not profilable by design: Furry Rescue Italy (`enabled: false`); the command
  prints `Total: 0/0` without saying why.
- About 8% of first attempts get an upstream 429 that OpenRouter returns as
  HTTP 200 with `finish_reason: "error"`, now raised as `UpstreamLLMError`
  (#434).
- If OpenRouter spend alerts fire, check the pinned model first. A full
  re-profile of all dogs is a real cost; normal runs only profile new dogs.
- **Confidence scores are the model's or none.** A score of 0.5 or less hides
  the answer on the dog page and in the filters, so nothing may invent one. A
  score the model didn't send stays missing (the answer shows, logged as
  "Model sent no confidence score"), and a null score is dropped. A field
  the normalizer fills in itself, because the model left it out or sent
  null, "" or "unknown" (energy "medium"), is scored 0.1 so it's hidden.
  Until 2026-10 the profiler filled missing scores with 0.5 and the
  normalizer stamped 0.2 on every profile without scores.

## Catalog scroll (back and forward)

- **The catalog returns to a dog, not a pixel offset** (#684). `CatalogDogGrid`
  saves the index of the dog in the middle of the screen in `history.state`
  (`catalogDog`) and centres it with `scrollToIndex` on Back. Far down the
  list, rows above the screen are only estimated (360px), so a saved
  `scrollY` lands on other dogs. Near the top, `useScrollRestoration`'s
  `catalogScroll` is used, since it's exact there.
- **`useWindowVirtualizer` scrolls the window to `initialOffset` when it
  starts** (default: `window.scrollY` at creation). After a client
  navigation that's the last page's position, so the grid passes 0 then.
- **On a client navigation, Next.js updates the URL and `history.state` only
  after the new page renders.** During that render they still belong to the
  last page; trust them only when `location.pathname` matches `usePathname()`.
  On Back/Forward the browser has switched both before React renders.
- **Checking this in a dev server:** Turbopack dev chunk names aren't
  content-hashed, and Chrome kept running old chunks even after
  cache-bypassing reloads. Open a fresh isolated browser context per check.

## Frontend tests

- **Never `delete window.location`** or redefine it: jsdom 26 makes it
  non-configurable and the whole test file dies. Let the component assign
  `href` (jsdom logs "Not implemented: navigation"), or use
  `history.pushState`.
- **A "cancelled" Frontend Tests job at the timeout ceiling** is a per-test
  timeout stampede, not flaky infra: nwsapi 2.2.25-2.2.27 hangs Radix Select
  tests. `nwsapi` is pinned to 2.2.24 in pnpm overrides until a fixed release
  ships (dperini/nwsapi#214).
- **`next dev` side effects.** `agentRules: false` in `next.config.js` stops
  it generating `frontend/AGENTS.md` / `CLAUDE.md`; never commit them if they
  reappear. `pnpm dev` pins `NODE_ENV=development` because any other value
  makes it add `.next/dev/dev/types` to `tsconfig.json`. Stage files by name,
  never `git add -A`, after running it.
- **Virtualizer tests need a laid-out page.** jsdom reports
  `documentElement.scrollHeight` as 0 (every scroll target clamps to 0) and
  every row's `offsetHeight` as 0, which virtual-core measures rows with.
  `CatalogDogGrid.test.tsx` sets both.

## Rescue candidates

Checked on 2026-10-01 when Hunderettung Europa was chosen from 14 European
candidates (UK-only rescues excluded, current rescues skipped). For the next
rescue, start here; how to check one is in
`docs/technical/scraper-architecture.md`, "Adding a New Rescue".

| Rescue | Dogs | Adopts to | Notes |
|---|---|---|---|
| ROLDA (sponsoradog.rolda.org) | 59 free + 89 reserved | SE, CH, NO, DE, UK | Best structured data (WordPress ACF JSON, English) |
| Scooby Medina (uonline.it/scooby) | 83 | Europe via partner groups | Structured compatibility ratings; no per-dog URL found |
| Animal Care Austria | ~350 | AT (handover at the Hungarian border) | Thin profiles |
| Hope for Dogs Europe | ~126 | NL, BE, DE, AT | Thin profiles |
| Fundación Benjamín Mehnert | 73 | Spain/Europe | Spanish-only stories |
| Every Dog Matters EU | ~50 | DE, BE, FR | Small |

Rejected: SOS Dogs Romania (`crawl-delay: 60`), Sochi Dogs (dogs mixed into
Squarespace blog posts), Takis Shelter (in-person only), Tierhilfe
Hoffnung/Smeura (rehomes only via partners), DASH (8 dogs), Save a Dog
Romania (29).

Hunderettung Europa's `ships_to` is only the countries it names (DE, CH, NL,
BE, LU); add Austria, France, Denmark, Poland or Czechia only if it confirms.

## Tools and accounts

- **Sentry**: org `sampo-cr` on the EU region (`https://de.sentry.io`; pass
  `regionUrl` explicitly). This repo's projects are `python-fastapi` and
  `javascript-nextjs`; the other two projects belong to unrelated apps.
- **PostHog**: EU, project 283494. Event reference in
  `docs/features/product-analytics.md`; funnel comparison with
  `scripts/posthog-funnel.sh`, which needs `POSTHOG_PERSONAL_API_KEY` on the
  laptop (cloud sessions get it from the proxy). Without it, use the PostHog
  MCP after switching to org rescuedogs.me, project 283494. It sees far fewer
  people than "20+ daily users" (4-7 a day in late September 2026), so read
  funnels as anecdote until traffic grows.
- **chrome-devtools MCP**: under touch emulation, `click` doesn't open the
  mobile filter drawer; a JS `.click()` does. The drawer works.
- **Checking layouts**: `node scripts/visual-check.cjs <paths>` screenshots
  390/820/1180/1440px in light and dark and reports overflow and console
  errors. `BASE_URL=https://www.rescuedogs.me` audits production. Vercel
  previews are behind a login, so to check a branch against real data, build
  with `NEXT_PUBLIC_API_URL` pointing at a local proxy to api.rescuedogs.me
  that adds CORS headers (the API allows only localhost:3000), and serve it
  on 127.0.0.1 and a free port. Off Vercel, `/_vercel/insights` 404s show as
  console errors; ignore them.
- **Postgres MCP is production.** Its findings are production facts; say so
  when reporting. It runs as the read-only `claude_ro` role: directly via
  `PROD_RO_DATABASE_URL` on the laptop (only while the Railway tunnel is
  open, see "The production database is private"), via
  `POST /api/admin/query` in cloud sessions (see
  `scripts/sql/create_claude_ro.sql`). A read-only *session* is
  not a guard (a query can switch it back to read-write); the role's grants
  are, and the endpoint refuses any role that could write.
