#!/usr/bin/env python
"""Railway cron job entrypoint for running all scrapers.

This script is designed to run as a Railway cron job on Mon/Thu/Sat at 3pm UTC.
It initializes Sentry, runs all enabled scrapers, and outputs a JSON summary.

Usage:
    python management/railway_scraper_cron.py           # Run all enabled scrapers
    python management/railway_scraper_cron.py --org=misisrescue  # Run single org
    python management/railway_scraper_cron.py --dry-run # Show what would run

Environment Variables Required:
    DATABASE_URL or RAILWAY_DATABASE_URL: PostgreSQL connection string
    SENTRY_DSN_BACKEND: Sentry DSN for error tracking (optional in non-prod)
    ENVIRONMENT: production/development (default: production)
    OPENROUTER_API_KEY: For LLM enrichment
    R2_*: For image uploads to Cloudflare R2
"""

import nest_asyncio

nest_asyncio.apply()

import argparse  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
from datetime import UTC, datetime  # noqa: E402

import sentry_sdk  # noqa: E402

# The root must come first: `management/services/` would otherwise shadow the
# project's `services/`, and an editable install already has the root on
# sys.path, just after `management/` (see llm_commands.py)
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if sys.path[0] != project_root:
    sys.path.insert(0, project_root)

from config import enable_world_class_scraper_logging, get_database_config  # noqa: E402
from management.breed_commands import fetch_breed_rows  # noqa: E402
from management.breed_reconciliation import reconcile  # noqa: E402
from management.image_cleanup import clean_up_images  # noqa: E402
from scrapers.sentry_integration import add_scrape_breadcrumb, init_scraper_sentry  # noqa: E402
from services.playwright_browser_service import PlaywrightBrowserService  # noqa: E402
from utils.birth_dates import REFRESH_AGES_SQL  # noqa: E402
from utils.db_connection import (  # noqa: E402
    execute_command,
    get_db_connection,
    get_db_cursor,
)
from utils.secure_config_scraper_runner import (  # noqa: E402
    BatchRunResult,
    ScraperRunResult,
    SecureConfigScraperRunner,
)


def _log_handlers() -> list[logging.Handler]:
    """INFO and below to stdout, WARNING and up to stderr.

    Railway tags every stderr line as severity "error", so a single stderr
    handler made the whole cron log look like errors and hid the real ones.
    """
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.addFilter(lambda record: record.levelno < logging.WARNING)
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.WARNING)
    for handler in (stdout_handler, stderr_handler):
        handler.setFormatter(formatter)
    return [stdout_handler, stderr_handler]


# Configure root logger directly (basicConfig doesn't work if called after config.py import)
root_logger = logging.getLogger()
root_logger.handlers.clear()
for handler in _log_handlers():
    root_logger.addHandler(handler)
root_logger.setLevel(logging.INFO)

logger = logging.getLogger(__name__)

shutdown_requested = False

# One organization's scrape may take this long before it is killed. A hung
# scraper otherwise holds the cron forever, and Railway skips every later
# scheduled run while an execution is still active (2026-09-26: MISIs hung on
# a Browserless session that had timed out, #579). The longest real run in the
# month before was 1127s.
ORG_TIMEOUT_SECONDS = int(os.getenv("CRON_ORG_TIMEOUT_SECONDS", "2700"))


def handle_shutdown(signum, frame):
    """Handle SIGTERM/SIGINT for graceful shutdown."""
    global shutdown_requested
    signal_name = signal.Signals(signum).name
    logger.warning(f"Received {signal_name}, requesting graceful shutdown...")
    shutdown_requested = True


def validate_environment() -> bool:
    """Validate required environment variables are set."""
    db_config = get_database_config()

    if not db_config.get("host") or not db_config.get("database"):
        logger.error("Database configuration missing. Set DATABASE_URL or RAILWAY_DATABASE_URL.")
        return False

    logger.info(f"Database: {db_config['user']}@{db_config['host']}/{db_config['database']}")
    return True


