"""Which dogs a rescue still lists: scrape sessions, stale detection and partial-failure checks."""

import logging
from datetime import datetime

from services.connection_pool import ConnectionPoolService

# Ages out animals not seen in the current scrape. The CASEs read the value
# before the increment, so >= 2 retires a dog on its third miss. `retired`
# marks the rows this statement flipped from active to inactive.
_STALE_UPDATE_SQL = """
    WITH previous AS (
        SELECT id, active AS was_active FROM animals
        WHERE organization_id = %(org)s
        AND (last_seen_at IS NULL OR last_seen_at < %(session)s)
        AND status NOT IN ('adopted', 'reserved')
        -- A retired dog has nothing left to change
        AND (active OR status <> 'unknown')
    )
    UPDATE animals
    SET consecutive_scrapes_missing = consecutive_scrapes_missing + 1,
        availability_confidence = CASE
            WHEN consecutive_scrapes_missing = 0 THEN 'medium'
            ELSE 'low'
        END,
        status = CASE
            WHEN consecutive_scrapes_missing >= 2 THEN 'unknown'
            ELSE status
        END,
        active = CASE
            WHEN consecutive_scrapes_missing >= 2 THEN false
            ELSE active
        END
    FROM previous
    WHERE animals.id = previous.id
    -- Repeated so a row another run marked seen meanwhile is rechecked and skipped
    AND (last_seen_at IS NULL OR last_seen_at < %(session)s)
    AND status NOT IN ('adopted', 'reserved')
    RETURNING animals.id, previous.was_active AND NOT animals.active AS retired
"""

# How many dogs a rescue usually has: (count, number of runs it rests on).
# The average of its last runs, but never more than the best of the last three,
# so a lasting drop becomes the new normal after three runs (#856). Warning runs
# count, because every run after a real drop is one.
_USUAL_COUNT_SQL = """
    SELECT LEAST(AVG(dogs_found), MAX(dogs_found) FILTER (WHERE runs_ago <= 3)), COUNT(*)
    FROM (
        SELECT dogs_found, ROW_NUMBER() OVER (ORDER BY started_at DESC, id DESC) AS runs_ago
        FROM scrape_logs
        WHERE organization_id = %s
        AND status IN ('success', 'warning')
        AND dogs_found > 0
        ORDER BY started_at DESC, id DESC
        LIMIT %s
    ) recent_scrapes
"""


