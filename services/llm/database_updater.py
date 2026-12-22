"""
Database updater for LLM dog profiler.

Following CLAUDE.md principles:
- Single responsibility: Database operations only
- Dependency injection for connection pool
- Clear error handling
"""

import logging
from typing import TYPE_CHECKING, Any, Optional

import psycopg2

from config import get_database_config
from services.animal_data_preparation import sanitize_properties
from utils.slug_generator import fetch_slugs_by_ids

if TYPE_CHECKING:
    from services.connection_pool import ConnectionPoolService

logger = logging.getLogger(__name__)


class DatabaseUpdater:
    """Handles database operations for dog profiler results."""

    def __init__(
        self,
        connection_pool: Optional["ConnectionPoolService"] = None,
        dry_run: bool = False,
    ):
        """
        Initialize database updater.

        Args:
            connection_pool: Optional connection pool service
            dry_run: If True, don't actually save to database
        """
        self.connection_pool = connection_pool
        self.dry_run = dry_run

    async def save_results(self, results: list[dict[str, Any]]) -> bool:
        """
        Save profiler results to database.

        Args:
            results: List of profiler data dictionaries

        Returns:
            True if successful
        """
        if self.dry_run:
            logger.info(f"DRY RUN: Would save {len(results)} profiles to database")
            return True

        try:
            # Use connection pool if available, otherwise create direct connection
            if self.connection_pool:
                with self.connection_pool.get_connection_context() as conn:
                    self._save_with_connection(conn, results)
            else:
                # Fallback to direct connection using config
                db_config = get_database_config()
                conn = psycopg2.connect(**db_config)
                try:
                    self._save_with_connection(conn, results)
                    conn.commit()
                finally:
                    conn.close()

            logger.info(f"Successfully saved {len(results)} profiles to database")
            return True

        except Exception as e:
            logger.error(f"Failed to save results: {e}")
            return False

    def get_slugs(self, animal_ids: list[int]) -> list[str]:
        """Resolve animal IDs to their detail-page slugs.

        Args:
            animal_ids: Animal IDs to resolve

        Returns:
            Slugs for the given IDs, empty on failure.
        """
        if not animal_ids:
            return []

        if self.connection_pool:
            with self.connection_pool.get_connection_context() as conn:
                return fetch_slugs_by_ids(conn, animal_ids)

        conn = psycopg2.connect(**get_database_config())
        try:
            return fetch_slugs_by_ids(conn, animal_ids)
        finally:
            conn.close()

    def record_failed_runs(self, animal_ids: list[int]) -> dict[int, int]:
        """Count one more failed profiling run for each dog (#633).

        Returns:
            Each dog's failed runs so far, empty on failure.
        """
        if self.dry_run or not animal_ids:
            return {}

        try:
            if self.connection_pool:
                with self.connection_pool.get_connection_context() as conn:
                    return _increment_failed_runs(conn, animal_ids)

            conn = psycopg2.connect(**get_database_config())
            try:
                return _increment_failed_runs(conn, animal_ids)
            finally:
                conn.close()
        except Exception as e:
            logger.error(f"Failed to record failed profiling runs: {e}")
            return {}

    def _save_with_connection(self, conn, results: list[dict[str, Any]]) -> None:
        """
        Save results using provided database connection.

        Args:
            conn: Database connection
            results: List of processed dog profiles
        """
        cursor = conn.cursor()

        for result in results:
            # Extract dog_id from the result (assuming it's included)
            dog_id = result.get("dog_id")
            if not dog_id:
                logger.warning("No dog_id in result, skipping")
                continue

            # Remove dog_id from profile data before saving
            profile_data = {k: v for k, v in result.items() if k != "dog_id"}

            # Update the dog_profiler_data column
            cursor.execute(
                """
                UPDATE animals
                SET dog_profiler_data = %s,
                    llm_processing_flags = COALESCE(llm_processing_flags, '{}'::jsonb) - 'profile_failed_runs',
                    updated_at = NOW()
                WHERE id = %s
                """,
                (sanitize_properties(profile_data), dog_id),
            )

        conn.commit()
        cursor.close()


def _increment_failed_runs(conn, animal_ids: list[int]) -> dict[int, int]:
    """Add one to llm_processing_flags.profile_failed_runs and return the new counts."""
    with conn.cursor() as cursor:
        cursor.execute(
            """
            UPDATE animals
            SET llm_processing_flags = COALESCE(llm_processing_flags, '{}'::jsonb)
                || jsonb_build_object('profile_failed_runs', COALESCE((llm_processing_flags->>'profile_failed_runs')::int, 0) + 1)
            WHERE id = ANY(%s)
            RETURNING id, (llm_processing_flags->>'profile_failed_runs')::int
            """,
            (list(animal_ids),),
        )
        counts = dict(cursor.fetchall())
    conn.commit()
    return counts
