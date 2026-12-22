"""Sentry integration for scraper error tracking and alerting.

This module provides Sentry initialization and error capture functions
specifically designed for the scraper context (no FastAPI/Starlette).
"""

import logging
import os
from contextlib import contextmanager
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

logger = logging.getLogger(__name__)

_sentry_initialized = False


def scrub_sensitive_data(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """Remove sensitive data from Sentry events including breadcrumbs and contexts."""
    sensitive_patterns = ["password", "token", "secret", "key", "dsn", "api_key", "auth"]

    def scrub_dict(d: dict[str, Any]) -> None:
        """Recursively scrub sensitive keys from a dictionary."""
        for key in list(d.keys()):
            if any(pattern in key.lower() for pattern in sensitive_patterns):
                d[key] = "[REDACTED]"
            elif isinstance(d[key], dict):
                scrub_dict(d[key])
            elif isinstance(d[key], list):
                for item in d[key]:
                    if isinstance(item, dict):
                        scrub_dict(item)

    # Scrub extra field
    if "extra" in event:
        scrub_dict(event["extra"])

    # Scrub breadcrumbs
    if "breadcrumbs" in event and "values" in event["breadcrumbs"]:
        for breadcrumb in event["breadcrumbs"]["values"]:
            if "data" in breadcrumb and isinstance(breadcrumb["data"], dict):
                scrub_dict(breadcrumb["data"])

    # Scrub contexts
    if "contexts" in event:
        scrub_dict(event["contexts"])

    return event


def init_scraper_sentry(environment: str = "production") -> bool:
    """Initialize Sentry for scraper context.

    Unlike the API initialization, this uses minimal integrations
    suitable for a batch processing context.

    Args:
        environment: Environment name (production, development, etc.)

    Returns:
        True if Sentry was initialized, False otherwise.
    """
    global _sentry_initialized

    if _sentry_initialized:
        logger.debug("Sentry already initialized for scrapers")
        return True

    dsn = os.getenv("SENTRY_DSN_BACKEND")

    if environment != "production":
        logger.info(f"Sentry disabled for {environment} environment - only enabled in production")
        return False

    if not dsn:
        logger.warning("SENTRY_DSN_BACKEND not set for production environment")
        return False

    logger.info("Initializing Sentry for scraper context")

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        integrations=[
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
        traces_sample_rate=1.0,
        profiles_sample_rate=1.0,
        attach_stacktrace=True,
        send_default_pii=False,
        include_local_variables=False,
        before_send=scrub_sensitive_data,
        release=os.getenv("SENTRY_RELEASE", "unknown"),
        server_name=os.getenv("SERVER_NAME", "scraper-cron"),
        max_breadcrumbs=100,
        enable_tracing=True,
    )

    sentry_sdk.set_tag("service", "scraper-cron")
    sentry_sdk.set_tag("runtime", "python")
    sentry_sdk.set_tag("environment", environment)

    _sentry_initialized = True
    return True


def _classify_error(error: Exception) -> tuple[str, str]:
    """Classify error by category and severity.

    Returns:
        Tuple of (error_category, error_severity)
    """
    error_type = type(error).__name__
    error_str = str(error).lower()

    # Auth errors (check early - 401/403 are critical security events)
    if any(auth in error_type.lower() for auth in ["unauthorized", "forbidden", "auth"]):
        return "auth", "critical"
    if any(auth in error_str for auth in ["401", "403", "unauthorized", "forbidden"]):
        return "auth", "critical"

    # Rate limit errors (check before network - 429 is a specific issue)
    if "429" in error_str or "too many requests" in error_str or "throttle" in error_str:
        return "rate_limit", "high"

    # Browser/Playwright errors (common in scrapers)
    if any(browser in error_type.lower() for browser in ["playwright", "browser", "page"]):
        return "browser", "high"
    if any(browser in error_str for browser in ["playwright", "browser", "navigation"]):
        return "browser", "high"

    # Resource errors (memory, etc.)
    if "memoryerror" in error_type.lower() or "resourceexhausted" in error_type.lower():
        return "resource", "critical"
    if "memory" in error_str or "out of memory" in error_str:
        return "resource", "critical"

    # Network errors
    if any(net in error_type.lower() for net in ["connection", "timeout", "network", "http"]):
        return "network", "high"
    if any(net in error_str for net in ["connection", "timeout", "network", "refused"]):
        return "network", "high"

    # Parsing errors
    if any(parse in error_type.lower() for parse in ["parse", "json", "xml", "decode", "attribute"]):
        return "parsing", "medium"
    if "selector" in error_str or "element" in error_str:
        return "parsing", "medium"

    # Database errors
    if any(db in error_type.lower() for db in ["database", "sql", "postgres", "psycopg"]):
        return "database", "critical"

    # Timeout errors
    if "timeout" in error_type.lower() or "timeout" in error_str:
        return "timeout", "high"

    # Default
    return "unknown", "medium"


def capture_scraper_error(
    error: Exception,
    org_name: str,
    org_id: int | None = None,
    scrape_log_id: int | None = None,
    phase: str | None = None,
) -> None:
    """Capture a scraper exception with organization context.

    Args:
        error: The exception that occurred.
        org_name: Name of the organization being scraped.
        org_id: Database ID of the organization.
        scrape_log_id: ID of the scrape_logs entry.
        phase: Which phase of scraping failed (collection, processing, etc.)
    """
    # Classify error for better filtering in Sentry
    error_category, error_severity = _classify_error(error)

    with sentry_sdk.new_scope() as scope:
        # Sentry's own grouping, split per rescue
        scope.fingerprint = ["{{ default }}", str(org_id or org_name)]
        scope.set_tag("scraper.organization", org_name)
        scope.set_tag("scraper.error_category", error_category)
        scope.set_tag("scraper.error_severity", error_severity)
        if org_id:
            scope.set_tag("scraper.org_id", str(org_id))
        if scrape_log_id:
            scope.set_tag("scraper.scrape_log_id", str(scrape_log_id))
        if phase:
            scope.set_tag("scraper.phase", phase)

        scope.set_context(
            "scraper",
            {
                "organization": org_name,
                "org_id": org_id,
                "scrape_log_id": scrape_log_id,
                "phase": phase,
                "error_type": type(error).__name__,
                "error_category": error_category,
                "error_severity": error_severity,
            },
        )

        # Capture with exc_info=True to preserve stack trace
        sentry_sdk.capture_exception(error, scope=scope)

    logger.warning(f"Captured scraper error for {org_name}: {error}", exc_info=True)


def _send_alert(
    alert_type: str,
    message: str,
    level: str,
    org_name: str,
    org_id: int | None,
    context: dict[str, Any],
    context_name: str = "scraper",
    scrape_log_id: int | None = None,
    severity: str | None = None,
) -> None:
    """Send one Sentry message, in an issue of its own per alert type and rescue.

    Without the fingerprint a new outage joined another rescue's open issue and
    never showed as new (#855). The log line stays below ERROR, because every
    ERROR line becomes a Sentry event of its own.
    """
    with sentry_sdk.new_scope() as scope:
        scope.fingerprint = [alert_type, str(org_id or org_name)]
        scope.set_level(level)
        scope.set_tag("scraper.organization", org_name)
        scope.set_tag("scraper.alert_type", alert_type)
        if severity:
            scope.set_tag("scraper.error_severity", severity)
        if org_id:
            scope.set_tag("scraper.org_id", str(org_id))
        if scrape_log_id:
            scope.set_tag("scraper.scrape_log_id", str(scrape_log_id))
        scope.set_context(context_name, {"organization": org_name, "org_id": org_id, "scrape_log_id": scrape_log_id, **context})
        sentry_sdk.capture_message(message, level=level, scope=scope)

    logger.warning(f"Sent {alert_type} alert: {message}")


def alert_zero_dogs_found(org_name: str, org_id: int | None = None, scrape_log_id: int | None = None) -> None:
    """ERROR: a run found no dogs. The site changed, is down or blocks us."""
    _send_alert(
        "zero_dogs_found",
        f"Zero dogs found for {org_name} - website may have changed",
        "error",
        org_name,
        org_id,
        {"dogs_found": 0, "alert_reason": "Website may have changed structure or is blocking requests"},
        scrape_log_id=scrape_log_id,
        severity="critical",
    )


def alert_partial_failure(
    org_name: str,
    dogs_found: int,
    historical_average: float,
    threshold_percentage: float = 0.5,
    org_id: int | None = None,
    scrape_log_id: int | None = None,
) -> None:
    """A run found far fewer dogs than usual: an ERROR below 30% of the average, else a warning."""
    share = dogs_found / historical_average if historical_average > 0 else 0
    if share < 0.1:
        severity, level = "critical", "error"
    elif share < 0.3:
        severity, level = "high", "error"
    elif share < 0.5:
        severity, level = "medium", "warning"
    else:
        severity, level = "low", "warning"

    _send_alert(
        "partial_failure",
        f"Partial failure for {org_name}: found {dogs_found} dogs, expected ~{historical_average:.0f}",
        level,
        org_name,
        org_id,
        {
            "dogs_found": dogs_found,
            "historical_average": historical_average,
            "threshold_percentage": threshold_percentage,
            "percentage_of_expected": share,
            "severity": severity,
        },
        scrape_log_id=scrape_log_id,
        severity=severity,
    )


def alert_detail_pages_failed(org_name: str, attempted: int, failed_urls: list[str], org_id: int | None = None, scrape_log_id: int | None = None) -> None:
    """ERROR: too many of a run's dog pages failed, so new dogs stop arriving."""
    _send_alert(
        "detail_pages_failed",
        f"{org_name}: {len(failed_urls)} of {attempted} detail pages failed",
        "error",
        org_name,
        org_id,
        {"attempted": attempted, "failed": len(failed_urls), "failed_urls": failed_urls[:20]},
        scrape_log_id=scrape_log_id,
    )


def alert_many_dogs_retired(org_name: str, retired: int, still_listed: int, org_id: int | None = None, scrape_log_id: int | None = None) -> None:
    """Warning: a run took an unusual share of a rescue's dogs offline."""
    _send_alert(
        "many_dogs_retired",
        f"{org_name}: {retired} dogs went offline at once, {still_listed} are still listed",
        "warning",
        org_name,
        org_id,
        {"retired": retired, "still_listed": still_listed},
        scrape_log_id=scrape_log_id,
    )


def alert_dogs_not_saved(
    org_name: str,
    dogs_collected: int,
    rejected: dict[str, int],
    save_errors: int,
    org_id: int | None = None,
    scrape_log_id: int | None = None,
) -> None:
    """Warning: a run collected dogs it then did not save.

    Args:
        dogs_collected: Number of dogs the scraper handed over for saving.
        rejected: Rejected dog counts by reason.
        save_errors: Number of dogs whose save failed.
    """
    lost = sum(rejected.values()) + save_errors
    _send_alert(
        "dogs_not_saved",
        f"{org_name}: {lost} of {dogs_collected} dogs not saved",
        "warning",
        org_name,
        org_id,
        {"dogs_collected": dogs_collected, "rejected": rejected, "save_errors": save_errors},
        scrape_log_id=scrape_log_id,
    )


def alert_llm_enrichment_failure(
    org_name: str,
    batch_size: int,
    failed_count: int,
    error_message: str | None = None,
    org_id: int | None = None,
) -> None:
    """Warning: AI profiles failed for some of a run's dogs."""
    _send_alert(
        "llm_enrichment_failure",
        f"LLM enrichment failed for {failed_count}/{batch_size} dogs in {org_name}",
        "warning",
        org_name,
        org_id,
        {
            "batch_size": batch_size,
            "failed_count": failed_count,
            "success_rate": (batch_size - failed_count) / batch_size if batch_size > 0 else 0,
            "error_message": error_message,
        },
        context_name="llm_enrichment",
    )


@contextmanager
def scrape_transaction(org_name: str, org_id: int | None = None):
    """Context manager for tracking scrape duration as a Sentry transaction.

    Usage:
        with scrape_transaction("Dogs Trust", org_id=5) as transaction:
            # ... scraping code ...
            transaction.set_data("dogs_found", 150)
            # If partial failure occurred:
            transaction.set_data("had_alerts", True)

    Args:
        org_name: Name of the organization being scraped.
        org_id: Database ID of the organization.

    Yields:
        The Sentry transaction object for adding custom data.
    """
    with sentry_sdk.start_transaction(
        name=f"scrape:{org_name}",
        op="scraper.run",
    ) as transaction:
        transaction.set_tag("scraper.organization", org_name)
        if org_id:
            transaction.set_tag("scraper.org_id", str(org_id))

        try:
            yield transaction
            # Set status to "ok" - partial failures are tracked via separate alerts
            # (Removed internal _data access that was fragile and SDK-version dependent)
            transaction.set_status("ok")
        except Exception as e:
            transaction.set_status("internal_error")
            transaction.set_data("error", str(e))
            raise


def add_scrape_breadcrumb(
    message: str,
    category: str = "scraper",
    level: str = "info",
    data: dict[str, Any] | None = None,
) -> None:
    """Add a breadcrumb for scraper debugging context.

    Args:
        message: Description of the event.
        category: Category for grouping (default: scraper).
        level: Severity level (info, warning, error).
        data: Additional data to attach.
    """
    sentry_sdk.add_breadcrumb(
        category=category,
        message=message,
        level=level,
        data=data or {},
    )
