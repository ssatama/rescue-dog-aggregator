"""Breed, age and size standardization in one pass.

Breed facts come from utils/breed_registry.py.
"""

import re
from copy import deepcopy
from datetime import datetime
from functools import lru_cache
from typing import Any

from utils.breed_registry import BreedIdentity, resolve_breed
from utils.breed_utils import generate_breed_slug

MAX_DOG_AGE_MONTHS = 360


def _display_name(identity: BreedIdentity) -> str:
    """Human-readable breed label that still shows the cross relationship."""
    if identity.parents:
        # A designer breed already names the cross; "Cockapoo Cross" is wrong.
        return identity.primary
    if identity.secondary:
        return f"{identity.primary} x {identity.secondary}"
    return f"{identity.primary} Cross" if identity.is_cross else identity.primary


class UnifiedStandardizer:
    """Unified standardizer that handles breed, age, and size standardization in a single pass."""

    @lru_cache(maxsize=1000)
    def apply_full_standardization(
        self,
        breed: str | None = None,
        age: str | None = None,
        size: str | None = None,
    ) -> dict[str, Any]:
        """
        Apply full standardization to all three fields in a single pass.

        Args:
            breed: The breed string to standardize
            age: The age string to parse
            size: The size string to standardize

        Returns:
            Dictionary with standardized breed, age, and size information
        """
        breed_result = self._standardize_breed(breed)
        age_result = self._standardize_age(age)
        size_result = self._standardize_size(size, breed_result.get("size"))

        # Build result in the format expected by BaseScraper and tests
        primary_breed = breed_result.get("primary_breed") or breed_result.get("name")
        result = {
            # Breed fields
            "breed": breed_result.get("name"),
            "standardized_breed": breed_result.get("name"),  # Add standardized_breed for tests
            "breed_category": breed_result.get("group"),
            "breed_type": breed_result.get("breed_type", "purebred"),  # Add breed_type field
            "breed_confidence": breed_result.get("confidence", 0.0),  # Add breed_confidence field
            "primary_breed": primary_breed,
            "secondary_breed": breed_result.get("secondary_breed"),
            "breed_slug": breed_result.get("breed_slug") or (generate_breed_slug(primary_breed) if primary_breed else None),
            "standardization_confidence": breed_result.get("confidence", 0.0),
            # Age fields - preserve original and add ranges
            "age": age,  # Preserve original age field
            "age_text": age,  # Nullable end to end; an absent age stays absent
            "age_category": age_result.get("age_category"),
            "age_min_months": age_result.get("age_min_months"),
            "age_max_months": age_result.get("age_max_months"),
            # Size fields - preserve original and add standardized
            "size": size,  # Preserve original size field
            "standardized_size": size_result.get("category"),
            # "breed" when the size is the breed's typical one, not the rescue's (#568)
            "size_source": "breed" if size_result.get("source") == "breed_estimated" else None,
        }

        # Text that names no breed (none given, "Unknown", or one the registry
        # can't resolve): the breed fields stay empty, not "Unknown" (#568).
        # breed_raw keeps what the rescue wrote.
        if str(breed_result.get("name") or "").strip().lower() in ("", "unknown"):
            for key in ("breed", "standardized_breed", "breed_category", "breed_type", "primary_breed", "secondary_breed", "breed_slug", "breed_confidence"):
                result[key] = None

        # Return deep copy to prevent cache mutation
        return deepcopy(result)

    def apply_field_normalization(self, animal_data: dict[str, Any]) -> dict[str, Any]:
        """
        Apply field normalization including trimming, boolean conversion, and defaults.
        This method handles all the field cleaning that was in the legacy standardization.
        """
        if not animal_data:
            return animal_data

        result = animal_data.copy()

        # String field trimming and cleaning
        string_fields = [
            "name",
            "breed",
            "age",
            "size",
            "sex",
            "gender",
            "location",
            "description",
            "external_url",
            "external_id",
        ]
        for field in string_fields:
            if field in result and isinstance(result[field], str):
                result[field] = result[field].strip()
                # Clean empty strings to None for consistency
                if not result[field]:
                    result[field] = None

        # Boolean field normalization
        boolean_fields = ["neutered", "spayed", "vaccinated", "microchipped"]
        for field in boolean_fields:
            if field in result:
                result[field] = self._normalize_boolean(result[field])

        # Image URL cleaning (especially for PetsInTurkey Wix images)
        if "image" in result and result["image"]:
            result["image"] = self._clean_image_url(result["image"])

        # Set default values for required fields
        result = self._set_default_values(result)

        return result

    def _normalize_boolean(self, value: Any) -> bool | None:
        """Convert various boolean representations to actual booleans."""
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            value_lower = value.strip().lower()
            if value_lower in ["yes", "true", "1", "y", "ja", "si"]:
                return True
            elif value_lower in ["no", "false", "0", "n", "nein"]:
                return False
            elif value_lower == "":
                return None
        return None

    def _clean_image_url(self, image_url: str) -> str:
        """Clean image URLs, especially Wix platform URLs."""
        if not image_url or not isinstance(image_url, str):
            return image_url

        # Clean Wix image URLs by removing parameters
        if "wix:image://" in image_url:
            # Remove everything after # for Wix URLs
            if "#" in image_url:
                image_url = image_url.split("#")[0]
            # Convert wix:image:// to actual URL if possible
            # This is a simplified conversion - in practice you'd need the full Wix media URL
            if image_url.startswith("wix:image://"):
                # For now, just remove the wix:image:// prefix as it's not a valid URL
                return image_url.replace("wix:image://", "https://static.wixstatic.com/")

        return image_url

    def _set_default_values(self, animal_data: dict[str, Any]) -> dict[str, Any]:
        """Set default values for required fields."""
        defaults = {
            "animal_type": "dog",
            "status": "available",
        }

        for field, default_value in defaults.items():
            if field not in animal_data or animal_data[field] is None:
                animal_data[field] = default_value

        return animal_data

    def _standardize_breed(self, breed: str | None) -> dict[str, Any]:
        """Resolve a breed string to its canonical identity via the registry."""
        identity = resolve_breed(breed)

        if identity.primary is None and identity.breed_type != "mixed":
            # Text that names no breed: nothing, not an "Unknown" breed (#568, #605)
            return {
                "name": None,
                "group": None,
                "size": None,
                "confidence": identity.confidence,
                "breed_type": None,
                "is_mixed": False,
                "primary_breed": None,
                "secondary_breed": None,
                "breed_slug": None,
            }

        if identity.primary is None:
            name = "Mixed Breed"
            return {
                "name": name,
                "group": identity.group,
                "size": None,
                "confidence": identity.confidence,
                "breed_type": identity.breed_type,
                "is_mixed": identity.is_cross,
                "primary_breed": name,
                "secondary_breed": None,
                "breed_slug": identity.slug or generate_breed_slug(name),
            }

        return {
            "name": _display_name(identity),
            "group": identity.group,
            "size": identity.size,
            "confidence": identity.confidence,
            "breed_type": identity.breed_type,
            "is_mixed": identity.is_cross,
            "primary_breed": identity.primary,
            "secondary_breed": identity.secondary,
            "breed_slug": identity.slug,
        }

    def _parse_age_text(self, age_text: str) -> tuple[str | None, int | None, int | None]:
        """
        Parse age text into a standardized age category and month range.
        Ported from legacy standardization.py for full compatibility.

        Args:
            age_text: Text description of age (e.g., "2 years", "6 months", "Young", "6 - 12 months")

        Returns:
            Tuple of (age_category, min_months, max_months)
        """
        if not age_text:
            return None, None, None

        age_text = str(age_text).lower().strip()

        # Handle Dogs Trust specific patterns first
        # Pattern: "Under X months" -> 0 to X months
        under_match = re.search(r"under\s+(\d+)\s*(?:months?|mo)", age_text)
        if under_match:
            max_months = int(under_match.group(1))
            if max_months <= 12:
                return "Puppy", 0, max_months
            else:
                return "Young", 0, max_months

        # Pattern: "Under X years" -> 0 to X years ("just under 2 years" is an age, read below)
        under_years_match = re.search(r"(?<!just )under\s+(\d+)\s*(?:years?|yrs?)\b", age_text)
        if under_years_match:
            max_months = int(under_years_match.group(1)) * 12
            return "Puppy" if max_months <= 12 else "Young", 0, max_months

        # Pattern: "X + years" -> X years minimum, capped at max lifespan (for senior dogs)
        plus_years_match = re.search(r"(\d+)\s*\+\s*years?", age_text)
        if plus_years_match:
            min_years = int(plus_years_match.group(1))
            min_months = min_years * 12
            # Determine category based on minimum age
            if min_months >= 96:  # 8+ years
                return (
                    "Senior",
                    min_months,
                    MAX_DOG_AGE_MONTHS,
                )  # Capped max instead of open-ended
            elif min_months >= 60:  # 5+ years
                return "Adult", min_months, MAX_DOG_AGE_MONTHS
            else:
                return "Young", min_months, MAX_DOG_AGE_MONTHS

        # Pattern: "X - Y months/years" (or German "4-5 Jahre", "2–3 Monate") -> X to Y range
        range_match = re.search(r"(\d+)\s*[-–]\s*(\d+)\s*(months?|years?|mo|yr|jahre?|monate?)", age_text)
        if range_match:
            min_val = int(range_match.group(1))
            max_val = int(range_match.group(2))
            unit = range_match.group(3).lower()

            # Convert to months if needed
            if "year" in unit or "yr" in unit or "jahr" in unit:
                min_months = min_val * 12
                max_months = max_val * 12
            else:
                min_months = min_val
                max_months = max_val

            # Determine category based on range
            if max_months <= 12:
                return "Puppy", min_months, max_months
            elif max_months <= 36:
                return "Young", min_months, max_months
            elif max_months <= 96:
                return "Adult", min_months, max_months
            else:
                return "Senior", min_months, max_months

        # Check for years pattern (e.g., "2 years", "2.5 y/o") - no negative numbers
        years_match = re.search(
            r"(?<!-)\b(\d+(?:[.,]\d+)?)\s*(?:years?|y(?:rs?)?(?:\/o)?|yo|jahr)",
            age_text,
        )
        if years_match:
            try:
                years = float(years_match.group(1).replace(",", "."))
                if years < 0 or years > 25:  # Reasonable bounds for dog age
                    return None, None, None
                months = int(years * 12)

                # Determine category
                if months < 12:
                    return "Puppy", months, min(months + 2, 12)
                elif months < 36:
                    return "Young", months, min(months + 12, 36)
                elif months < 96:
                    return "Adult", months, min(months + 12, 96)
                else:
                    return "Senior", months, months + 24
            except (ValueError, TypeError):
                # If parsing fails, continue to other patterns
                pass

        # Check for months pattern (e.g., "6 months", "6mo") - no negative numbers
        months_match = re.search(r"(?<!-)\b(\d+)\s*(?:months?|mo|mon)", age_text)
        if months_match:
            try:
                months = int(months_match.group(1))
                if months < 0 or months > 300:  # Reasonable bounds for dog age in months
                    return None, None, None
                if months < 12:
                    return "Puppy", months, min(months + 2, 12)
                else:
                    return "Young", months, min(months + 6, 36)
            except (ValueError, TypeError):
                # If parsing fails, continue to other patterns
                pass

        # Check for weeks pattern (e.g., "10 weeks", "8 wks") - no negative numbers
        weeks_match = re.search(r"(?<!-)\b(\d+)\s*(?:weeks?|wks?)", age_text)
        if weeks_match:
            weeks = int(weeks_match.group(1))
            months = int(weeks / 4.3)  # Approximate conversion
            return "Puppy", months, min(months + 2, 12)

        # An age in days ("5 days old"), which "old" below would make a Senior; not "5 days in foster"
        days_match = re.fullmatch(r"\s*(?:\d+\s*(?:-|–|to)\s*)?(\d+)\s*days?(?:\s+old)?\s*\.?\s*", age_text)
        if days_match:
            months = int(int(days_match.group(1)) / 30.4)
            return "Puppy" if months < 12 else "Young", months, months + 2

        # Check for birth date pattern (e.g., "Born 03/2020", "03/2020", "Born 2020")
        current_date = datetime.now()

        # Pattern 1: Born MM/YYYY or MM/YYYY
        birth_date_match = re.search(r"(?:born\s*)?(\d{1,2})[/-](\d{4})", age_text)
        if birth_date_match:
            try:
                birth_month = int(birth_date_match.group(1))
                birth_year = int(birth_date_match.group(2))

                # Validate birth date reasonableness (dogs live max ~15-20 years)
                earliest_reasonable_year = current_date.year - 20
                if birth_year < earliest_reasonable_year or birth_year > current_date.year + 1:
                    # Dogs don't live 20+ years, future dates are errors
                    return None, None, None

                if birth_month < 1 or birth_month > 12:
                    # Invalid month
                    return None, None, None

                # Calculate age in months
                age_years = current_date.year - birth_year
                age_months = age_years * 12 + (current_date.month - birth_month)

                # Handle future birth months in current year (assume they meant last year)
                if age_months < 0 and age_years == 0:
                    age_months += 12  # Born last year, not this year

                # Ensure non-negative age after adjustment
                if age_months < 0:
                    return None, None, None

                # Determine category based on age
                if age_months < 12:
                    return "Puppy", max(0, age_months), min(age_months + 2, 12)
                elif age_months < 36:
                    return "Young", age_months, min(age_months + 6, 36)
                elif age_months < 96:
                    return "Adult", age_months, min(age_months + 12, 96)
                else:
                    return "Senior", age_months, age_months + 24
            except (ValueError, TypeError):
                pass

        # Pattern 2: Born YYYY (just year)
        birth_year_match = re.search(r"(?:born\s*)?(\d{4})(?:\s|$)", age_text)
        if birth_year_match and not re.search(r"\d+\s*(?:years?|months?)", age_text):  # Avoid matching "2 years"
            try:
                birth_year = int(birth_year_match.group(1))

                # Validate birth year reasonableness (dogs live max ~15-20 years)
                earliest_reasonable_year = current_date.year - 20
                if birth_year < earliest_reasonable_year or birth_year > current_date.year + 1:
                    return None, None, None

                # Assume born in middle of year (June)
                age_years = current_date.year - birth_year
                age_months = age_years * 12 + (current_date.month - 6)

                # Ensure non-negative age
                if age_months < 0:
                    return None, None, None

                # Add some uncertainty since we don't know exact month
                if age_months < 12:
                    return "Puppy", max(0, age_months - 3), min(age_months + 3, 12)
                elif age_months < 36:
                    return "Young", max(12, age_months - 6), min(age_months + 6, 36)
                elif age_months < 96:
                    return "Adult", max(36, age_months - 6), min(age_months + 6, 96)
                else:
                    return "Senior", max(96, age_months - 6), age_months + 24
            except (ValueError, TypeError):
                pass

        # Check for exact standardized category names first (fastest check)
        if age_text == "puppy":
            return "Puppy", 2, 10
        elif age_text == "young":
            return "Young", 12, 36
        elif age_text == "adult":
            return "Adult", 36, 96
        elif age_text == "senior":
            return "Senior", 96, 240

        # Check for descriptive terms (includes exact matches from above)
        if any(term in age_text for term in ["puppy", "pup", "baby", "young puppy"]):
            return "Puppy", 2, 10
        elif any(term in age_text for term in ["young adult", "adolescent", "juvenile", "teen"]):
            return "Young", 12, 36
        elif any(term in age_text for term in ["adult", "grown", "mature"]):
            return "Adult", 36, 96
        elif any(term in age_text for term in ["senior", "older", "elderly", "old"]):
            return "Senior", 96, 240

        # Handle ranges (duplicate pattern for different order)
        range_match = re.search(r"(\d+)\s*(?:-|to)\s*(\d+)\s*(?:year|yr|month|mo)s?", age_text)
        if range_match:
            start, end, unit = range_match.groups()
            start, end = int(start), int(end)

            if "month" in unit:
                if end < 12:
                    return "Puppy", start, end
                elif end < 36:
                    return "Young", start, end
                else:
                    return "Adult", start, end
            else:  # years
                start_months, end_months = start * 12, end * 12
                if end < 1:
                    return "Puppy", start_months, end_months
                elif end < 3:
                    return "Young", start_months, end_months
                elif end < 8:
                    return "Adult", start_months, end_months
                else:
                    return "Senior", start_months, end_months

        # Check for German "Unbekannt" (Unknown) and English "Unknown"
        if any(unknown in age_text for unknown in ["unbekannt", "unknown"]):
            return None, None, None

        # Check for corrupted data (gender info in age field)
        if any(gender_term in age_text for gender_term in ["geschlecht:", "gender:", "sex:"]):
            return None, None, None

        # If we can't determine, return None
        return None, None, None

    def _standardize_age(self, age: str | None) -> dict[str, Any]:
        """Standardize age string into structured format."""
        if not age:
            return {
                "original": age,
                "age_category": None,
                "age_min_months": None,
                "age_max_months": None,
            }

        if not isinstance(age, str):
            return {
                "original": str(age),
                "age_category": None,
                "age_min_months": None,
                "age_max_months": None,
            }

        # Use the comprehensive age parsing logic
        category, min_months, max_months = self._parse_age_text(age)

        return {
            "original": age,
            "age_category": category,
            "age_min_months": min_months,
            "age_max_months": max_months,
        }

    def _standardize_size(self, size: str | None, breed_size: str | None = None) -> dict[str, Any]:
        """Standardize size: the stated size, else the breed's typical size.

        breed_size comes from the breed registry, which is the single source of
        breed facts; estimating from a second breed table here would let the two
        drift apart.
        """
        # Step 1: The stated size, read by the one size table (#605). Giant is
        # XLarge, which the site shows as "Giant"; this used to fold it into Large.
        from utils.standardization import standardize_size_value

        stated = standardize_size_value(size) if isinstance(size, str) else None
        if stated:
            return {
                "category": stated,
                "weight_range": self._get_weight_range(stated),
                "source": "explicit",
            }

        # Step 2: Fall back to the breed's typical size
        if breed_size:
            return {
                "category": breed_size,
                "weight_range": self._get_weight_range(breed_size),
                "source": "breed_estimated",
            }

        # Nothing known. Returning "Medium" here would invent a size for a dog
        # nobody measured, putting it in front of adopters who filtered it in
        # and hiding it from those who filtered it out.
        return {"category": None, "weight_range": None, "source": "unknown"}

    def _get_weight_range(self, size_category: str) -> dict[str, int]:
        """Get weight range for a size category."""
        weight_ranges = {
            "Tiny": {"min": 0, "max": 10},
            "Small": {"min": 10, "max": 25},
            "Medium": {"min": 25, "max": 60},
            "Large": {"min": 60, "max": 90},
            "XLarge": {"min": 90, "max": 200},
        }
        return weight_ranges.get(size_category, {"min": 25, "max": 60})