def run_single_scraper(runner: SecureConfigScraperRunner, config_id: str) -> dict:
    """Run a single scraper and return result as dict."""
    logger.info(f"Running single scraper: {config_id}")
    add_scrape_breadcrumb(f"Starting scraper: {config_id}", category="cron")

    result = runner.run_scraper(config_id)

    return {
        "config_id": result.config_id,
        "success": result.success,
        "organization": result.organization,
        "animals_found": result.animals_found,
        "error": result.error,
        "status": result.status,
    }


def report_breed_reconciliation() -> dict:
    """Summarise breed text the registry could not place.

    The scrape is when new organisation text arrives, so it is the moment worth
    checking. A reporting problem must never fail a scrape that otherwise
    succeeded, so every error is captured rather than raised.
    """
    try:
        report = reconcile(fetch_breed_rows(available_only=True))
    except Exception as exc:
        return {"error": str(exc)}

    return {
        "unmatched_rows": report.unmatched_rows,
        "provisional_values": len(report.provisional),
        "top_unmatched": [[text, count] for text, count in report.unmatched[:5]],
    }


def refresh_ages() -> dict:
    """Bring every dog's age_min_months/age_max_months up to today from its birth range (#561).

    Runs after the batch, so ages move on even for dogs no scrape touches.
    A failure never fails a batch that scraped fine, but goes to Sentry:
    otherwise ages would silently freeze again.
    """
    try:
        with get_db_cursor() as cursor:
            cursor.execute(REFRESH_AGES_SQL)
            updated = cursor.rowcount
            cursor.connection.commit()
    except Exception as exc:
        sentry_sdk.capture_message(f"Age refresh failed: {exc}", level="warning")
        return {"error": str(exc)}
    return {"rows_updated": updated}


def clean_up_photos() -> dict:
    """Delete photos nothing shows from R2, after the batch.

    Only on Railway production: a laptop's .env pairs the production bucket
    with a local database, to which almost every photo looks unused. A failure
    never fails a batch that scraped fine, but goes to Sentry.
    """
    if os.getenv("RAILWAY_ENVIRONMENT_NAME") != "production":
        return {"skipped": "not on Railway production"}
    try:
        with get_db_connection() as conn:
            return clean_up_images(conn, delete=True)
    except Exception as exc:
        sentry_sdk.capture_message(f"Photo cleanup failed: {exc}", level="warning")
        return {"error": str(exc)}


def _child_command(config_id: str, result_path: str) -> list[str]:
    return [sys.executable, os.path.abspath(__file__), "--org", config_id, "--result-file", result_path]


def report_dead_scraper(config_id: str, started_at: datetime, reason: str) -> ScraperRunResult:
    """A child that timed out or died can't report itself: tell Sentry and close its 'running' log row."""
    message = f"Scraper {config_id}: {reason}"
    logger.warning(message)
    sentry_sdk.capture_message(message, level="error", fingerprint=["scraper-process-died", config_id])
    try:
        execute_command(
            """
            UPDATE scrape_logs SET status = 'error', error_message = %s, completed_at = %s
            WHERE status = 'running' AND started_at >= %s
              AND organization_id = (SELECT id FROM organizations WHERE config_id = %s)
            """,
            (reason, datetime.now(), started_at, config_id),
        )
    except Exception as exc:
        logger.error(f"Could not close the scrape log for {config_id}: {exc}")
    return ScraperRunResult(config_id=config_id, success=False, error=reason)


def run_org_isolated(config_id: str, timeout: int = ORG_TIMEOUT_SECONDS) -> ScraperRunResult:
    """Run one organization in a child process that is killed if it outlives the timeout."""
    with tempfile.NamedTemporaryFile(prefix=f"scrape-{config_id}-", suffix=".json", delete=False) as handle:
        result_path = handle.name
    # Naive local time, the same clock BaseScraper writes scrape_logs.started_at with.
    started_at = datetime.now()
    # Its own process group, so the kill also reaches the Playwright driver it spawns.
    child = subprocess.Popen(_child_command(config_id, result_path), start_new_session=True)

    def written_result() -> ScraperRunResult | None:
        try:
            with open(result_path) as f:
                return ScraperRunResult(**json.load(f))
        except (OSError, ValueError):
            return None

    try:
        try:
            child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            # A scrape that finished but stalled on its way out still counts.
            finished = written_result()
            if finished:
                logger.warning(f"{config_id} finished but did not exit within {timeout}s; killed")
                return finished
            return report_dead_scraper(config_id, started_at, f"Timed out after {timeout}s and was killed by the cron")

        # No result: killed from outside (-9 is usually out of memory), or it crashed early
        return written_result() or report_dead_scraper(config_id, started_at, f"Process exited with code {child.returncode} and no result")
    finally:
        try:
            os.unlink(result_path)
        except OSError:
            pass


