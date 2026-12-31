#!/bin/bash
# Railway startup script - routes to correct service based on SERVICE_TYPE
#
# --no-sync: the build already installed everything. Without it, uv downloads
# the dev packages from PyPI at every start, and a PyPI outage stops the app.

if [ "$SERVICE_TYPE" = "cron" ]; then
    echo "Starting scraper cron service..."
    exec uv run --no-sync python management/railway_scraper_cron.py
else
    echo "Starting API service..."
    # --no-access-log: its lines pair the client's IP with the query string, so
    # with what they searched for, which the MCP server's privacy policy says is
    # not stored. Railway's own HTTP logs have the path, status and timing.
    exec uv run --no-sync uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080} --forwarded-allow-ips='*' --no-access-log
fi
