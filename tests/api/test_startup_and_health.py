"""The API must not come up, or look healthy, without a database (#854)."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api.database.connection_pool import DatabaseUnreachableError
from api.main import app

pytestmark = pytest.mark.unit

DRIVER_TEXT = 'connection to server at "postgres.railway.internal" failed'


def test_startup_fails_without_a_database():
    with patch("api.main.initialize_pool", side_effect=RuntimeError(DRIVER_TEXT)):
        with pytest.raises(RuntimeError, match="postgres.railway.internal"), TestClient(app):
            pass


@pytest.mark.parametrize("path", ["/health", "/api/organizations/"])
def test_an_unreachable_database_is_a_503_without_the_drivers_text(path):
    with patch("api.dependencies.get_pooled_cursor") as get_cursor:
        get_cursor.return_value.__enter__.side_effect = DatabaseUnreachableError(DRIVER_TEXT)
        response = TestClient(app).get(path)

    assert response.status_code == 503
    assert response.headers["Cache-Control"] == "no-store"
    assert "railway.internal" not in response.text
