# api/dependencies.py

import logging
import os
import sys
from collections.abc import Generator

import psycopg2
from fastapi import Depends, HTTPException
from psycopg2.extras import RealDictCursor

from api.database import get_pooled_cursor
from api.database.connection_pool import POOL_SIZE
from config import DB_CONFIG  # DB_CONFIG is imported here

# Add project root to path so we can import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# Ensure logger is configured (config.py might do this, but being explicit
# is safe)
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")
logger = logging.getLogger(__name__)


def get_db_cursor() -> Generator[RealDictCursor, None, None]:
    """
    Dependency that provides a database cursor (RealDictCursor).
    Manages connection, cursor, and transaction lifecycle.
    """
    conn = None
    cursor = None
    try:
        # Build connection parameters (using the imported DB_CONFIG)
        conn_params = {
            "host": DB_CONFIG["host"],
            "user": DB_CONFIG["user"],
            "database": DB_CONFIG["database"],
            "port": DB_CONFIG.get("port", 5432),
        }
        if DB_CONFIG["password"]:
            conn_params["password"] = DB_CONFIG["password"]

        conn = psycopg2.connect(**conn_params)
        # Changed level to debug
        logger.debug(f"Cursor Connection opened: {id(conn)}")
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        logger.debug(f"Cursor created: {id(cursor)} for connection {id(conn)}")  # Changed level to debug
        yield cursor

        logger.debug(f"Committing transaction for connection {id(conn)}")  # Changed level to debug
        conn.commit()

    except HTTPException as http_exc:  # Keep the specific HTTPException handling
        logger.warning(f"[dependencies.py get_db_cursor] HTTPException caught, rolling back: {http_exc.detail}")
        if conn:
            conn.rollback()
        raise http_exc
    except psycopg2.Error as db_err:
        logger.error(f"[dependencies.py get_db_cursor] Database error, rolling back: {db_err}")
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database dependency error: {db_err}")
    except Exception as e:
        logger.exception(f"[dependencies.py get_db_cursor] Unexpected error, rolling back: {e}")
        if conn:
            conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error in dependency: {type(e).__name__}: {e}",
        )
    finally:
        if cursor:
            # Changed level to debug
            logger.debug(f"Cursor closing: {id(cursor)}")
            cursor.close()
        if conn:
            logger.debug(f"Cursor Connection closing: {id(conn)}")  # Changed level to debug
            conn.close()


def get_database_connection() -> Generator[psycopg2.extensions.connection, None, None]:
    """
    Dependency that provides a database connection.
    Used for monitoring endpoints that need direct connection access.
    """
    conn = None
    try:
        # Build connection parameters
        conn_params = {
            "host": DB_CONFIG["host"],
            "user": DB_CONFIG["user"],
            "database": DB_CONFIG["database"],
            "port": DB_CONFIG.get("port", 5432),
        }
        if DB_CONFIG["password"]:
            conn_params["password"] = DB_CONFIG["password"]

        conn = psycopg2.connect(**conn_params)
        logger.debug(f"Monitoring Connection opened: {id(conn)}")
        yield conn

        logger.debug(f"Committing transaction for monitoring connection {id(conn)}")
        conn.commit()

    except HTTPException as http_exc:
        logger.warning(f"[dependencies.py get_database_connection] HTTPException caught, rolling back: {http_exc.detail}")
        if conn:
            conn.rollback()
        raise http_exc
    except psycopg2.Error as db_err:
        logger.error(f"[dependencies.py get_database_connection] Database error, rolling back: {db_err}")
        if conn:
            conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database dependency error: {db_err}")
    except Exception as e:
        logger.exception(f"[dependencies.py get_database_connection] Unexpected error, rolling back: {e}")
        if conn:
            conn.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error in dependency: {type(e).__name__}: {e}",
        )
    finally:
        if conn:
            logger.debug(f"Monitoring Connection closing: {id(conn)}")
            conn.close()


def get_pooled_db_cursor() -> Generator[RealDictCursor, None, None]:
    """
    Dependency that provides a database cursor from the connection pool.

    This is an optimized version of get_db_cursor that uses connection pooling
    for better performance under high load.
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
            logger.error(f"Pool error in dependency: {e}")
            error_response = create_pool_not_initialized_error()
            raise HTTPException(status_code=503, detail=error_response.error.model_dump())

        if isinstance(e, DatabaseUnreachableError):
            logger.error(f"Database unreachable in dependency: {e}")
            error_response = create_connection_error(detail="Database unreachable")
            raise HTTPException(status_code=503, detail=error_response.error.model_dump())

        if isinstance(e, PoolExhaustedError):
            logger.error(f"Pool error in dependency: {e}")
            from api.models.errors import ErrorCode

            error_response = create_connection_error(
                detail="Connection pool exhausted - too many concurrent requests",
                code=ErrorCode.POOL_EXHAUSTED,
            )
            raise HTTPException(status_code=503, detail=error_response.error.model_dump())

        if isinstance(e, RuntimeError):
            logger.error(f"Pool error in dependency: {e}")
            error_response = create_connection_error(detail=str(e))
            raise HTTPException(status_code=500, detail=error_response.error.model_dump())

        logger.error(f"Unexpected error with pooled cursor: {e}")
        from api.models.errors import ErrorCode, ErrorDetail, ErrorResponse, ErrorType

        error_response = ErrorResponse(
            error=ErrorDetail(
                type=ErrorType.INTERNAL_ERROR,
                code=ErrorCode.UNKNOWN_ERROR,
                message="An unexpected error occurred",
                detail=str(e),
            )
        )
        raise HTTPException(status_code=500, detail=error_response.error.model_dump())


# Use this one object in every route: the limit belongs to it, not to the
# function. A request over the limit waits in the event loop, without a thread
# or a connection, and "function" returns the connection before the response is
# sent, so a slow client can't hold it. Routes using it must be plain `def`:
# psycopg2 blocks, and in an `async def` it would stop every other request.
POOLED_CURSOR = Depends(get_pooled_db_cursor, scope="function", max_concurrency=POOL_SIZE)
