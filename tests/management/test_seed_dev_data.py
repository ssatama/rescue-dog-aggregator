"""The made-up dogs every cloud session starts with must fit the schema (#864)."""

import psycopg2
import pytest

from config import get_database_config
from management.seed_dev_data import seed


@pytest.mark.database
@pytest.mark.integration
def test_seeded_dogs_fit_the_schema():
    with psycopg2.connect(**get_database_config()) as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO organizations (id, name, slug, website_url, active) SELECT 9860 + n, 'Seed Org ' || n, 'seed-org-' || n, 'https://example.org', true FROM generate_series(1, 3) n")
    seed(40, if_empty=False)
    seed(40, if_empty=False)

    with psycopg2.connect(**get_database_config()) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT count(*), count(DISTINCT slug) FROM animals WHERE external_id LIKE 'seed-%'")
        assert cursor.fetchone() == (80, 80)
