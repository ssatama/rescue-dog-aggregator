"""GET /api/llm/stats against a real database.

It once selected a column that no schema has, and answered 500 in production.
"""

import os
from unittest.mock import patch

import pytest


@pytest.mark.database
class TestLLMStats:
    @pytest.mark.parametrize("params", [{}, {"organization_id": 1}])
    def test_returns_profile_coverage(self, client, params):
        with patch.dict(os.environ, {"ADMIN_API_KEY": "test-key"}):
            response = client.get("/api/llm/stats", params=params, headers={"X-API-Key": "test-key"})

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"total_animals", "dog_profiles", "with_translations", "profile_coverage", "translation_coverage"}
        assert 0 <= body["dog_profiles"] <= body["total_animals"]
