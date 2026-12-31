"""Animal data validation service."""

import html
import logging
import unicodedata
from typing import Any

from scrapers.validation.constants import (
    ERROR_PATTERNS,
    GIFT_CARD_PATTERNS,
    KNOWN_ORG_PREFIXES,
    MAX_DIGIT_RATIO,
    MIN_NAME_LENGTH,
    PRICE_PATTERN,
    PROMO_KEYWORDS_PATTERN,
    SKU_PATTERN,
)
from scrapers.validation.location_cleaner import locate
from scrapers.validation.name_cleaner import clean_name
from utils.contact_details import without_contact_details


class AnimalValidator:
    """Validates and normalizes animal data for scrapers."""

    def __init__(self, logger: logging.Logger | None = None, service_regions: list[str] | None = None, base_country: str | None = None):
        self.logger = logger or logging.getLogger(__name__)
        # The rescue's, for the country each dog is in (#702)
        self.service_regions = service_regions or []
        self.base_country = base_country

    def is_valid_name(self, name: str) -> bool:
        """Check if animal name is valid.

        Returns True if valid, False if invalid.
        This is the inverse of the old _is_invalid_name method.
        """
        return not self._is_invalid_name(name)

    def _is_invalid_name(self, name: str) -> bool:
        """Check if extracted name indicates a scraping error or invalid data.

        Internal method - use is_valid_name() for public API.
        """
        if not name or not isinstance(name, str):
            return True

        if name.strip().isdigit():
            return True

        digit_count = sum(c.isdigit() for c in name)
        alpha_count = sum(c.isalpha() for c in name)
        if digit_count > 0 and alpha_count > 0:
            digit_ratio = digit_count / len(name)
            if digit_ratio > MAX_DIGIT_RATIO:
                return True

        if len(name.strip()) < MIN_NAME_LENGTH:
            return True

        name_normalized = name.lower().strip()
        name_normalized = name_normalized.replace("'", "").replace("'", "").replace("`", "")

        if any(pattern in name_normalized for pattern in ERROR_PATTERNS):
            return True

        if any(pattern in name_normalized for pattern in GIFT_CARD_PATTERNS):
            return True

        if "http://" in name_normalized or "https://" in name_normalized or "www." in name_normalized:
            return True

        if PRICE_PATTERN.search(name):
            return True

        if SKU_PATTERN.match(name.strip()):
            return True

        if PROMO_KEYWORDS_PATTERN.match(name.strip()):
            return True

        return False

    def normalize_name(self, name: str) -> str:
        """Normalize animal name by fixing encoding issues and HTML entities."""
        if not name or not isinstance(name, str):
            return name

        name = html.unescape(name)

        try:
            if "Ã" in name:
                name = name.encode("latin1").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            pass

        name = unicodedata.normalize("NFC", name)
        name = name.strip()

        return name

    def rejection_reason(self, animal_data: dict[str, Any]) -> str | None:
        """Why validate_animal_data would reject this dog, or None if it would not.

        One of "missing_field", "invalid_name", "no_image" or "no_details", so a run can
        count its rejections by cause.
        """
        if not animal_data or not isinstance(animal_data, dict):
            return "missing_field"
        if any(not animal_data.get(field) for field in ("name", "external_id", "adoption_url")):
            return "missing_field"
        if self._is_invalid_name(self.normalize_name(animal_data["name"])):
            return "invalid_name"
        if not animal_data.get("primary_image_url"):
            return "no_image"
        if self._has_no_details(animal_data):
            return "no_details"
        return None

    @staticmethod
    def _has_no_details(animal_data: dict[str, Any]) -> bool:
        """No sex, no age and no story: the page wasn't understood, usually because the site changed.

        Saved, the dog would stay blank for good, because stored dogs are
        skipped later. Rejected, it is tried again on the next run (#862).
        """
        story = (animal_data.get("properties") or {}).get("description")
        return not any([animal_data.get("sex"), story, *(animal_data.get(key) for key in ("age", "age_text", "age_min_months", "date_of_birth"))])

    def validate_animal_data(self, animal_data: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """Validate animal data dictionary for required fields and invalid names.

        Returns (is_valid, normalized_data) tuple.
        The normalized_data contains the updated name if normalization was applied.
        """
        if not animal_data or not isinstance(animal_data, dict):
            return False, animal_data

        required_fields = ["name", "external_id", "adoption_url"]
        for field in required_fields:
            if not animal_data.get(field):
                return False, animal_data

        name = animal_data.get("name", "")
        normalized_name = self.normalize_name(name)

        if self._is_invalid_name(normalized_name):
            self.logger.warning(f"Rejecting animal with invalid name: {name}")
            return False, animal_data

        result_data = animal_data.copy()
        display_name, overlooked = clean_name(normalized_name, animal_data.get("breed"))
        result_data["name"] = display_name
        if display_name != normalized_name or overlooked:
            properties = dict(animal_data.get("properties") or {})
            # Scrapers that already strip their own labels set raw_name first.
            properties.setdefault("raw_name", normalized_name)
            if overlooked:
                properties["overlooked"] = True
            result_data["properties"] = properties
        normalized_name = display_name

        properties = result_data.get("properties") or {}
        # Here, before both the database and the profiling queue get the dog
        cleaned = without_contact_details(locate(properties, self.service_regions, self.base_country))
        if cleaned != properties:
            result_data["properties"] = cleaned

        primary_image_url = animal_data.get("primary_image_url")
        if primary_image_url == "":
            self.logger.error(f"Rejecting animal '{normalized_name}' (ID: {animal_data.get('external_id')}) with empty image URL")
            return False, result_data

        if primary_image_url is None:
            self.logger.warning(f"Skipping animal '{normalized_name}' (ID: {animal_data.get('external_id')}) - no valid image URL found")
            return False, result_data

        if self._has_no_details(animal_data):
            self.logger.warning(f"Skipping animal '{normalized_name}' (ID: {animal_data.get('external_id')}) - no sex, age or story found on its page")
            return False, result_data

        return True, result_data

    def validate_external_id(self, external_id: str, org_config_id: str | None = None) -> bool:
        """Validate that external_id follows organization prefix pattern.

        Returns True if valid or if validation can't be performed.
        Logs a warning if the pattern doesn't match but doesn't fail.
        """
        if not external_id:
            return True

        has_prefix = any(external_id.startswith(prefix) for prefix in KNOWN_ORG_PREFIXES)
        is_numeric = external_id.isdigit()

        is_tierschutzverein_pattern = org_config_id == "tierschutzverein-europa" and "-" in external_id and len(external_id) > 10

        if not has_prefix and not is_numeric and not is_tierschutzverein_pattern:
            self.logger.warning(
                f"External ID '{external_id}' does not follow organization prefix pattern. "
                f"This may cause collisions with other organizations. "
                f"Consider using a prefix like 'org-' to ensure uniqueness."
            )

        return True