class SessionManager:
    """Service for session management and stale data detection extracted from BaseScraper."""

    def __init__(
        self,
        connection_pool: ConnectionPoolService,
        organization_id: int,
        skip_existing_animals: bool = False,
        logger: logging.Logger | None = None,
    ):
        self.connection_pool = connection_pool
        self.organization_id = organization_id
        self.skip_existing_animals = skip_existing_animals
        self.logger = logger or logging.getLogger(__name__)
        self.current_scrape_session: datetime | None = None
        self.found_external_ids: set[str] = set()
        # Animals that were inactive and are live again this run. Their
        # detail pages cache a noindex plus a retirement banner, so they
        # need purging even when the scraped data itself is unchanged.
        self.reactivated_animal_ids: list[int] = []
        # The reverse: animals stale detection retired this run. Their cached
        # pages still offer a live, indexable listing until purged (#735).
        self.retired_animal_ids: list[int] = []

    def start_scrape_session(self) -> bool:
        """Start a new scrape session for tracking stale data.

        Returns:
            True if successful, False otherwise
        """
        try:
            self.current_scrape_session = datetime.now()
            self.found_external_ids = set()
            self.logger.info(f"Started scrape session at {self.current_scrape_session}")
            return True
        except Exception as e:
            self.logger.error(f"Error starting scrape session: {e}")
            return False

    def record_found_animal(self, external_id: str) -> None:
        """Record that an animal with given external_id was found during this scrape.

        This is used by mark_found_animals_as_seen() to only mark animals
        that were actually found by the scraper, not all available animals.

        Args:
            external_id: The external_id of the animal found during scraping
        """
        if external_id:
            self.found_external_ids.add(external_id)

    def get_found_external_ids_count(self) -> int:
        """Get the count of external IDs recorded as found in this session.

        Returns:
            Number of unique external IDs found
        """
        return len(self.found_external_ids)

    def _record_if_reactivated(self, cursor, animal_id: int) -> None:
        """Note an animal that has just come back from inactive.

        Its cached detail page carries a noindex and a retirement banner, so it
        needs invalidating even when the scraped fields are unchanged.
        """
        # Bookkeeping only. Marking the animal as seen is the operation that
        # matters; a failure to read the previous flag must never fail it.
        try:
            row = cursor.fetchone()
            was_active = row["was_active"] if isinstance(row, dict) else row[0]
        except (TypeError, KeyError, IndexError) as e:
            self.logger.debug(f"Could not read previous active flag for {animal_id}: {e}")
            return

        if was_active is False and animal_id not in self.reactivated_animal_ids:
            self.reactivated_animal_ids.append(animal_id)

    def _record_retired(self, cursor) -> None:
        """Note the animals _STALE_UPDATE_SQL just flipped to inactive."""
        # Bookkeeping only, like _record_if_reactivated: the stale update has
        # run and must commit even if its result rows can't be read.
        try:
            for row in cursor.fetchall():
                animal_id, retired = (row["id"], row["retired"]) if isinstance(row, dict) else (row[0], row[1])
                if retired and animal_id not in self.retired_animal_ids:
                    self.retired_animal_ids.append(animal_id)
        except Exception as e:
            self.logger.warning(f"Could not read retired animals, so their pages won't be purged: {e}")

    def mark_animal_as_seen(self, animal_id: int) -> bool:
        """Mark an animal as seen in the current scrape session.

        Args:
            animal_id: ID of the animal to mark as seen

        Returns:
            True if successful, False otherwise
        """
        if not self.current_scrape_session:
            self.logger.warning("No active scrape session when marking animal as seen")
            return False

        try:
            with self.connection_pool.get_connection_context() as conn, conn.cursor() as cursor:
                cursor.execute(
                    """
                    WITH previous AS (
                        SELECT active FROM animals WHERE id = %s
                    )
                    UPDATE animals
                    SET last_seen_at = %s,
                        consecutive_scrapes_missing = 0,
                        availability_confidence = 'high',
                        active = true
                    FROM previous
                    WHERE animals.id = %s
                    RETURNING previous.active AS was_active
                    """,
                    (animal_id, self.current_scrape_session, animal_id),
                )
                self._record_if_reactivated(cursor, animal_id)
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"Error marking animal as seen: {e}")
            return False

    def update_stale_data_detection(self) -> bool:
        """Update stale data detection for animals not seen in current scrape.

        Returns:
            True if successful, False otherwise
        """
        if not self.current_scrape_session:
            self.logger.warning("No active scrape session for stale data detection")
            return False

        try:
            with self.connection_pool.get_connection_context() as conn, conn.cursor() as cursor:
                cursor.execute(_STALE_UPDATE_SQL, {"org": self.organization_id, "session": self.current_scrape_session})
                rows_affected = cursor.rowcount
                self._record_retired(cursor)
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error updating stale data detection: {e}")
            return False
        self.logger.info(f"Updated stale data detection for {rows_affected} animals")
        return True

    def mark_found_animals_as_seen(self) -> int | None:
        """Mark every available animal the rescue's site listed this run as seen.

        A dog the site lists is not stale, whatever happened to it afterwards:
        skipped as existing, rejected by the validator, or failed to save
        (#558). Only external_ids recorded via record_found_animal() count, so
        dogs the scraper didn't find still go stale, and dogs the save loop
        already marked this session aren't written twice. Dogs stale detection has
        already retired (status 'unknown') stay so; only a successful save
        brings one back.

        Returns:
            Number of animals marked as seen, or None if the update failed, in
            which case stale detection must not run
        """
        if not self.current_scrape_session:
            return 0

        if not self.found_external_ids:
            self.logger.info("No external IDs recorded as found - skipping mark_found_animals_as_seen")
            return 0

        try:
            with self.connection_pool.get_connection_context() as conn, conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE animals
                    SET last_seen_at = %s,
                        consecutive_scrapes_missing = 0,
                        availability_confidence = 'high',
                        active = true
                    WHERE organization_id = %s
                    AND status = 'available'
                    AND external_id = ANY(%s)
                    AND (last_seen_at IS NULL OR last_seen_at < %s)
                    """,
                    (self.current_scrape_session, self.organization_id, list(self.found_external_ids), self.current_scrape_session),
                )
                rows_affected = cursor.rowcount
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error marking found animals as seen: {e}")
            return None

        if rows_affected > 0:
            self.logger.info(f"Marked {rows_affected} actually-found animals as seen (from {len(self.found_external_ids)} found external IDs)")
        return rows_affected

    def get_historical_average_dogs_found(
        self,
        limit: int = 9,
        minimum_historical_scrapes: int = 3,
    ) -> float | None:
        """How many dogs this rescue usually has, from its last `limit` runs (see _USUAL_COUNT_SQL).

        Returns None in all failure modes — no baseline, insufficient history
        or DB error — and logs at error level so the miss
        stays visible. Callers (observability plumbing) must treat None as
        "skip the alert", never as "re-raise". This matches the error contract
        of its sibling `detect_partial_failure`.
        """
        try:
            result = self._usual_count(limit)
        except Exception as e:
            self.logger.error(f"Failed to fetch historical average: {e}")
            return None

        if not result or result[0] is None or result[1] < minimum_historical_scrapes:
            return None
        return float(result[0])

    def get_historical_share(self, part: str, whole: str, limit: int = 9, minimum_runs: int = 3) -> float | None:
        """sum(part) / sum(whole) over the last `limit` successful runs that recorded both (#628).

        Reads the detailed_metrics a scraper adds with run_metrics. None when
        there are fewer than `minimum_runs` such runs or the lookup fails, which
        callers treat as "skip the alert", as for get_historical_average_dogs_found.
        """
        query = """
            SELECT SUM((detailed_metrics->>%s)::numeric) / NULLIF(SUM((detailed_metrics->>%s)::numeric), 0), COUNT(*)
            FROM (
                SELECT detailed_metrics FROM scrape_logs
                WHERE organization_id = %s AND status = 'success'
                  AND detailed_metrics ? %s AND detailed_metrics ? %s
                ORDER BY started_at DESC
                LIMIT %s
            ) recent
        """
        params = (part, whole, self.organization_id, part, whole, limit)
        try:
            with self.connection_pool.get_connection_context() as conn, conn.cursor() as cursor:
                cursor.execute(query, params)
                result = cursor.fetchone()
        except Exception as e:
            self.logger.error(f"Failed to fetch historical share of {part}: {e}")
            return None

        if not result or result[0] is None or result[1] < minimum_runs:
            return None
        return float(result[0])

    def detect_partial_failure(
        self,
        animals_found: int,
        threshold_percentage: float = 0.5,
        absolute_minimum: int = 3,
        minimum_historical_scrapes: int = 3,
        total_animals_before_filter: int = 0,
        total_animals_skipped: int = 0,
    ) -> bool:
        """Enhanced partial failure detection with absolute minimums and better error handling.

        Args:
            animals_found: Number of animals found in current scrape
            threshold_percentage: Minimum percentage of historical average to consider normal
            absolute_minimum: Absolute minimum count below which failure is assumed
            minimum_historical_scrapes: Minimum historical scrapes needed for reliable comparison
            total_animals_before_filter: Total animals before skip_existing_animals filtering
            total_animals_skipped: Number of animals skipped

        Returns:
            True if potential partial failure detected, False otherwise
        """
        # First check for catastrophic failure
        if self._detect_catastrophic_failure(
            animals_found,
            absolute_minimum,
            total_animals_before_filter,
            total_animals_skipped,
        ):
            return True

        try:
            result = self._usual_count(minimum_historical_scrapes * 3)
        except Exception as e:
            self.logger.error(f"Error detecting partial failure: {e}")
            # Default to safe mode - assume potential failure to prevent data loss
            return True

        return self._evaluate_partial_failure(
            result,
            animals_found,
            threshold_percentage,
            absolute_minimum,
            minimum_historical_scrapes,
            total_animals_before_filter,
            total_animals_skipped,
        )

    def _usual_count(self, limit: int) -> tuple:
        """The row of _USUAL_COUNT_SQL over the last `limit` runs."""
        with self.connection_pool.get_connection_context() as conn, conn.cursor() as cursor:
            cursor.execute(_USUAL_COUNT_SQL, (self.organization_id, limit))
            return cursor.fetchone()

    def _evaluate_partial_failure(
        self,
        result,
        animals_found,
        threshold_percentage,
        absolute_minimum,
        minimum_historical_scrapes,
        total_animals_before_filter,
        total_animals_skipped,
    ):
        """Evaluate partial failure based on database query result (pure function).

        Args:
            result: Database query result (avg, count)
            animals_found: Number of animals found in current scrape
            threshold_percentage: Minimum percentage of historical average
            absolute_minimum: Absolute minimum count
            minimum_historical_scrapes: Minimum historical scrapes needed
            total_animals_before_filter: Total animals before filtering
            total_animals_skipped: Number of animals skipped

        Returns:
            True if partial failure detected, False otherwise
        """
        try:
            if not result or not result[0] or (len(result) > 1 and result[1] < minimum_historical_scrapes):
                # No historical data or insufficient data - use absolute minimum
                scrape_count = result[1] if (result and len(result) > 1) else 0
                self.logger.info(f"Insufficient historical data for organization_id {self.organization_id} ({scrape_count} scrapes). Using absolute minimum threshold.")

                # Check if low count is due to skip_existing_animals filtering (for new organizations)
                if self.skip_existing_animals and animals_found == 0 and total_animals_before_filter > 0:
                    self.logger.info(
                        f"Zero animals after skip_existing_animals filtering is normal behavior for new organization "
                        f"({total_animals_before_filter} found before filtering, {total_animals_skipped} skipped). "
                        f"Not considering this a partial failure."
                    )
                    return False

                if animals_found < absolute_minimum:
                    # Also check skip_existing_animals for counts below absolute minimum
                    if self.skip_existing_animals and total_animals_before_filter >= absolute_minimum:
                        self.logger.info(
                            f"Only {animals_found} animals to process after skip_existing_animals filtering for new organization, "
                            f"but {total_animals_before_filter} were found before filtering. This is normal behavior."
                        )
                        return False

                    self.logger.warning(f"Potential failure detected: {animals_found} animals found (below absolute minimum of {absolute_minimum}) for new organization")
                    return True
                return False

            historical_average = float(result[0])
            percentage_threshold = historical_average * threshold_percentage

            # Use the higher of percentage threshold or absolute minimum
            effective_threshold = max(percentage_threshold, absolute_minimum)

            # Check if low count is due to skip_existing_animals filtering
            if self.skip_existing_animals and animals_found == 0 and total_animals_before_filter > 0:
                self.logger.info(
                    f"Zero animals after skip_existing_animals filtering is normal behavior "
                    f"({total_animals_before_filter} found before filtering, {total_animals_skipped} skipped). "
                    f"Not considering this a partial failure."
                )
                return False

            is_partial_failure = animals_found < effective_threshold

            if is_partial_failure:
                self.logger.warning(
                    f"Potential partial failure detected: found {animals_found} animals "
                    f"(historical avg: {historical_average:.1f}, percentage threshold: {percentage_threshold:.1f}, "
                    f"absolute minimum: {absolute_minimum}, effective threshold: {effective_threshold:.1f})"
                )

            return is_partial_failure

        except Exception as e:
            self.logger.error(f"Error detecting partial failure: {e}")
            # Default to safe mode - assume potential failure to prevent data loss
            return True

    def _detect_catastrophic_failure(
        self,
        animals_found: int,
        absolute_minimum: int = 3,
        total_animals_before_filter: int = 0,
        total_animals_skipped: int = 0,
    ) -> bool:
        """Detect catastrophic scraper failures (zero or extremely low animal counts).

        This method detects complete scraper failures or situations where the count
        is so low that it's almost certainly a system error rather than reality.

        IMPORTANT: Considers skip_existing_animals filtering to avoid false positives.

        Args:
            animals_found: Number of animals found in current scrape (after filtering)
            absolute_minimum: Absolute minimum count below which failure is assumed
            total_animals_before_filter: Total animals before filtering
            total_animals_skipped: Number of animals skipped

        Returns:
            True if catastrophic failure detected, False otherwise
        """
        # Handle invalid inputs
        if animals_found < 0:
            self.logger.error(f"Invalid negative animal count: {animals_found} for organization_id {self.organization_id}")
            return True

        # If skip_existing_animals is enabled and we found animals before filtering,
        # then zero animals after filtering is normal behavior, not a failure
        if animals_found == 0 and self.skip_existing_animals and total_animals_before_filter > 0:
            self.logger.info(f"Zero animals to process after skip_existing_animals filtering ({total_animals_skipped} skipped). This is normal behavior, not a failure.")
            return False

        # Zero animals is catastrophic only if we didn't find any before filtering either
        if animals_found == 0:
            # If we found animals before filtering but zero after, that's normal for skip_existing_animals
            if self.skip_existing_animals and total_animals_before_filter > 0:
                self.logger.info(
                    f"Zero animals to process after skip_existing_animals filtering "
                    f"({total_animals_before_filter} found before filtering, {total_animals_skipped} skipped). "
                    f"This is normal behavior, not a failure."
                )
                return False

            # Zero animals with no skip filtering or zero before filtering = catastrophic
            self.logger.warning(f"Catastrophic failure detected: Zero animals found for organization_id {self.organization_id}. This indicates complete scraper failure or website unavailability.")
            return True

        # Check against absolute minimum threshold
        if animals_found < absolute_minimum:
            # If we have skip_existing_animals enabled, check before filtering count
            if self.skip_existing_animals and total_animals_before_filter >= absolute_minimum:
                self.logger.info(
                    f"Only {animals_found} animals to process after skip_existing_animals filtering, but {total_animals_before_filter} were found before filtering. This is normal behavior."
                )
                return False

            self.logger.warning(
                f"Catastrophic failure detected: Only {animals_found} animals found for organization_id {self.organization_id} "
                f"(below absolute minimum of {absolute_minimum}). This likely indicates scraper malfunction."
            )
            return True

        return False
