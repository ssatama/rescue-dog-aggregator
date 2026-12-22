"""Slugs, language and null bytes: what a dog's row needs beyond its scraped values."""

import json
import logging
import time
from typing import Any

from utils.slug_generator import generate_unique_animal_slug

logger = logging.getLogger(__name__)


def generate_temp_slug(animal_data: dict[str, Any], standardized_breed: str | None, conn: Any) -> str:
    """Generate temporary slug before animal ID is available.

    Args:
        animal_data: Raw animal data
        standardized_breed: Standardized breed name
        conn: Database connection for uniqueness check

    Returns:
        Temporary slug ending with '-temp'
    """
    try:
        temp_slug = generate_unique_animal_slug(
            name=animal_data.get("name"),
            breed=animal_data.get("breed"),
            standardized_breed=standardized_breed,
            animal_id=None,
            connection=conn,
        )
        return f"{temp_slug}-temp"
    except Exception as e:
        logger.error(f"Failed to generate temp slug for animal: {e}")
        fallback_slug = f"animal-{animal_data.get('external_id', str(int(time.time())))}-temp"
        return fallback_slug[:250]


def update_to_final_slug(
    cursor: Any,
    animal_id: int,
    animal_data: dict[str, Any],
    standardized_breed: str | None,
    conn: Any,
    log: logging.Logger,
) -> None:
    """Update animal with final slug containing ID.

    Args:
        cursor: Database cursor
        animal_id: Newly created animal ID
        animal_data: Raw animal data
        standardized_breed: Standardized breed name
        conn: Database connection for uniqueness check
        log: Logger instance
    """
    try:
        final_slug = generate_unique_animal_slug(
            name=animal_data.get("name"),
            breed=animal_data.get("breed"),
            standardized_breed=standardized_breed,
            animal_id=animal_id,
            connection=conn,
        )
        cursor.execute("UPDATE animals SET slug = %s WHERE id = %s", (final_slug, animal_id))
        log.debug(f"Updated animal {animal_id} slug from temp to final: {final_slug}")
    except Exception as e:
        log.error(f"Failed to update final slug for animal {animal_id}: {e}")


def sanitize_properties(properties: dict | None) -> str | None:
    """Properties as JSON text without null bytes, or None."""
    return None if properties is None else json.dumps(sanitize_for_postgres(properties))


def sanitize_for_postgres(value: Any) -> Any:
    """Remove null bytes from strings that PostgreSQL cannot store."""
    if isinstance(value, str):
        return value.replace("\x00", "").replace("\u0000", "")
    if isinstance(value, dict):
        return {k: sanitize_for_postgres(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize_for_postgres(item) for item in value]
    return value


def detect_language(animal_data: dict[str, Any]) -> str:
    """The language of a dog's name, breed and age text, defaulting to English."""
    # `or ''` throughout: a NULL column arrives present-and-None, so a get()
    # default never fires and the literal "None" would be fed to langdetect.
    text = f"{animal_data.get('name') or ''} {animal_data.get('breed') or ''} {animal_data.get('age_text') or ''}"
    try:
        from langdetect import DetectorFactory, detect

        DetectorFactory.seed = 0
        if not text or len(text.strip()) < 10:
            return "en"
        return detect(text)
    except Exception as e:
        logger.warning(f"Language detection failed, defaulting to English: {e}")
        return "en"
