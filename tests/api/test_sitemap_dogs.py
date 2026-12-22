"""The small endpoint behind the website's sitemaps (#852)."""

import pytest

from tests.conftest import override_get_db_cursor

ORG = 9521


@pytest.fixture
def dogs():
    generator = override_get_db_cursor()
    cursor = next(generator)
    cursor.execute("INSERT INTO organizations (id, name, slug, website_url, active) VALUES (%s, 'Sitemap Rescue', 'sitemap-rescue', 'https://example.org', true)", (ORG,))
    rows = [
        ("profiled", "available", "high", '{"description": "Written story"}'),
        ("no-profile", "available", "high", None),
        ("empty-profile", "available", "medium", '{"description": ""}'),
        ("fading", "available", "low", None),
        ("gone", "unknown", "high", None),
    ]
    for slug, status, confidence, profile in rows:
        cursor.execute(
            """
            INSERT INTO animals (name, slug, organization_id, external_id, animal_type, status, active, availability_confidence,
                                 adoption_url, properties, dog_profiler_data, primary_image_url)
            VALUES (%s, %s, %s, %s, 'dog', %s, true, %s, 'https://example.org/dog', '{"description": "Rescue text"}', %s, 'https://images.example.org/sansón.jpg')
            """,
            (slug, slug, ORG, slug, status, confidence, profile),
        )
    try:
        generator.send(None)  # commit and close
    except StopIteration:
        pass


@pytest.mark.database
class TestSitemapDogs:
    def test_it_lists_the_same_dogs_as_the_list_in_the_same_order(self, client, dogs):
        listed = client.get("/api/animals/", params={"limit": 1000}).json()
        sitemap = client.get("/api/animals/sitemap").json()
        fields = ("id", "slug", "name", "breed", "primary_image_url", "created_at")
        assert [[d[f] for f in fields] for d in sitemap] == [[d[f] for f in fields] for d in listed]
        assert {"profiled", "no-profile", "empty-profile"} <= {d["slug"] for d in sitemap}

    def test_the_rescue_text_comes_only_without_a_written_story(self, client, dogs):
        by_slug = {d["slug"]: d for d in client.get("/api/animals/sitemap").json()}
        assert (by_slug["profiled"]["profile_description"], by_slug["profiled"]["description"]) == ("Written story", None)
        for slug in ("no-profile", "empty-profile"):
            assert (by_slug[slug]["profile_description"], by_slug[slug]["description"]) == (None, "Rescue text")


@pytest.mark.database
def test_no_parameter_lifts_the_row_limit(client, monkeypatch):
    """internal_bypass_limit used to be readable from the query string."""
    from api.services import AnimalService

    limits = []
    build = AnimalService._build_animals_query

    def spy(self, filters):
        limits.append(filters.limit)
        return build(self, filters)

    monkeypatch.setattr(AnimalService, "_build_animals_query", spy)
    assert client.get("/api/animals/", params={"limit": 10000, "internal_bypass_limit": True}).status_code == 200
    assert limits == [1000]
