#!/usr/bin/env python3
"""
Test suite for shared data extraction patterns utility.

This module tests the consolidated extraction functions that replace duplicated
logic from theunderdog, misis_rescue, and rean scrapers.
"""

import pytest

from utils.shared_extraction_patterns import (
    extract_age_from_text,
    extract_weight_from_text,
)


class TestAgeExtraction:
    """Test age extraction from various text formats."""

    def test_extract_age_years_basic(self):
        """Test basic year extraction patterns."""
        # Pattern: "around X years"
        assert extract_age_from_text("around two years") == 2.0
        assert extract_age_from_text("around 3 years") == 3.0
        assert extract_age_from_text("around four years old") == 4.0

        # Pattern: "X years old"
        assert extract_age_from_text("2 years old") == 2.0
        assert extract_age_from_text("approximately 3 years old") == 3.0

        # Pattern: "X+ years"
        assert extract_age_from_text("8+ years") == 8.0
        assert extract_age_from_text("3+ years old") == 3.0

    def test_extract_age_months(self):
        """Test month extraction patterns."""
        # Pattern: "X months old"
        assert extract_age_from_text("6 months old") == 0.5
        assert extract_age_from_text("18 months") == 1.5
        assert extract_age_from_text("around 12 months old") == 1.0

    def test_extract_age_ranges(self):
        """Test age range extraction."""
        # Pattern: "X-Y years"
        assert extract_age_from_text("2-3 years") == 2.5  # Average
        assert extract_age_from_text("8-10 years old") == 9.0

    def test_extract_age_written_numbers(self):
        """Test extraction from written numbers."""
        assert extract_age_from_text("two years old") == 2.0
        assert extract_age_from_text("eighteen months old") == 1.5
        assert extract_age_from_text("three months") == 0.25

    def test_extract_age_categories(self):
        """Test age category to numeric conversion."""
        assert extract_age_from_text("puppy") == 0.5
        assert extract_age_from_text("young adult") == 1.5
        assert extract_age_from_text("adult") == 3.0
        assert extract_age_from_text("senior dog") == 8.0

    def test_extract_age_veterinary_estimates(self):
        """Test veterinary age estimates from misis_rescue patterns."""
        assert extract_age_from_text("vet estimated her 4 y old") == 4.0
        assert extract_age_from_text("veterinary assessment approximately 2.5 years") == 2.5
        assert extract_age_from_text("roughly 3 y old") == 3.0

    def test_extract_age_complex_patterns(self):
        """Test complex age patterns from real scraper data."""
        # TheUnderdog patterns
        assert extract_age_from_text("Young adult (around two years)") == 2.0
        assert extract_age_from_text("Adolescent (around eighteen months)") == 1.5

        # REAN patterns
        assert extract_age_from_text("around 5 months old") == pytest.approx(0.42, abs=0.1)

    def test_extract_age_none_cases(self):
        """Test cases that should return None."""
        assert extract_age_from_text(None) is None
        assert extract_age_from_text("") is None
        assert extract_age_from_text("unknown age") is None
        assert extract_age_from_text("no age info") is None


class TestWeightExtraction:
    """Test weight extraction from text."""

    def test_extract_weight_single_values(self):
        """Test single weight value extraction."""
        assert extract_weight_from_text("weighs 30kg") == 30.0
        assert extract_weight_from_text("Large (around 30kg)") == 30.0
        assert extract_weight_from_text("15 kg") == 15.0
        assert extract_weight_from_text("22.5kg") == 22.5

    def test_extract_weight_ranges(self):
        """Test weight range extraction (should return average)."""
        assert extract_weight_from_text("15-20kg") == 17.5
        assert extract_weight_from_text("weighs around 22-25kg") == 23.5
        assert extract_weight_from_text("Medium (15-20kg)") == 17.5

    def test_extract_weight_multiple_mentions(self):
        """Test multiple weight mentions (should take most recent)."""
        text = "was 35kg, now 30kg after diet"
        assert extract_weight_from_text(text) == 30.0

    def test_extract_weight_pounds_conversion(self):
        """Test pounds to kg conversion."""
        assert extract_weight_from_text("44 pounds") == pytest.approx(20.0, abs=0.1)
        assert extract_weight_from_text("20 lbs") == pytest.approx(9.1, abs=0.1)

    def test_extract_weight_patterns_from_scrapers(self):
        """Test weight patterns from actual scraper data."""
        # TheUnderdog patterns
        assert extract_weight_from_text("Big dog (25-30 kilos)") == 27.5
        assert extract_weight_from_text("Smaller side of medium") is None  # No weight info

        # MisisRescue patterns
        assert extract_weight_from_text("✔️weighs around 22-25kg") == 23.5
        assert extract_weight_from_text("weight: 15 kg") == 15.0

    def test_extract_weight_none_cases(self):
        """Test cases that should return None."""
        assert extract_weight_from_text(None) is None
        assert extract_weight_from_text("") is None
        assert extract_weight_from_text("Large dog with no weight info") is None


@pytest.mark.integration
class TestIntegrationWithScrapers:
    """Integration tests to ensure compatibility with existing scrapers."""

    def test_theunderdog_compatibility(self):
        """Test compatibility with theunderdog normalizer patterns."""
        # Test patterns from theunderdog normalizer
        assert extract_age_from_text("Young adult (around two years)") == 2.0
        assert extract_weight_from_text("Large (around 30kg)") == 30.0

    def test_misis_rescue_compatibility(self):
        """Test compatibility with misis_rescue normalizer patterns."""
        # Test patterns from misis_rescue normalizer
        assert extract_age_from_text("roughly 3 y old") == 3.0
        assert extract_weight_from_text("✔️weighs around 22-25kg") == 23.5

    def test_rean_compatibility(self):
        """Test compatibility with rean scraper patterns."""
        # Test patterns from rean scraper
        assert extract_age_from_text("around 5 months old") == pytest.approx(0.42, abs=0.1)
        assert extract_weight_from_text("15 kg") == 15.0
