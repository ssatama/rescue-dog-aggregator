import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from psycopg2.extras import RealDictCursor
from pydantic import ValidationError as PydanticValidationError
from starlette.middleware.base import BaseHTTPMiddleware

# Import database initialization
from api.database import get_connection_pool, initialize_pool
from api.dependencies import POOLED_CURSOR

# Import middleware
from api.middleware.cache_headers import CacheHeadersMiddleware
from api.middleware.sentry_middleware import (  # Only keep timeout middleware
    SentryTimeoutMiddleware,
)

# Import Sentry monitoring
from api.monitoring import init_sentry

# Import routes
from api.routes import admin, animals, enhanced_animals, llm, monitoring, organizations, search, swipe

# Import CORS configuration
from config import (
    ALLOWED_ORIGINS,
    CORS_ALLOW_CREDENTIALS,
    CORS_ALLOW_HEADERS,
    CORS_ALLOW_METHODS,
    CORS_MAX_AGE,
    ENVIRONMENT,
)

# Configure logging
logger = logging.getLogger(__name__)

# Initialize Sentry before creating the app
init_sentry(ENVIRONMENT)

# Verify Sentry initialization in production
if ENVIRONMENT == "production":
    import sentry_sdk

    if sentry_sdk.get_client().is_active():  # Fixed: Use modern API instead of deprecated Hub
        logger.info("✅ Sentry initialized successfully")
        # Only send test message if debug mode is enabled
        if os.getenv("SENTRY_DEBUG", "false").lower() == "true":
            sentry_sdk.capture_message("Backend API started - Sentry connection verified", level="info")
    else:
        logger.critical("❌ CRITICAL: Sentry initialization FAILED in production!")
        logger.critical("Continuing without Sentry - errors will only be logged locally")
        # Don't crash production - continue with local logging only
        # Consider setting a global flag to disable Sentry calls if needed


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the connection pool at startup and close it at shutdown.

    Without a database the startup fails: Railway then restarts the API, or keeps
    the previous deployment. It used to start anyway and answer 503 for good.
    Six attempts wait 31 seconds, enough for a Postgres restart.
    """
    initialize_pool(max_retries=6)
    yield
    get_connection_pool().close_all()


# Create FastAPI app with lifespan handler
app = FastAPI(
    title="Rescue Dog Aggregator API",
    description="API for accessing rescue dog data from various organizations",
    version="0.1.0",
    lifespan=lifespan,
)


# Add global exception handlers for comprehensive error tracking


@app.exception_handler(PydanticValidationError)
async def pydantic_validation_exception_handler(request, exc):
    """Handle Pydantic validation errors and return 422 responses.

    This handler ensures that validation errors from Pydantic models
    (especially from field validators in request models) are properly
    converted to HTTP 422 responses instead of being caught by the
    global exception handler.
    """
    from fastapi.responses import JSONResponse

    errors = []
    for error in exc.errors():
        errors.append(
            {
                "loc": error.get("loc", []),
                "msg": str(error.get("msg", "")),
                "type": error.get("type", "value_error"),
            }
        )

    return JSONResponse(
        status_code=422,
        content={"detail": errors},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Safety net for unhandled exceptions - explicitly captures to Sentry.

    While FastApiIntegration captures most exceptions, this handler ensures
    any that slip through are still captured with request context.
    """
    import sentry_sdk

    with sentry_sdk.new_scope() as scope:
        scope.set_tag("error.type", "unhandled")
        scope.set_tag("handler", "global_exception")
        scope.set_context(
            "request",
            {
                "method": request.method,
                "url": str(request.url),
                "path": request.url.path,
            },
        )
        sentry_sdk.capture_exception(exc, scope=scope)

    logger.error(f"Unhandled exception: {exc}", exc_info=True)

    from fastapi.responses import JSONResponse

    if ENVIRONMENT != "production" and "/sentry-test/" in str(request.url):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    return JSONResponse(status_code=500, content={"detail": "Internal server error occurred"})


