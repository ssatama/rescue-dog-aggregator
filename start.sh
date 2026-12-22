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
    exec uv run --no-sync uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080} --forwarded-allow-ips='*'
fi
