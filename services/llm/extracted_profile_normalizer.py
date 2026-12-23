"""
Extracted profile normalization orchestrator.

Following CLAUDE.md principles:
- Small file (<200 lines)
- Single responsibility (orchestration)
- Immutable data (no mutations)
"""

import copy
from typing import Any

from services.llm.field_normalizers import FieldNormalizers
from services.llm.tagline import NO_ANSWER, clean_tagline

# Filled in when the model doesn't answer. None of these fields has an
# "unknown" value, so null, "" or "unknown" from the model also means no answer.
DEFAULTS: dict[str, Any] = {
    "trainability": "moderate",
    "confidence": "moderate",
    "yard_required": False,
    "ready_to_travel": True,
    "vaccinated": False,
    "neutered": False,
    "sociability": "selective",
    "energy_level": "medium",
    "experience_level": "some_experience",
    "exercise_needs": "moderate",
    "grooming_needs": "weekly",
    "home_type": "house_preferred",
    "personality_traits": ["friendly", "loyal", "gentle"],
    "favorite_activities": ["walks", "play"],
}


def _is_no_answer(text: str) -> bool:
    return text.strip().rstrip(".").lower() in NO_ANSWER


class ExtractedProfileNormalizer:
    """Orchestrates profile data normalization."""

    def __init__(self):
        self.normalizers = FieldNormalizers()

    def normalize(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize profile data to match schema requirements."""
        # Create a deep copy to ensure immutability
        result = self._drop_unanswered(data)

        # Normalize individual fields
        result = self._normalize_basic_fields(result)
        result = self._normalize_boolean_fields(result)
        result = self._normalize_compatibility_fields(result)
        result = self._normalize_text_fields(result)
        result = self._normalize_lists(result)
        result = self._normalize_metadata_fields(result)
        result = self._apply_field_specific_fixes(result)
        result = self._apply_defaults(result)

        return result

    def _drop_unanswered(self, data: dict[str, Any]) -> dict[str, Any]:
        """Treat a field the model left blank as missing, so _apply_defaults
        fills it in and scores it as a guess, and keep only real scores: the
        site hides an answer scored 0.5 or less (#517, #696), so a score is
        the model's or none."""
        result = copy.deepcopy(data)
        for field in DEFAULTS:
            value = result.get(field)
            if value is None or (isinstance(value, str) and value.strip().lower() in ("", "unknown")):
                result.pop(field, None)
        scores = result.get("confidence_scores")
        result["confidence_scores"] = {k: v for k, v in scores.items() if v is not None} if isinstance(scores, dict) else {}
        return result

    def _normalize_basic_fields(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize basic enum fields."""
        result = copy.deepcopy(data)

        if "energy_level" in result:
            result["energy_level"] = self.normalizers.normalize_energy_level(result["energy_level"])

        if "trainability" in result:
            result["trainability"] = self.normalizers.normalize_trainability(result["trainability"])

        if "sociability" in result:
            result["sociability"] = self.normalizers.normalize_sociability(result["sociability"])

        if "confidence" in result:
            result["confidence"] = self.normalizers.normalize_confidence(result["confidence"])

        if "home_type" in result:
            result["home_type"] = self.normalizers.normalize_home_type(result["home_type"])

        if "experience_level" in result:
            result["experience_level"] = self.normalizers.normalize_experience_level(result["experience_level"])

        if "exercise_needs" in result:
            result["exercise_needs"] = self.normalizers.normalize_exercise_needs(result["exercise_needs"])

        if "grooming_needs" in result:
            result["grooming_needs"] = self.normalizers.normalize_grooming_needs(result["grooming_needs"])

        if "adoption_fee_euros" in result:
            result["adoption_fee_euros"] = self.normalizers.normalize_adoption_fee(result["adoption_fee_euros"])

        return result

    def _normalize_boolean_fields(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize boolean fields."""
        result = copy.deepcopy(data)

        boolean_fields = ["yard_required", "ready_to_travel", "vaccinated", "neutered"]

        for field in boolean_fields:
            if field in result:
                result[field] = self.normalizers.normalize_boolean(result[field], field)

        return result

    def _normalize_compatibility_fields(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize compatibility fields."""
        result = copy.deepcopy(data)

        compatibility_fields = [
            "good_with_dogs",
            "good_with_cats",
            "good_with_children",
        ]

        for field in compatibility_fields:
            if field in result:
                result[field] = self.normalizers.normalize_compatibility(result[field])

        return result

    def _normalize_text_fields(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize and truncate text fields."""
        result = copy.deepcopy(data)

        text_limits = {
            "description": 400,
            "unique_quirk": 150,
            "medical_needs": 200,
            "special_needs": 200,
        }

        for field, limit in text_limits.items():
            # GPT-6 Luna often lists its sentences instead of joining them
            value = result.get(field)
            if isinstance(value, list) and all(isinstance(part, str) for part in value):
                sentences = [part.strip() for part in value if not _is_no_answer(part)]
                result[field] = " ".join(s if s[-1] in ".!?" else f"{s}." for s in sentences) or None
            if isinstance(result.get(field), str):
                text = result[field]
                result[field] = None if _is_no_answer(text) else self.normalizers.smart_truncate(text, limit)

        result["tagline"] = clean_tagline(result.get("tagline"))
        return result

    def _normalize_lists(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize list fields."""
        result = copy.deepcopy(data)

        # Track if we need to add confidence scores
        personality_traits_padded = False
        favorite_activities_defaulted = False

        # Personality traits - FIX: no duplicates
        if "personality_traits" in result:
            traits = result["personality_traits"]
            if not traits or not isinstance(traits, list):
                result["personality_traits"] = ["friendly", "loyal", "gentle"]
                personality_traits_padded = True
            else:
                original_len = len(traits)
                # Pad with default traits to reach 3, without duplicates
                if len(traits) < 3:
                    default_traits = [
                        "gentle",
                        "loyal",
                        "friendly",
                        "calm",
                        "affectionate",
                    ]
                    for trait in default_traits:
                        if trait not in traits:
                            traits.append(trait)
                            if len(traits) >= 3:
                                break
                    # Check if we actually padded
                    if len(traits) > original_len:
                        personality_traits_padded = True
                elif len(traits) > 5:
                    result["personality_traits"] = traits[:5]

        # Favorite activities
        if "favorite_activities" in result:
            activities = result["favorite_activities"]
            if isinstance(activities, list):
                activities = result["favorite_activities"] = [a for a in activities if not (isinstance(a, str) and _is_no_answer(a))]
            if not activities or not isinstance(activities, list):
                result["favorite_activities"] = ["walks", "play"]
                favorite_activities_defaulted = True
            else:
                # Only truncate if > 4, don't pad
                if len(activities) > 4:
                    result["favorite_activities"] = activities[:4]

        # Add confidence scores if needed
        if personality_traits_padded or favorite_activities_defaulted:
            if "confidence_scores" not in result:
                result["confidence_scores"] = {}
            if personality_traits_padded:
                result["confidence_scores"]["personality_traits"] = 0.1
            if favorite_activities_defaulted:
                result["confidence_scores"]["favorite_activities"] = 0.1

        return result

    def _normalize_metadata_fields(self, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize metadata fields."""
        result = copy.deepcopy(data)

        # Source references
        if "source_references" not in result:
            result["source_references"] = {}

        if isinstance(result["source_references"], dict):
            refs = {}
            for key, value in result["source_references"].items():
                if value is None:
                    refs[key] = "not specified"
                elif isinstance(value, list):
                    refs[key] = "; ".join(str(v) for v in value)
                else:
                    refs[key] = str(value)
            result["source_references"] = refs

            # Add required default references if missing
            if "description" not in result["source_references"]:
                result["source_references"]["description"] = "generated from available data"
            if "personality_traits" not in result["source_references"]:
                has_breed = "breed" in str(result)
                result["source_references"]["personality_traits"] = "inferred from breed" if has_breed else "default values"

        return result

    def _apply_field_specific_fixes(self, data: dict[str, Any]) -> dict[str, Any]:
        """Apply second-pass field-specific fixes."""
        result = copy.deepcopy(data)

        # Fix good_with_children
        if "good_with_children" in result:
            value = result["good_with_children"]
            if value == "selective" or value not in [
                "yes",
                "no",
                "older_children",
                "unknown",
            ]:
                result["good_with_children"] = "older_children"

        # Fix good_with_cats
        if "good_with_cats" in result:
            value = result["good_with_cats"]
            if value == "selective" or value not in [
                "yes",
                "no",
                "with_training",
                "unknown",
            ]:
                result["good_with_cats"] = "with_training"

        return result

    def _apply_defaults(self, data: dict[str, Any]) -> dict[str, Any]:
        """Apply default values for missing required fields."""
        result = copy.deepcopy(data)

        # A value filled in here is ours, not the model's, so it is scored as a
        # guess and the site hides it (#517, #696). A value the model gave keeps
        # whatever score it sent, or none.
        for field, default_value in DEFAULTS.items():
            if field not in result:
                result[field] = copy.deepcopy(default_value)
                result["confidence_scores"][field] = 0.1

        # Ensure favorite_activities has at least 2 items
        if not result.get("favorite_activities"):
            result["favorite_activities"] = ["walks", "play"]

        return result