# Sentry performance tracking is handled by FastApiIntegration - no need for custom middleware
# Only add timeout detection middleware for custom timeout handling
app.add_middleware(SentryTimeoutMiddleware, timeout_seconds=30)

# Add CORS middleware with secure configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,  # Secure: Only allowed domains
    allow_credentials=CORS_ALLOW_CREDENTIALS,  # Configurable
    allow_methods=CORS_ALLOW_METHODS,  # Environment-specific
    allow_headers=CORS_ALLOW_HEADERS,  # Environment-specific
    expose_headers=["sentry-trace", "baggage"],  # Enable distributed tracing
    max_age=CORS_MAX_AGE,  # Preflight cache duration
)


# Security Headers Middleware
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        # Add security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Build CSP with specific Sentry domain from environment
        sentry_connect_src = "'self'"
        sentry_dsn = os.getenv("SENTRY_DSN_BACKEND")
        if sentry_dsn and ENVIRONMENT == "production":
            try:
                # Extract the specific ingest domain from the DSN
                # DSN format: https://key@o12345.ingest.sentry.io/project_id
                from urllib.parse import urlparse

                parsed_dsn = urlparse(sentry_dsn)
                if parsed_dsn.hostname:
                    sentry_connect_src = f"'self' https://{parsed_dsn.hostname}"
            except Exception:
                # Fallback to wildcards if parsing fails
                sentry_connect_src = "'self' *.sentry.io *.ingest.sentry.io"

        # Add Content Security Policy (CSP) for additional XSS protection
        # Restrictive policy - only allow same-origin resources by default
        csp = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            f"connect-src {sentry_connect_src}; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        response.headers["Content-Security-Policy"] = csp

        return response


# Add security headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# Add cache headers middleware for intelligent caching
app.add_middleware(CacheHeadersMiddleware)

# Log CORS configuration on startup
logger = logging.getLogger(__name__)
logger.info(f"CORS configured for {ENVIRONMENT} environment:")
logger.info(f"  Allowed origins: {ALLOWED_ORIGINS}")
logger.info(f"  Allow credentials: {CORS_ALLOW_CREDENTIALS}")
logger.info(f"  Allowed methods: {CORS_ALLOW_METHODS}")

# Include routers
app.include_router(animals.router, prefix="/api/animals")
app.include_router(enhanced_animals.router, prefix="/api/animals")
app.include_router(organizations.router, prefix="/api/organizations")
app.include_router(search.router, prefix="/api/search")
app.include_router(swipe.router, prefix="/api/dogs")
app.include_router(llm.router, prefix="/api/llm")
app.include_router(monitoring.router, prefix="/api/monitoring")
app.include_router(admin.router, prefix="/api/admin")

# Include Sentry test endpoints (only in non-production environments)
if ENVIRONMENT != "production":
    from api.routes import sentry_test

    app.include_router(sentry_test.router, tags=["sentry-test"])
    logger.info(f"Sentry test endpoints enabled for {ENVIRONMENT} environment")


@app.get("/", tags=["root"])
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Welcome to the Rescue Dog Aggregator API",
        "version": "0.1.0",
        "documentation": "/docs",
        "environment": ENVIRONMENT,  # Show current environment
    }


@app.api_route("/health", methods=["GET", "HEAD"], tags=["health"])
def health_check(cursor: RealDictCursor = POOLED_CURSOR):
    """Whether the API can serve requests: 503 when the pool has no working connection."""
    start = time.time()
    cursor.execute("SELECT 1")
    response_time_ms = (time.time() - start) * 1000

    return {
        "status": "degraded" if response_time_ms > 1000 else "healthy",
        "timestamp": datetime.now(),
        "version": "1.0.0",
        "database": {"status": "connected", "response_time_ms": round(response_time_ms, 2)},
    }
