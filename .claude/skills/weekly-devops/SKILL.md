---
name: weekly-devops
description: Weekly DevOps run - baseline health checks, Sentry triage, security alerts, Dependabot merges with a merge gate and post-merge production verification. Use only when the user invokes /weekly-devops.
disable-model-invocation: true
---

# Weekly DevOps Run

Follow AGENTS.md (branches, conventional commits, pre-commit checks). Every merge to main deploys to production on Vercel and Railway.

Work marked **monthly** is for the first run of a month: before this run, `~/Backups/rescuedogs` holds no dump dated this month. Everything else, security updates included, is weekly.

1. **Baseline**: on an up-to-date main, run ruff check/format, `uv run pytest -m "not browser"`, and in frontend/ run tsc, lint and jest. Check https://api.rescuedogs.me/health, and 5 random dog pages for real content. Check the last 3 scraper cron runs on the Railway service `thriving-appreciation`.
   - **Dogs found per rescue**: run this through the Postgres MCP (it needs the tunnel from step 9). Don't judge by active dog counts: when a scraper finds nothing, the partial-scrape guard keeps the old dogs, so the count looks normal.

     ```sql
     WITH runs AS (
       SELECT o.id, o.config_id, s.dogs_found, s.status, s.started_at,
              row_number() OVER (PARTITION BY o.id ORDER BY s.started_at DESC) AS n
       FROM organizations o
       LEFT JOIN scrape_logs s ON s.organization_id = o.id
            AND s.started_at > now() - interval '90 days'
       WHERE o.active
     )
     SELECT config_id,
            string_agg(coalesce(dogs_found::text, '-') || ' ' || coalesce(status, 'no run'), ', ' ORDER BY n)
              FILTER (WHERE n <= 3) AS last_3_newest_first,
            max(started_at)::text AS last_run_utc,
            round(avg(dogs_found) FILTER (WHERE n BETWEEN 4 AND 12 AND dogs_found > 0)) AS usual,
            (SELECT count(*) FROM animals a WHERE a.organization_id = runs.id AND a.active
               AND a.status = 'available' AND a.dog_profiler_data IS NULL) AS without_ai_profile
     FROM runs GROUP BY id, config_id ORDER BY config_id;
     ```

     Flag a rescue when any of the 3 runs found 0 dogs, is not `success`, or is under 75% of `usual`, when it has fewer than 3 runs, and when `last_run_utc` is older than the latest cron run. Then count the dogs on the rescue's own site: a real drop is fine, a broken scraper gets an issue and a fix PR. A few dogs `without_ai_profile` are normal: they are new, or their text is too thin. Look into it when the number keeps growing from week to week.
   - **Browserless sleeps between runs** (#771). Each of those runs should log `Browserless ready after N attempt(s)` near the start. `rejected the token` means a stale `BROWSERLESS_WS_ENDPOINT`. A Browserless connect failure on a later org means it fell asleep mid-run (the longest gap between browser orgs was ~5 of the 10 idle minutes). To confirm it sleeps, read its deploy logs between runs: each run should end with `Stopping Container` a few minutes after the last scrape, and nothing should log until the next run. Don't judge by `get-service-metrics`: across sleep gaps it repeats the last awake value as `current` and its 168h/20h averages contradict each other; only a window that lies wholly between runs (e.g. the last 12h on a Monday morning) shows a clean 0.
2. **Sentry** (org sampo-cr, EU region, projects python-fastapi and javascript-nextjs): issues new or regressed in the last 7 days. For each actionable one, open a GitHub issue and a fix PR (failing test first).
   - Also list the 10 unresolved issues with the most events in the last 7 days, however old they are. An ongoing problem on an old issue is neither new nor regressed. Skip one only if an open GitHub issue already covers it.
   - Read the events, not just the title. Since #855 each scraper problem has one issue per rescue; older ones mix rescues. Check archived scraper issues for recent events too.
3. **Search visibility (Bing), monthly**: query the Bing Webmaster API, `https://ssl.bing.com/webmaster/api.svc/json/<Method>?siteUrl=https%3A%2F%2Frescuedogs.me%2F&apikey=$BING_WEBMASTER_API_KEY` (key from `.env`, never print it; the site is registered as the apex, not www). Report:
   - `GetFeeds`: `sitemap_index.xml` status is Success and was crawled within the last week.
   - `GetCrawlStats` and `GetCrawlIssues`: pages in index, plus any rise in 4xx/5xx, robots-blocked or soft-404 URLs. Spot-check a few flagged URLs with curl; a real page returning 404, or a dead one returning 200, is a bug.
   - `GetRankAndTrafficStats`: Bing clicks and impressions, the last 4 weeks vs the 4 before.
   - `GetQueryStats`: top queries by impressions, and anything new or dropping.

   Open a GitHub issue for anything actionable. Don't submit URLs or sitemaps without asking.
4. **Vercel usage**: rescuedogs.me and Berlin Sun Seeker share one Vercel account, on Hobby since 22 Dec 2026. Going over a limit can pause both sites or block deploys. Run `uv run python scripts/vercel_hobby_usage.py`: it exits 1 when a metric is projected above 60% of a limit, or its 30-day total is above 90%. Active CPU is the tight one: after a flag, look at the last few days (`vercel --scope sampos-projects-3759789d billing usage --since 14d --breakdown daily --json`), because a few busy days inflate the projection. Open an issue if those days alone project above 85% or the 30-day total is above 90%, unless an open issue covers it. Monthly, ask the user to look at Usage in the Vercel dashboard for ISR writes (limit 200K) and Deployment Storage (10 GB): the CLI leaves both out, and too much storage blocks deploys. The 30-day column still carries usage from before a fix; judge a fix by the 7-day one. Per-route metrics (`vercel metrics`) need a paid plan.
5. **Security**: check `gh api repos/ssatama/rescue-dog-aggregator/dependabot/alerts?state=open`, `pnpm audit` and `uv export --frozen --no-emit-project -q > "$tmp" && uvx pip-audit -r "$tmp" --no-deps --disable-pip` (bare `uvx pip-audit` checks only itself). Open a fix PR for anything not covered by an open Dependabot PR.
6. **Dependabot**: every week, merge security PRs, and any version PR that fixes an open advisory, once CI is green. Monthly, when the version updates open, merge the minor/patch PRs one at a time once CI is green (fix CI on the branch if needed). Combine frontend changes into one merge per run: each frontend deploy starts the ISR cache cold, which costs a large share of the Hobby write limit. Do the migration work for majors.
7. **Merge gate** for my fix PRs and majors: CI green, a clean /code-review in a fresh subagent (max 2 rounds), about 150 lines or less excluding tests and lockfiles, nothing touching migrations/, .railway/, .github/, configs/*.yaml or vercel.json, and a regression test. If it fails, label the PR `needs-human`.
8. **After each merge**: wait for the checks on main (`gh run list --branch main`) and the deploy, then re-run the step-1 site checks. The `Tests` run must pass: Railway deploys without waiting for it, so if it fails, fix or revert before the next cron run.
   - **Vercel deploy status:** use the Vercel MCP first: `list_deployments` with `projectId: prj_mahHvwW7dv0mWDMh0OkTKW8zY3kG` and `target: production`. Omit `teamId`, because the MCP returns `[]` with it. If the MCP fails or returns nothing, use the CLI: `vercel ls rescue-dog-aggregator --prod` and `vercel inspect <deployment-url>`. Always name the project: `frontend/` isn't linked, so a bare `vercel ls` shows another project.
   - Several merges in a row queue their deploys and cancel the superseded ones; wait for the newest READY deploy.
   - **Railway:** check with `railway deployment list --service rescue-dog-aggregator`. A brief HTTP 502 right after deploy means the API container is mid-swap; retry before concluding. If anything regressed, revert immediately and stop merging.
9. **Database backup** (laptop only): Railway makes no backups on this plan, so these dumps are the only ones. Do it before any merge that touches `migrations/`, otherwise at any point in the run. Send the tunnel's output to a file and never print it: it contains the database password.

   ```bash
   # In the background. Note the process id and the log path
   railway connect Postgres --tunnel-only --port 54329 > "$log" 2>&1

   # Once `nc -z localhost 54329` succeeds
   mkdir -p ~/Backups/rescuedogs && f=~/Backups/rescuedogs/$(date +%F).dump
   PG=/opt/homebrew/opt/postgresql@17/bin
   $PG/pg_dump -h localhost -p 54329 -U postgres -d railway -Fc -f "$f.partial" \
     && $PG/pg_restore -f /dev/null "$f.partial" \
     && mv "$f.partial" "$f" && ls -l ~/Backups/rescuedogs   # about 15 MB on 2026-12-22
   ```

   `pg_restore -f /dev/null` reads the whole file; listing its contents isn't enough, because a cut-off dump still lists every table. If a step fails, delete the `.partial` file and try again. Keep the newest 8 `.dump` files in that folder and delete older ones.

   If you started the tunnel (in step 1 or here), close it at the end of the run and delete its log. Stopping `railway` leaves its `ssh` process holding the port, so run `kill $(lsof -tnP -iTCP:54329 -sTCP:LISTEN)` and check that `nc -z localhost 54329` fails. If the port was already open before the run, use it and leave it open.
10. **Summary**: short list of merged, reverted, needs-human, and anything odd, any rescue flagged in step 1, the backup's size, plus the Vercel usage table and, in the monthly run, the Bing numbers (index size, clicks/impressions, crawl issues).