def run_all_scrapers(runner: SecureConfigScraperRunner) -> BatchRunResult:
    """Run all enabled scrapers, each in its own process with a hard timeout."""
    logger.info(f"Running all enabled scrapers ({ORG_TIMEOUT_SECONDS}s limit each)")
    add_scrape_breadcrumb("Starting batch scrape run", category="cron")

    results = []
    for org in runner.config_loader.get_enabled_orgs():
        if shutdown_requested:
            logger.warning("Shutdown requested; not starting further scrapers")
            break
        results.append(run_org_isolated(org.id))

    return BatchRunResult(
        success=True,
        total_orgs=len(results),
        successful=sum(1 for r in results if r.success),
        failed=sum(1 for r in results if not r.success),
        results=results,
    )


def format_batch_summary(result: BatchRunResult, start_time: datetime) -> dict:
    """Format batch result as JSON summary."""
    end_time = datetime.now(UTC)
    duration_seconds = (end_time - start_time).total_seconds()

    total_dogs_found = sum(r.animals_found or 0 for r in result.results if r.success)

    failed_orgs = [r.config_id for r in result.results if not r.success]

    return {
        "batch_complete": True,
        "timestamp": end_time.isoformat(),
        "total_orgs": result.total_orgs,
        "successful": result.successful,
        "failed": result.failed,
        "total_dogs_found": total_dogs_found,
        "duration_seconds": round(duration_seconds, 2),
        "failed_orgs": failed_orgs,
        "warning_orgs": [r.config_id for r in result.results if r.success and r.status == "warning"],
        "overall_success": result.success and result.failed == 0,
        "breed_reconciliation": report_breed_reconciliation(),
    }


def list_available_scrapers(runner: SecureConfigScraperRunner) -> None:
    """List all available scrapers and their status."""
    scrapers = runner.list_available_scrapers()

    print("\nAvailable scrapers:")
    print("-" * 60)

    for scraper in scrapers:
        status = "enabled" if scraper.enabled else "disabled"
        print(f"  {scraper.config_id:25} {scraper.display_name:25} [{status}]")

    enabled_count = sum(1 for s in scrapers if s.enabled)
    print(f"\nTotal: {len(scrapers)} scrapers ({enabled_count} enabled)")


