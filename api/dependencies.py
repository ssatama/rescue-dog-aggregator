# api/dependencies.py

import logging
import os
import sys
from collections.abc import Generator

from fastapi import Depends, HTTPException
from psycopg2.extras import RealDictCursor

from api.database import get_pooled_cursor
from api.database.connection_pool import POOL_SIZE

# Add project root to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# Ensure logger is configured (config.py might do this, but being explicit
# is safe)
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)


def get_pooled_db_cursor() -> Generator[RealDictCursor, None, None]:
    """
    Dependency that provides a database cursor from the connection pool.

    Its errors are logged as warnings: Sentry reports the 5xx itself, with the
    original error as its cause. The client never sees the driver's text.
    """
    from api.database.connection_pool import DatabaseUnreachableError, PoolExhaustedError, PoolNotInitializedError
    from api.models.errors import (
        create_connection_error,
        create_pool_not_initialized_error,
    )

    # FastAPI throws the route's exception into this generator when it unwinds
    # the AsyncExitStack. That exception belongs to the route, so it is held by
    # identity here and re-raised untouched below - translating it turned a 422
    # into a 500 UNKNOWN_ERROR.
    route_error: BaseException | None = None

    try:
        with get_pooled_cursor() as cursor:
            try:
                yield cursor
            except BaseException as exc:
                route_error = exc
                raise
    except BaseException as e:
        # The identity check comes first and covers every branch below. Putting
        # it inside a single clause meant a route that raised PoolExhaustedError
        # itself would be caught by the type-specific clause and relabelled -
        # the exact bug #380 fixes, reintroduced for the new types.
        #
        # A BaseException that is not an Exception (GeneratorExit,
        # KeyboardInterrupt) is never ours to translate either.
        if e is route_error or not isinstance(e, Exception) or isinstance(e, HTTPException):
            raise

        if isinstance(e, PoolNotInitializedError):
            logger.warning(f"Pool error in dependency: {e}")
            error_response = create_pool_not_initialized_error()
            raise HTTPException(status_code=503, detail=error_response.error.model_dump()) from e

        if isinstance(e, DatabaseUnreachableError):
            logger.warning(f"Database unreachable in dependency: {e}")
            error_response = create_connection_error(detail="Database unreachable")
            raise HTTPException(status_code=503, detail=error_response.error.model_dump()) from e

        if isinstance(e, PoolExhaustedError):
            logger.warning(f"Pool error in dependency: {e}")
            from api.models.errors import ErrorCode

            error_response = create_connection_error(
                detail="Connection pool exhausted - too many concurrent requests",
                code=ErrorCode.POOL_EXHAUSTED,
            )
            raise HTTPException(status_code=503, detail=error_response.error.model_dump()) from e

        if isinstance(e, RuntimeError):
            logger.warning(f"Pool error in dependency: {e}")
            error_response = create_connection_error(detail="Database connection failed")
            raise HTTPException(status_code=500, detail=error_response.error.model_dump()) from e

        logger.warning(f"Unexpected error with pooled cursor: {e}")
        from api.models.errors import ErrorCode, ErrorDetail, ErrorResponse, ErrorType

        error_response = ErrorResponse(
            error=ErrorDetail(
                type=ErrorType.INTERNAL_ERROR,
                code=ErrorCode.UNKNOWN_ERROR,
                message="An unexpected error occurred",
            )
        )
        raise HTTPException(status_code=500, detail=error_response.error.model_dump()) from e


# Use this one object in every route: the limit belongs to it, not to the
# function. A request over the limit waits in the event loop, without a thread
# or a connection, and "function" returns the connection before the response is
# sent, so a slow client can't hold it. Routes using it must be plain `def`:
# psycopg2 blocks, and in an `async def` it would stop every other request.
POOLED_CURSOR = Depends(get_pooled_db_cursor, scope="function", max_concurrency=POOL_SIZE)
