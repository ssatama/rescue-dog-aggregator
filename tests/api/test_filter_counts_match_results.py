"""Every filter count is the number of dogs you get by picking that option (#853)."""

import pytest

from tests.conftest import override_get_db_cursor

ORG_A, ORG_B = 9531, 9532

OPTIONS = {
    "size_options": "standardized_size",
    "age_options": "age_category",
    "sex_options": "sex",
    "breed_options": "primary_breed",
    "organization_options": "organization_id",
    "location_country_options": "location_country",
    "available_country_options": "available_to_country",
    "available_region_options": "available_to_region",
}


@pytest.fixture
def two_rescues():
    """Org A rehomes to DE and FI, org B only to FI, with different dogs."""
    generator = override_get_db_cursor()
    cursor = next(generator)
    for org, ships_to in ((ORG_A, '["DE", "FI"]'), (ORG_B, '["FI"]')):
        cursor.execute(
            "INSERT INTO organizations (id, name, slug, website_url, active, ships_to) VALUES (%s, %s, %s, 'https://example.org', true, %s)",
            (org, f"Rescue {org}", f"rescue-{org}", ships_to),
        )
    cursor.execute("INSERT INTO service_regions (organization_id, country, region) VALUES (%s, 'DE', 'Berlin')", (ORG_A,))
    dogs = [
        (ORG_A, "Labrador Retriever", "Large", "Male", 6, "RO"),
        (ORG_A, "Beagle", "Small", "Female", 30, "RO"),
        (ORG_B, "Labrador Retriever", "Large", "Female", 30, "BG"),
        (ORG_B, "Poodle", "Tiny", "Male", 120, "BG"),
        (ORG_B, "Poodle", "Medium", "Male", None, "BG"),
    ]
    for i, (org, breed, size, sex, age, country) in enumerate(dogs):
        cursor.execute(
            """
            INSERT INTO animals (name, slug, organization_id, external_id, animal_type, status, active, availability_confidence, adoption_url,
                                 primary_breed, standardized_size, sex, age_min_months, age_max_months, properties)
            VALUES (%s, %s, %s, %s, 'dog', 'available', true, 'high', 'https://example.org/dog', %s, %s, %s, %s, %s, jsonb_build_object('location_country', %s::text))
            """,
            (f"Dog {i}", f"count-dog-{i}", org, f"count-{i}", breed, size, sex, age, age, country),
        )
    try:
        generator.send(None)  # commit and close
    except StopIteration:
        pass


def _counts(client, **params):
    response = client.get("/api/animals/meta/filter_counts", params=params)
    assert response.status_code == 200
    return response.json()


@pytest.mark.database
class TestCountsMatchResults:
    @pytest.mark.parametrize(
        "chosen",
        [
            {},
            {"available_to_country": "DE"},
            {"available_to_country": "DE", "available_to_region": "Berlin"},
            {"available_to_country": "FI", "sex": "Male", "age_known": True},
            {"primary_breed": "Poodle"},
            {"organization_id": ORG_A, "standardized_size": "Large"},
            {"location_country": "BG", "age_category": "Adult"},
        ],
        ids=lambda chosen: "+".join(chosen) or "none",
    )
    def test_picking_an_option_gives_the_counted_dogs(self, client, two_rescues, chosen):
        counts = _counts(client, **chosen)
        checked = 0
        for field, parameter in OPTIONS.items():
            for option in counts[field]:
                picked = {**chosen, parameter: option["value"]}
                if parameter == "available_to_country":
                    picked.pop("available_to_region", None)  # a region belongs to its country
                dogs = client.get("/api/animals/", params={**picked, "limit": 1000}).json()
                assert len(dogs) == option["count"], f"{field} {option}"
                checked += 1
        assert checked >= 8

    def test_dogs_that_cannot_go_there_are_not_counted(self, client, two_rescues):
        counts = _counts(client, available_to_country="DE")
        assert {o["value"] for o in counts["breed_options"]} == {"Labrador Retriever", "Beagle"}
        assert [o["value"] for o in counts["organization_options"]] == [str(ORG_A)]

    @pytest.mark.parametrize(
        ("chosen", "field", "alternative"),
        [
            ({"primary_breed": "Poodle"}, "breed_options", "Beagle"),
            ({"organization_id": ORG_A}, "organization_options", str(ORG_B)),
            ({"location_country": "BG"}, "location_country_options", "RO"),
        ],
    )
    def test_a_choice_does_not_hide_its_alternatives(self, client, two_rescues, chosen, field, alternative):
        assert alternative in {o["value"] for o in _counts(client, **chosen)[field]}