def main():
    """Main entry point for Railway cron job."""
    parser = argparse.ArgumentParser(description="Railway scraper cron job")
    parser.add_argument("--org", type=str, help="Run only a specific organization")
    parser.add_argument("--dry-run", action="store_true", help="Show what would run without executing")
    parser.add_argument("--list", action="store_true", help="List available scrapers")
    parser.add_argument("--json", action="store_true", help="Output results as JSON only")
    parser.add_argument("--result-file", help="With --org: also write the result as JSON to this file (used by the batch run)")
    parser.add_argument(
        "--force-rescrape",
        action="store_true",
        help="Re-scrape animals that would normally be skipped, for refreshing existing rows after a scraper fix",
    )
    args = parser.parse_args()

    if args.force_rescrape:
        os.environ["FORCE_RESCRAPE"] = "true"
        logger.warning("FORCE_RESCRAPE enabled: skip_existing_animals is overridden for this run")

    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    start_time = datetime.now(UTC)
    environment = os.getenv("ENVIRONMENT", "production")

    if not args.json:
        logger.info(f"Railway scraper cron starting at {start_time.isoformat()}")
        logger.info(f"Environment: {environment}")

    init_scraper_sentry(environment=environment)
    add_scrape_breadcrumb("Cron job started", category="cron", data={"start_time": start_time.isoformat()})

    if not validate_environment():
        logger.error("Environment validation failed")
        sys.exit(1)

    enable_world_class_scraper_logging()

    runner = SecureConfigScraperRunner()

    if args.list:
        list_available_scrapers(runner)
        sys.exit(0)

    if args.dry_run:
        logger.info("DRY RUN - showing what would be executed")
        scrapers = runner.list_available_scrapers()
        enabled = [s for s in scrapers if s.enabled]

        if args.org:
            matching = [s for s in scrapers if s.config_id == args.org]
            if not matching:
                logger.error(f"Organization '{args.org}' not found")
                sys.exit(1)
            print(f"\nWould run scraper: {args.org}")
            print(f"  Display name: {matching[0].display_name}")
            print(f"  Enabled: {matching[0].enabled}")
        else:
            print(f"\nWould run {len(enabled)} enabled scrapers:")
            for s in enabled:
                print(f"  - {s.config_id} ({s.display_name})")

        sys.exit(0)

    if shutdown_requested:
        logger.warning("Shutdown requested before scraping started")
        sys.exit(1)

    # Browserless sleeps between runs; wake it before the first scraper connects.
    # Once per run: batch children (--result-file) find it already awake.
    if not args.result_file:
        PlaywrightBrowserService().wait_until_ready()

    if args.org:
        result = run_single_scraper(runner, args.org)
        if args.result_file:
            with open(args.result_file, "w") as f:
                json.dump(result, f)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            if result["success"]:
                logger.info(f"Scraper completed: {result['organization']} - {result['animals_found']} animals found")
            else:
                # Whatever failed has already told Sentry
                logger.warning(f"Scraper failed: {result['error']}")

        sys.exit(0 if result["success"] else 1)

    batch_result = run_all_scrapers(runner)
    summary = format_batch_summary(batch_result, start_time)
    summary["age_refresh"] = refresh_ages()
    summary["photo_cleanup"] = {"skipped": "shutdown requested"} if shutdown_requested else clean_up_photos()

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        logger.info("=" * 60)
        logger.info("BATCH SCRAPE COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Total organizations: {summary['total_orgs']}")
        logger.info(f"Successful: {summary['successful']}")
        logger.info(f"Failed: {summary['failed']}")
        logger.info(f"Total dogs found: {summary['total_dogs_found']}")
        logger.info(f"Duration: {summary['duration_seconds']:.1f} seconds")

        if summary["failed_orgs"]:
            logger.warning(f"Failed organizations: {', '.join(summary['failed_orgs'])}")
        if summary["warning_orgs"]:
            logger.warning(f"Finished with a warning (see scrape_logs.error_message): {', '.join(summary['warning_orgs'])}")

        ages = summary["age_refresh"]
        if ages.get("error"):
            logger.warning(f"Age refresh failed: {ages['error']}")
        else:
            logger.info(f"Ages refreshed from birth dates: {ages['rows_updated']} dogs changed")

        photos = summary["photo_cleanup"]
        if photos.get("error"):
            logger.warning(f"Photo cleanup failed: {photos['error']}")
        else:
            logger.info(f"Photo cleanup: {photos}")

        breeds = summary["breed_reconciliation"]
        if breeds.get("error"):
            logger.warning(f"Breed reconciliation unavailable: {breeds['error']}")
        elif breeds["unmatched_rows"]:
            worst = ", ".join(f"{text} ({count})" for text, count in breeds["top_unmatched"])
            logger.warning(f"Breed text the registry cannot place: {breeds['unmatched_rows']} rows - {worst}")
        else:
            logger.info(f"Breed registry resolved every breed string ({breeds['provisional_values']} provisional)")

        print("\n" + json.dumps(summary, indent=2))

    add_scrape_breadcrumb(
        "Cron job completed",
        category="cron",
        data={
            "successful": summary["successful"],
            "failed": summary["failed"],
            "duration_seconds": summary["duration_seconds"],
        },
    )

    exit_code = 0 if summary["overall_success"] else 1
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
