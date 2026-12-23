"""What a scrape reads and writes: dogs and scrape logs.

Every method takes a connection from the pool and gives it back. The pool rolls
back what wasn't committed, so a failure costs that one call.
"""

import json
import logging
from contextlib import AbstractContextManager
from datetime import date, datetime
from typing import Any

from psycopg2.extras import RealDictCursor

from services.animal_data_preparation import (
    detect_language,
    generate_temp_slug,
    sanitize_for_postgres,
    update_to_final_slug,
)
from services.connection_pool import ConnectionPoolService
from utils.birth_dates import age_columns
from utils.slug_generator import fetch_slugs_by_ids
from utils.standardization import standardize_breed, standardize_size_value


def _as_float(value: object) -> float | None:
    """Compare confidences numerically; the column used to hold text."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _images_json(images: list[dict[str, Any]] | None) -> str | None:
    """The gallery as stable JSON, for both writing and change detection."""
    return json.dumps(images, sort_keys=True) if images else None


def scraped_columns(animal_data: dict[str, Any], stored: dict[str, Any] | None = None, today: date | None = None) -> dict[str, Any]:
    """The columns a scraped dog fills, and their values: what create_animal and update_animal both write.

    stored: the saved row's age columns and created_at, so an unchanged age
    keeps its anchor (utils/birth_dates.resolve_age).

    Pure, so a dry run (management/backfill_commands.py plan) can show what a
    save would write without writing it.
    """
    # Unified standardization fields if available, the old logic otherwise
    standardized_breed, breed_group, _ = standardize_breed(animal_data.get("breed") or "")
    age = age_columns(animal_data, today, stored)

    columns = {
        "name": animal_data.get("name"),
        "breed": animal_data.get("breed"),
        "breed_raw": animal_data.get("breed_raw") or animal_data.get("breed"),
        "standardized_breed": animal_data.get("standardized_breed") or standardized_breed,
        "breed_group": animal_data.get("breed_category") or breed_group,
        "age_text": animal_data.get("age_text"),
        "age_min_months": age.age_min_months,
        "age_max_months": age.age_max_months,
        "birth_date_min": age.birth_date_min,
        "birth_date_max": age.birth_date_max,
        "age_observed_at": age.age_observed_at,
        "sex": animal_data.get("sex"),
        "status": animal_data.get("status", "available"),
        # `size` is only ever the rescue's own; a breed estimate lives in
        # standardized_size, labelled by properties.size_source (#568)
        "size": animal_data.get("size"),
        "standardized_size": animal_data.get("standardized_size") or standardize_size_value(animal_data.get("size")),
        "properties": _properties_json(animal_data.get("properties")),
        "breed_type": animal_data.get("breed_type"),
        "primary_breed": animal_data.get("primary_breed"),
        "secondary_breed": animal_data.get("secondary_breed"),
        "breed_slug": animal_data.get("breed_slug"),
        "breed_confidence": animal_data.get("breed_confidence"),
        "primary_image_url": animal_data.get("primary_image_url"),
        "original_image_url": animal_data.get("original_image_url"),
        "adoption_url": animal_data.get("adoption_url"),
    }
    # No "images" key means the gallery step had nothing new: the stored gallery stays
    if "images" in animal_data:
        columns["images"] = _images_json(animal_data["images"])
    return columns


def _properties_json(properties: dict[str, Any] | None) -> str | None:
    """Properties as stable JSON, for both writing and change detection."""
    return json.dumps(sanitize_for_postgres(properties), sort_keys=True) if properties else None


# How a stored value and a scraped one are made comparable
_COMPARABLE = {"properties": _properties_json, "images": _images_json, "breed_confidence": _as_float}
_AS_JSON = ("properties", "images")
OUR_PHOTOS = "images.rescuedogs.me"
# Written, but no reason to write: they only change together with the breed or the photo
_NOT_COMPARED = ("breed_group", "original_image_url")


def _changed(new: dict[str, Any], stored: dict[str, Any]) -> bool:
    """Whether a scrape found anything the stored row doesn't have."""
    for column, value in new.items():
        if column in _NOT_COMPARED:
            continue
        normalize = _COMPARABLE.get(column, lambda v: v)
        # New JSON columns are already text; the stored ones come back parsed
        if (value if column in _AS_JSON else normalize(value)) != normalize(stored[column]):
            return True
    return False


def _just_seen(now: datetime) -> dict[str, Any]:
    """The bookkeeping columns of a dog the site lists right now."""
    return {"updated_at": now, "last_scraped_at": now, "last_seen_at": now, "consecutive_scrapes_missing": 0, "availability_confidence": "high"}


# What update_animal reads: every column scraped_columns can write, plus the age's anchor
_STORED_COLUMNS = (*scraped_columns({"images": None}), "created_at")


