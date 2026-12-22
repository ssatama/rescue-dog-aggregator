# Scrapers

One folder per rescue, on top of `base_scraper.py`. A scraper reads the site and
returns dogs; the base class standardizes, saves, uploads photos, retires dogs
that are gone and has new ones profiled.

- How it all works: `docs/technical/scraper-architecture.md`
- A new rescue, from the first look at its site to going live: "Adding a New
  Rescue" in the same file
- The YAML each scraper reads: `configs/README.md`
- Which rescues are active, and how each is read: the table in `README.md`

```bash
uv run python management/config_commands.py list                    # every rescue
uv run python management/config_commands.py show rean               # one rescue
uv run python management/config_commands.py run rean                # scrape into the database in .env
uv run python management/backfill_commands.py plan --org rean       # maintainers: what a scrape would change on production, read-only
```
