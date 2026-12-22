#!/usr/bin/env python3
"""
Standardization utilities for the Rescue Dog Aggregator.

This module provides functions to standardize dog data including:
- Breed standardization
- Age standardization
- Size standardization
"""

# Maximum dog age in months (30 years) - covers all recorded lifespans + buffer
# Based on 2024 research: longest verified dog lived 29 years (Bluey)
# This prevents None values that break filters and API endpoints
MAX_DOG_AGE_MONTHS = 360

# Module-level singleton for performance (avoid creating new instance per call)
_unified_standardizer = None


def _get_unified_standardizer():
    """Get or create the singleton UnifiedStandardizer instance."""
    global _unified_standardizer
    if _unified_standardizer is None:
        from utils.unified_standardization import UnifiedStandardizer

        _unified_standardizer = UnifiedStandardizer()
    return _unified_standardizer


def standardize_breed(breed_text: str) -> tuple[str | None, str | None, str | None]:
    """
    Standardize a dog breed name.

    Args:
        breed_text: Original breed text from the database

    Returns:
        Tuple of (standardized_breed, breed_group, size_estimate)
    """
    # CRITICAL-2: Use UnifiedStandardizer instead of legacy enhanced_standardizer
    standardizer = _get_unified_standardizer()
    result = standardizer._standardize_breed(breed_text)
    # Text that names no breed (empty, "Unknown") standardises to nothing (#568)
    if not result["name"]:
        return (None, None, None)
    return (result["name"], result["group"], result.get("size"))


def parse_age_text(age_text: str) -> tuple[str | None, int | None, int | None]:
    """
    Parse age text into a standardized age category and month range.

    Args:
        age_text: Text description of age (e.g., "2 years", "6 months", "Young", "6 - 12 months")

    Returns:
        Tuple of (age_category, min_months, max_months)
    """
    return _get_unified_standardizer()._parse_age_text(age_text)


def standardize_age(age_text: str) -> dict:
    """
    Standardize age text into structured data.

    Args:
        age_text: Original age text

    Returns:
        Dictionary with age_category, min_months, max_months
    """
    category, min_months, max_months = parse_age_text(age_text)

    return {
        "age_category": category,
        "age_min_months": min_months,
        "age_max_months": max_months,
    }


def standardize_size_value(size: str) -> str | None:
    """
    Standardize a size value to canonical form.

    Args:
        size: Size value from scraper (e.g., "small", "LARGE", "medium", etc.)

    Returns:
        Standardized size (Tiny, Small, Medium, Large, XLarge) or None if invalid
    """
    if not size or not isinstance(size, str):
        return None

    # Clean and normalize the size value
    clean_size = size.strip().lower()

    # Size mapping to standard categories
    size_mappings = {
        # Standard sizes (case variations)
        "tiny": "Tiny",
        "small": "Small",
        "medium": "Medium",
        "large": "Large",
        "xlarge": "XLarge",
        "x-large": "XLarge",
        "extra large": "XLarge",
        "extra-large": "XLarge",
        # Alternative spellings/formats
        "extra small": "Small",
        "xs": "Small",
        "s": "Small",
        "m": "Medium",
        "l": "Large",
        "mini": "Tiny",
        "miniature": "Tiny",
        "toy": "Tiny",
        "sm": "Small",
        "med": "Medium",
        "lg": "Large",
        "xl": "XLarge",
        "xxl": "XLarge",
        # Size ranges/descriptions
        "very small": "Tiny",
        "very large": "XLarge",
        "giant": "XLarge",
        # Weight-based descriptions sometimes used as size
        "lightweight": "Small",
        "heavy": "Large",
    }

    # Direct mapping
    if clean_size in size_mappings:
        return size_mappings[clean_size]

    # Handle hyphenated or compound sizes
    if "-" in clean_size:
        # e.g., "medium-large" -> take the larger size
        parts = clean_size.split("-")
        sizes = [size_mappings.get(part.strip()) for part in parts if part.strip() in size_mappings]
        if sizes:
            # Return the largest size found
            size_order = ["Tiny", "Small", "Medium", "Large", "XLarge"]
            return max(sizes, key=lambda x: size_order.index(x) if x in size_order else -1)

    return None