def _keep_stored_photo(columns: dict[str, Any], stored: dict[str, Any]) -> dict[str, Any]:
    """A new main photo that couldn't be fetched must not replace the one we have.

    It arrives as the rescue's own URL. Keeping the old source URL too makes
    the next run see the new photo as new, and fetch it again.
    """
    new, old = columns["primary_image_url"], stored["primary_image_url"]
    if new and OUR_PHOTOS not in new and OUR_PHOTOS in (old or ""):
        return columns | {"primary_image_url": old, "original_image_url": stored["original_image_url"]}
    return columns


class DatabaseService:
    """What a scrape reads and writes, through the connection pool."""

    def __init__(self, connection_pool: ConnectionPoolService, logger: logging.Logger | None = None):
        self.connection_pool = connection_pool
        self.logger = logger or logging.getLogger(__name__)

    def connection(self) -> AbstractContextManager[Any]:
        """A pooled connection, also for a scraper's own queries (image dedup, adoption checks).

        Hold it for a query, not for an upload or a web request.
        """
        return self.connection_pool.get_connection_context()

    def get_existing_animal(self, external_id: str, organization_id: int) -> tuple | None:
        """Check if an animal already exists in the database.

        Args:
            external_id: External ID of the animal
            organization_id: Organization ID

        Returns:
            Tuple of (id, name, updated_at) if found, None otherwise
        """
        try:
            with self.connection() as conn, conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id, name, updated_at FROM animals WHERE external_id = %s AND organization_id = %s",
                    (external_id, organization_id),
                )
                return cursor.fetchone()
        except Exception as e:
            self.logger.error(f"Error checking existing animal: {e}")
            return None

    def get_images_by_external_id(self, organization_id: int) -> dict[str, list[dict[str, Any]]]:
        """Every stored photo gallery for one rescue, keyed by external_id."""
        try:
            with self.connection() as conn, conn.cursor() as cursor:
                cursor.execute(
                    "SELECT external_id, images FROM animals WHERE organization_id = %s AND images IS NOT NULL",
                    (organization_id,),
                )
                return dict(cursor.fetchall())
        except Exception as e:
            self.logger.error(f"Error reading stored galleries for organization {organization_id}: {e}")
            return {}

    def create_animal(self, animal_data: dict[str, Any]) -> tuple[int | None, str]:
        """Create a new animal in the database.

        Args:
            animal_data: Dictionary containing animal information

        Returns:
            Tuple of (animal_id, "added") if successful, (None, "error") if failed
        """
        now = datetime.now()
        columns = scraped_columns(animal_data)
        try:
            with self.connection() as conn, conn.cursor() as cursor:
                row = columns | {
                    "organization_id": animal_data.get("organization_id"),
                    "animal_type": animal_data.get("animal_type", "dog"),
                    "external_id": animal_data.get("external_id"),
                    "language": detect_language(animal_data),
                    # The final slug holds the id, which exists only after the insert
                    "slug": generate_temp_slug(animal_data, columns["standardized_breed"], conn),
                    "created_at": now,
                    "active": True,
                    **_just_seen(now),
                }
                cursor.execute(f"INSERT INTO animals ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))}) RETURNING id", tuple(row.values()))
                animal_id = cursor.fetchone()[0]
                update_to_final_slug(cursor, animal_id, animal_data, columns["standardized_breed"], conn, self.logger)
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error creating animal: {e}")
            return None, "error"

        self.logger.info(f"Created new animal with ID {animal_id}: {animal_data.get('name')}")
        return animal_id, "added"

    def update_animal(self, animal_id: int, animal_data: dict[str, Any]) -> tuple[int | None, str]:
        """Update an existing animal in the database.

        Args:
            animal_id: ID of the animal to update
            animal_data: Dictionary containing new animal information

        Returns:
            Tuple of (animal_id, action) where action is "updated" or "no_change"
        """
        try:
            with self.connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute(f"SELECT {', '.join(_STORED_COLUMNS)} FROM animals WHERE id = %s", (animal_id,))
                stored = cursor.fetchone()
                if not stored:
                    return None, "error"

                columns = _keep_stored_photo(scraped_columns(animal_data, stored=stored), stored)
                if not _changed(columns, stored):
                    return animal_id, "no_change"

                row = columns | {"active": columns["status"] == "available", **_just_seen(datetime.now())}
                cursor.execute(f"UPDATE animals SET {', '.join(f'{column} = %s' for column in row)} WHERE id = %s", (*row.values(), animal_id))
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error updating animal {animal_id}: {e}")
            return None, "error"

        self.logger.info(f"Updated animal with ID {animal_id}: {animal_data.get('name')}")
        return animal_id, "updated"

    def create_scrape_log(self, organization_id: int) -> int | None:
        """Create a new entry in the scrape_logs table.

        Args:
            organization_id: Organization ID for the scrape

        Returns:
            Scrape log ID if successful, None if failed
        """
        try:
            with self.connection() as conn, conn.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO scrape_logs (organization_id, started_at, status) VALUES (%s, %s, %s) RETURNING id",
                    (organization_id, datetime.now(), "running"),
                )
                scrape_log_id = cursor.fetchone()[0]
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error creating scrape log: {e}")
            return None
        self.logger.info(f"Created scrape log with ID: {scrape_log_id}")
        return scrape_log_id

    def complete_scrape_log(
        self,
        scrape_log_id: int,
        status: str,
        animals_found: int = 0,
        animals_added: int = 0,
        animals_updated: int = 0,
        error_message: str | None = None,
        detailed_metrics: dict[str, Any] | None = None,
        duration_seconds: float | None = None,
        data_quality_score: float | None = None,
    ) -> bool:
        """Update the scrape log with completion information.

        Args:
            scrape_log_id: ID of the scrape log to update
            status: Final status of the scrape
            animals_found: Number of animals found
            animals_added: Number of animals added
            animals_updated: Number of animals updated
            error_message: Optional error message
            detailed_metrics: Optional detailed metrics as JSONB
            duration_seconds: Optional scrape duration in seconds
            data_quality_score: Optional data quality score (0.0-1.0)

        Returns:
            True if successful, False otherwise. Without this write the row stays "running".
        """
        sql = """
            UPDATE scrape_logs
            SET completed_at = %s, status = %s,
                dogs_found = %s, dogs_added = %s, dogs_updated = %s,
                error_message = %s, detailed_metrics = %s,
                duration_seconds = %s, data_quality_score = %s
            WHERE id = %s
        """
        try:
            metrics_json = json.dumps(detailed_metrics) if detailed_metrics else None
        except (TypeError, ValueError) as e:
            # Close the row without its metrics rather than not at all
            self.logger.error(f"Scrape log {scrape_log_id} metrics are not JSON-serialisable, writing without them: {e}")
            metrics_json = None
        params = (
            datetime.now(),
            status,
            animals_found,
            animals_added,
            animals_updated,
            error_message,
            metrics_json,
            duration_seconds,
            data_quality_score,
            scrape_log_id,
        )

        try:
            with self.connection() as conn, conn.cursor() as cursor:
                cursor.execute(sql, params)
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error updating scrape log: {e}")
            return False
        self.logger.info(f"Updated scrape log {scrape_log_id} with status: {status}")
        return True

    def get_existing_external_ids(self, organization_id: int) -> set[str]:
        """Get external IDs of this organization's available animals that a skip-existing scrape may skip.

        A dog whose primary image never reached our CDN is left out, so the next scrape
        processes it again and retries the upload (#457). So is a dog without a
        photo gallery yet: galleries fill in, and failed ones retry, on normal runs (#487).
        So is a puppy whose size waits on its growing (properties.size_pending, #631).

        Args:
            organization_id: Organization ID

        Returns:
            Set of existing external IDs
        """
        try:
            with self.connection() as conn, conn.cursor() as cursor:
                cursor.execute(
                    "SELECT external_id FROM animals WHERE organization_id = %s AND status = 'available' AND primary_image_url LIKE 'https://images.rescuedogs.me/%%' AND images IS NOT NULL AND NOT COALESCE(properties, '{}') ? 'size_pending'",
                    (organization_id,),
                )
                return {row[0] for row in cursor.fetchall() if row[0]}
        except Exception as e:
            self.logger.error(f"Error getting existing external IDs: {e}")
            return set()

    def get_unprofiled_animals(self, organization_id: int) -> list[dict[str, Any]]:
        """This organization's available dogs that have no AI profile yet, oldest first.

        A dog is profiled in the run that adds it; one whose profile failed there
        (a timeout, an OpenRouter 429) is found here by a later run.

        Returns:
            The dogs as the profiler reads them. Empty on failure.
        """
        try:
            with self.connection() as conn, conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id, name, breed, age_text, properties, COALESCE((llm_processing_flags->>'profile_failed_runs')::int, 0) FROM animals WHERE organization_id = %s AND active = true AND status = 'available' AND availability_confidence = 'high' AND (dog_profiler_data IS NULL OR dog_profiler_data = '{}') ORDER BY created_at",
                    (organization_id,),
                )
                rows = cursor.fetchall()

            return [{"id": row[0], "name": row[1], "breed": row[2], "age_text": row[3], "properties": row[4] or {}, "profile_failed_runs": row[5]} for row in rows]
        except Exception as e:
            self.logger.error(f"Error getting unprofiled animals: {e}")
            return []

    def get_slugs_for_animals(self, animal_ids: list[int]) -> list[str]:
        """Resolve animal IDs to their detail-page slugs in one round trip.

        Backs scoped frontend cache invalidation: a scrape tracks the animal
        IDs it changed, but the Next.js detail pages are cache-tagged by slug.

        Args:
            animal_ids: Animal IDs to resolve

        Returns:
            Slugs for the given IDs, skipping any animal without one. Empty on
            failure — cache invalidation is best-effort and must never raise.
        """
        if not animal_ids:
            return []

        try:
            with self.connection() as conn:
                return fetch_slugs_by_ids(conn, animal_ids)
        except Exception as e:
            self.logger.error(f"Slug lookup failed: {e}")
            return []
