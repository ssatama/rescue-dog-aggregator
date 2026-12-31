import logging
import os
import re
from collections.abc import Callable
from contextlib import contextmanager
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

logger = logging.getLogger(__name__)

# Patterns for noisy transactions to filter out
NOISY_TRANSACTION_PATTERNS = [
    re.compile(r"^(GET |HEAD |POST )?/?health$"),
    re.compile(r"^(GET |HEAD |POST )?/?api/monitoring(/health)?$"),
    re.compile(r"^(GET |HEAD |POST )?/?monitoring$"),
    re.compile(r"^(GET |HEAD |POST )?/?sentry-test/"),
]

# No 401: a request without the admin key was refused as intended
REPORTED_STATUS_CODES = {403, 429, *range(500, 600)}


# What a visitor typed: `search` and the breed box on the dog list, `q` on the suggestion routes
TYPED_PARAMS = re.compile(r"((?:^|[?&])(?:search|q|breed|standardized_breed)=)[^&#\s]+", re.IGNORECASE)


def without_search_text(value: Any) -> Any:
    """The value with typed search text removed from every URL and query string in it."""
    if isinstance(value, str):
        return TYPED_PARAMS.sub(r"\1[removed]", value)
    if isinstance(value, dict):
        return {key: without_search_text(item) for key, item in value.items()}
    if isinstance(value, list):
        return [without_search_text(item) for item in value]
    return value


def without_typed_text(event: dict[str, Any]) -> dict[str, Any]:
    """The Sentry event with nothing a visitor typed in it."""
    request = event.get("request") or {}
    # The SDK decodes the query string first, so typed spaces, quotes and "&"
    # look like the end of the value: drop all of it instead.
    if TYPED_PARAMS.search(str(request.get("query_string") or "")):
        event = {**event, "request": {**request, "query_string": "[removed]"}}
    return without_search_text(event)


def scrub_sensitive_data(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """Scrub sensitive data from Sentry events and filter low-value errors."""
    # Filter out HTTP 404 errors only - check exception type to avoid filtering legitimate errors
    # that happen to contain "404" or "Not Found" in their message
    if event.get("exception"):
        values = event["exception"].get("values", [])
        for value in values:
            exc_type = value.get("type", "")
            exc_value = str(value.get("value", ""))
            # Only filter actual HTTP 404 exceptions, not arbitrary errors containing "404"
            http_exception_types = ("HTTPException", "StarletteHTTPException", "NotFoundError")
            # The text starts with the status code; a 503 can hold "404" in its correlation ID
            if exc_type in http_exception_types and exc_value.startswith("404"):
                return None

    if "request" in event and "headers" in event["request"]:
        sensitive_headers = ["authorization", "cookie", "x-api-key"]
        for header in sensitive_headers:
            if header in event["request"]["headers"]:
                event["request"]["headers"][header] = "[REDACTED]"

    if "request" in event and "cookies" in event["request"]:
        event["request"]["cookies"] = "[REDACTED]"

    if "extra" in event:
        for key in list(event["extra"].keys()):
            if any(sensitive in key.lower() for sensitive in ["password", "token", "secret", "key"]):
                event["extra"][key] = "[REDACTED]"

    return without_typed_text(event)


def filter_transactions(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """Filter out noisy transactions from performance monitoring."""
    transaction_name = event.get("transaction", "")

    # Use regex patterns to filter noisy endpoints (handles HEAD, trailing slashes, etc.)
    for pattern in NOISY_TRANSACTION_PATTERNS:
        if pattern.match(transaction_name):
            return None

    return without_typed_text(event)


# Cloudflare's. Sentry masks X-Forwarded-For and X-Real-IP itself.
CLIENT_IP_HEADERS = ("cf-connecting-ip", "true-client-ip")

type EventHook = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any] | None]


def without_visitor_data(hook: EventHook) -> EventHook:
    """The hook, with the query string and the client's IP left out of what it sends.

    The query string holds what someone searched for, children and pets at home included, and
    the MCP server's privacy policy says such inputs are not stored.
    """

    def send(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
        request = event.get("request", {})
        request.pop("query_string", None)
        for header in CLIENT_IP_HEADERS:
            request.get("headers", {}).pop(header, None)
        return hook(event, hint)

    return send


def init_sentry(app_environment: str) -> None:
    dsn = os.getenv("SENTRY_DSN_BACKEND")

    # ONLY initialize Sentry in production
    if app_environment != "production":
        logger.info(f"Sentry disabled for {app_environment} environment - only enabled in production")
        return

    if not dsn:
        logger.warning("SENTRY_DSN_BACKEND not set for production environment")
        return

    logger.info("Initializing Sentry for production environment")

    sentry_sdk.init(
        dsn=dsn,
        environment=app_environment,
        integrations=[
            StarletteIntegration(
                transaction_style="endpoint",
                failed_request_status_codes=REPORTED_STATUS_CODES,
                middleware_spans=False,
            ),
            FastApiIntegration(
                transaction_style="endpoint",
                failed_request_status_codes=REPORTED_STATUS_CODES,
                middleware_spans=False,
            ),
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
        traces_sample_rate=0.1,  # 10% sampling to reduce span volume
        attach_stacktrace=True,
        send_default_pii=False,
        include_local_variables=False,  # local variables can hold connection strings
        before_send=without_visitor_data(scrub_sensitive_data),
        before_send_transaction=without_visitor_data(filter_transactions),
        release=os.getenv("SENTRY_RELEASE", "unknown"),
        server_name=os.getenv("SERVER_NAME", "api"),
        max_breadcrumbs=50,
    )

    sentry_sdk.set_tag("service", "backend-api")
    sentry_sdk.set_tag("runtime", "python")
    sentry_sdk.set_tag("environment", "production")


def handle_database_error(error: Exception, operation: str) -> None:
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("database.operation", operation)
        scope.set_context("database", {"operation": operation, "error_type": type(error).__name__})
        sentry_sdk.capture_exception(error, scope=scope)


def handle_api_error(error: Exception, endpoint: str, method: str) -> None:
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("api.endpoint", endpoint)
        scope.set_tag("api.method", method)
        scope.set_context(
            "api",
            {
                "endpoint": endpoint,
                "method": method,
                "error_type": type(error).__name__,
            },
        )
        sentry_sdk.capture_exception(error, scope=scope)


def track_slow_query(query: str, duration_ms: float, threshold_ms: float = 3000) -> None:
    if duration_ms > threshold_ms:
        sentry_sdk.add_breadcrumb(
            category="database",
            message=f"Slow query detected: {duration_ms:.0f}ms",
            level="warning",
            data={
                "query": query[:500],
                "duration_ms": duration_ms,
                "threshold_ms": threshold_ms,
            },
        )

        with sentry_sdk.new_scope() as scope:
            scope.set_tag("slow_query", "true")
            scope.set_extra("query_duration_ms", duration_ms)
            sentry_sdk.capture_message(f"Slow database query: {duration_ms:.0f}ms", level="warning", scope=scope)


@contextmanager
def create_transaction_span(name: str, op: str):
    with sentry_sdk.start_transaction(name=name, op=op) as transaction:
        yield transaction
