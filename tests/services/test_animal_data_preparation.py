"""Tests for animal data preparation pure functions extracted from DatabaseService."""

from unittest.mock import MagicMock, patch

import pytest

from services.animal_data_preparation import (
    generate_temp_slug,
    sanitize_properties,
    update_to_final_slug,
)


@pytest.mark.unit
class TestGenerateTempSlug:
    def test_generates_slug_with_temp_suffix(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = None
        result = generate_temp_slug({"name": "Max", "breed": "Labrador"}, "Labrador Retriever", conn)
        assert result.endswith("-temp")
        assert "max" in result.lower()

    @patch("services.animal_data_preparation.generate_unique_animal_slug", side_effect=Exception("Slug error"))
    def test_fallback_on_error(self, _mock_slug):
        conn = MagicMock()
        result = generate_temp_slug({"name": "Max", "external_id": "ext-123"}, "Lab", conn)
        assert result.endswith("-temp")
        assert "ext-123" in result


@pytest.mark.unit
class TestUpdateToFinalSlug:
    def test_updates_slug_with_id(self):
        cursor = MagicMock()
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = None
        logger = MagicMock()
        update_to_final_slug(cursor, 42, {"name": "Max", "breed": "Lab"}, "Labrador", conn, logger)
        cursor.execute.assert_called_once()
        call_args = cursor.execute.call_args
        assert call_args[0][1][1] == 42

    @patch("services.animal_data_preparation.generate_unique_animal_slug", side_effect=Exception("Slug error"))
    def test_continues_on_error(self, _mock_slug):
        cursor = MagicMock()
        conn = MagicMock()
        logger = MagicMock()
        update_to_final_slug(cursor, 42, {"name": "Max"}, "Lab", conn, logger)
        logger.error.assert_called_once()


@pytest.mark.unit
class TestSanitizeProperties:
    def test_none_input(self):
        assert sanitize_properties(None) is None

    def test_removes_null_bytes(self):
        result = sanitize_properties({"key": "value\x00with\u0000nulls"})
        assert "\x00" not in result
        assert "\u0000" not in result

    def test_valid_json_output(self):
        import json

        result = sanitize_properties({"color": "brown", "weight": 20})
        parsed = json.loads(result)
        assert parsed["color"] == "brown"
        assert parsed["weight"] == 20

    def test_empty_dict(self):
        result = sanitize_properties({})
        assert result == "{}"

    def test_nested_dict_with_null_bytes(self):
        import json

        result = sanitize_properties({"outer": {"inner": "val\x00ue"}})
        parsed = json.loads(result)
        assert parsed["outer"]["inner"] == "value"
        assert "\x00" not in result

    def test_nested_list_with_null_bytes(self):
        import json

        result = sanitize_properties({"tags": ["good\x00boy", "play\u0000ful"]})
        parsed = json.loads(result)
        assert parsed["tags"] == ["goodboy", "playful"]
        assert "\x00" not in result
