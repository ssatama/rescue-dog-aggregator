"""The process's one connection pool (scrapers and management commands), and short queries through it.

The API has its own pool, api/database/connection_pool.py.
"""

from collections.abc import Generator
from contextlib import contextmanager
from threading import Lock

import psycopg2
from psycopg2.extras import RealDictCursor

import config
from services.connection_pool import ConnectionPoolService

_pool: ConnectionPoolService | None = None
_pool_lock = Lock()


def get_database_pool() -> ConnectionPoolService:
    """The pool, opened on first use and shared until the process ends."""
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPoolService(config.DB_CONFIG, min_connections=1, max_connections=10)
    return _pool


@contextmanager
def get_db_connection() -> Generator[psycopg2.extensions.connection, None, None]:
    with get_database_pool().get_connection_context() as conn:
        yield conn


@contextmanager
def get_db_cursor() -> Generator[RealDictCursor, None, None]:
    """A cursor whose rows are dicts."""
    with get_db_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        yield cursor


def execute_query(query: str, params: tuple | None = None) -> list:
    """Execute read query and return results."""
    with get_db_cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchall()


def execute_command(query: str, params: tuple | None = None) -> dict | None:
    """Execute write command and return single result."""
    with get_db_cursor() as cursor:
        cursor.execute(query, params)
        cursor.connection.commit()

        # Only try to fetch results for INSERT/SELECT operations that return data
        # UPDATE/DELETE operations don't return results unless they use RETURNING clause
        query_upper = query.strip().upper()
        if query_upper.startswith(("INSERT", "SELECT")) or "RETURNING" in query_upper:
            return cursor.fetchone()
        else:
            return None


def execute_transaction(commands: list) -> list:
    """Execute multiple commands in a transaction."""
    results = []

    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            try:
                for command, params in commands:
                    cursor.execute(command, params)

                    # Only try to fetch results for commands that return data
                    # DELETE/UPDATE operations don't return results unless they use RETURNING clause
                    command_upper = command.strip().upper()
                    if command_upper.startswith("SELECT") or "RETURNING" in command_upper:
                        result = cursor.fetchone()
                        results.append(result)
                    else:
                        # INSERT without RETURNING, DELETE, UPDATE without RETURNING don't return data
                        results.append(None)

                conn.commit()
            except Exception:
                conn.rollback()
                raise

    return results
