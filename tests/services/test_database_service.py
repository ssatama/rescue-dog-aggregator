"""What a scrape writes to the animals and scrape_logs tables, through the real pool.

The change check decides whether a stored dog is written at all: a false "no"
freezes its data, a false "yes" purges its page on every run.
"""

from datetime import date
from unittest.mock import Mock, patch

import psycopg2
import pytest
from psycopg2.extras import RealDictCursor

from config import get_database_config
from services.database_service import DatabaseService, _as_float, scraped_columns
from utils.birth_dates import subtract_months

ORG_ID = 901  # seeded by conftest.manage_test_data, with animals 9001-9014
# A fixed day, so a run across UTC midnight can't see two "todays"
TODAY = date(2026, 9, 26)
PHOTO = {"url": "https://images.rescuedogs.me/a.jpg", "original_url": "http://img/1.jpg", "width": 800, "height": 600}

BELLA = {
    "name": "Bella",
    "organization_id": ORG_ID,
    "external_id": "x-bella",
    "adoption_url": "https://example.org/bella",
    "breed": "Beagle",
    "breed_raw": "Beagle",
    "standardized_breed": "Beagle",
    "breed_type": "purebred",
    "primary_breed": "Beagle",
    "secondary_breed": None,
    "breed_slug": "beagle",
    "breed_confidence": 0.75,
    "age_text": "2 years",
    "age_min_months": 24,
    "age_max_months": 24,
    "sex": "Female",
    "standardized_size": "Medium",
    "primary_image_url": "https://images.rescuedogs.me/bella.jpg",
    "original_image_url": "http://img/1.jpg",
    "status": "available",
    "properties": {"description": "Likes walks.", "good_with_dogs": True},
    "images": [PHOTO],
}
# A run whose gallery step had nothing new sends no "images" key
RESCRAPED = {key: value for key, value in BELLA.items() if key != "images"}


@pytest.fixture(autouse=True)
def fixed_today():
    with patch("utils.birth_dates.today_utc", return_value=TODAY):
        yield


@pytest.fixture
def service(pool):
    return DatabaseService(pool)


@pytest.fixture
def bella(service):
    animal_id, action = service.create_animal(BELLA)
    assert action == "added"
    return animal_id


def _sql(pool, sql, params=()):
    with pool.get_connection_context() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(sql, params)
        rows = cursor.fetchall() if cursor.description else []
        conn.commit()
    return rows


def _row(pool, animal_id):
    return _sql(pool, "SELECT * FROM animals WHERE id = %s", (animal_id,))[0]


@pytest.mark.database
@pytest.mark.integration
class TestCreateAnimal:
    def test_every_scraped_value_reaches_its_column(self, pool, bella):
        row = _row(pool, bella)

        assert {key: row[key] for key in BELLA} == BELLA
        assert (row["birth_date_min"], row["birth_date_max"], row["age_observed_at"]) == (subtract_months(TODAY, 24), subtract_months(TODAY, 24), TODAY)
        assert (row["animal_type"], row["language"], row["active"]) == ("dog", "en", True)
        assert (row["availability_confidence"], row["consecutive_scrapes_missing"]) == ("high", 0)
        assert row["created_at"] == row["updated_at"] == row["last_seen_at"] == row["last_scraped_at"]

    def test_a_null_byte_never_reaches_the_database(self, pool, service):
        animal_id, _ = service.create_animal({**BELLA, "properties": {"description": "Good\x00 girl"}})
        assert _row(pool, animal_id)["properties"] == {"description": "Good girl"}

    @pytest.mark.parametrize(
        "name, breed, slug",
        [
            ("Bella", "Labrador Mix", "bella-labrador-retriever-cross"),
            ("Luna", None, "luna"),
            ("", "Mixed Breed", "animal-mixed-breed"),
        ],
    )
    def test_the_slug_ends_with_the_id(self, pool, service, name, breed, slug):
        animal_id, _ = service.create_animal({"name": name, "breed": breed, "organization_id": ORG_ID, "external_id": "x-1", "adoption_url": "https://example.org/x-1"})
        assert _row(pool, animal_id)["slug"] == f"{slug}-{animal_id}"

    def test_a_taken_slug_gets_a_suffix(self, pool, service, bella):
        _sql(pool, "UPDATE animals SET slug = %s WHERE id = 9001", (f"max-beagle-{bella + 1}",))

        animal_id, _ = service.create_animal({**BELLA, "name": "Max", "external_id": "x-max"})

        assert (animal_id, _row(pool, animal_id)["slug"]) == (bella + 1, f"max-beagle-{bella + 1}-1")

    @pytest.mark.parametrize(
        "generated, slug",
        [
            pytest.param([RuntimeError("no slug")] * 2, "animal-x-bella-temp", id="no slug at all"),
            pytest.param(["bella-beagle", RuntimeError("no slug")], "bella-beagle-temp", id="no final slug"),
        ],
    )
    def test_a_dog_is_saved_even_when_its_slug_fails(self, pool, service, generated, slug):
        with patch("services.animal_data_preparation.generate_unique_animal_slug", side_effect=generated):
            animal_id, action = service.create_animal(BELLA)

        assert action == "added"
        assert _row(pool, animal_id)["slug"] == slug

    def test_the_same_dog_twice_is_an_error(self, service, bella):
        assert service.create_animal(BELLA) == (None, "error")


@pytest.mark.database
@pytest.mark.integration
class TestUpdateAnimal:
    def test_identical_data_writes_nothing(self, pool, service, bella):
        before = _row(pool, bella)

        assert service.update_animal(bella, RESCRAPED) == (bella, "no_change")
        assert service.update_animal(bella, BELLA) == (bella, "no_change"), "nor does the same gallery"
        assert _row(pool, bella) == before

    @pytest.mark.parametrize(
        "field, value",
        [
            ("name", "Bello"),
            ("breed", "Labrador Retriever"),
            ("breed_raw", "Beagle Mix"),
            ("breed_type", "crossbreed"),
            ("primary_breed", "Labrador Retriever"),
            ("secondary_breed", "Poodle"),
            ("breed_slug", "labrador-retriever"),
            ("breed_confidence", 0.5),
            ("age_text", "3 years"),
            ("sex", "Male"),
            ("primary_image_url", "https://images.rescuedogs.me/2.jpg"),
            ("status", "reserved"),
            ("size", "Medium"),
            ("standardized_size", "Large"),
            ("properties", {"description": "Likes long walks."}),
            ("images", [PHOTO, {**PHOTO, "url": "https://images.rescuedogs.me/b.jpg"}]),
        ],
    )
    def test_a_changed_field_is_written(self, pool, service, bella, field, value):
        before = _row(pool, bella)

        assert service.update_animal(bella, {**RESCRAPED, field: value}) == (bella, "updated")

        after = _row(pool, bella)
        assert after[field] == value
        assert after["updated_at"] > before["updated_at"]
        assert after["slug"] == before["slug"], "the page's URL never moves"
        assert after["active"] is (field != "status")
        if field != "images":
            assert after["images"] == BELLA["images"], "no images key: the stored gallery stays"

    def test_a_new_link_to_the_rescue_is_saved(self, pool, service, bella):
        """The conversion link: a moved dog page must not keep sending visitors to the old one (#866)."""
        moved = RESCRAPED | {"adoption_url": "https://example.org/dogs/bella"}
        assert service.update_animal(bella, moved)[1] == "updated"
        assert _row(pool, bella)["adoption_url"] == "https://example.org/dogs/bella"

    def test_an_update_marks_the_dog_seen_and_live(self, pool, service, bella):
        _sql(pool, "UPDATE animals SET active = false, status = 'unknown', consecutive_scrapes_missing = 3, availability_confidence = 'low' WHERE id = %s", (bella,))

        assert service.update_animal(bella, RESCRAPED) == (bella, "updated")

        row = _row(pool, bella)
        assert (row["active"], row["status"], row["consecutive_scrapes_missing"], row["availability_confidence"]) == (True, "available", 0, "high")

    def test_an_age_that_was_never_known_and_still_is_not_writes_nothing(self, service):
        ageless = {**RESCRAPED, "age_text": None, "age_min_months": None, "age_max_months": None}
        animal_id, _ = service.create_animal(ageless)
        assert service.update_animal(animal_id, ageless) == (animal_id, "no_change")

    @pytest.mark.parametrize("column, invented", [("age_text", "Unknown"), ("size", "Medium")])
    def test_an_invented_value_is_cleared(self, pool, service, column, invented):
        """#568: age and size are only what the rescue states; a stored guess goes."""
        known = {**RESCRAPED, "age_text": None, "age_min_months": None, "age_max_months": None}
        animal_id, _ = service.create_animal(known)
        _sql(pool, f"UPDATE animals SET {column} = %s WHERE id = %s", (invented, animal_id))

        assert service.update_animal(animal_id, known) == (animal_id, "updated")
        assert _row(pool, animal_id)[column] is None

    def test_an_unchanged_age_keeps_its_anchor_and_ages(self, pool, service):
        """#561: the site still says "2 years" a year later; the dog is 3 now, not 2 again."""
        year_ago = subtract_months(TODAY, 12)
        with patch("utils.birth_dates.today_utc", return_value=year_ago):
            animal_id, _ = service.create_animal(RESCRAPED)

        assert service.update_animal(animal_id, RESCRAPED) == (animal_id, "updated")

        row = _row(pool, animal_id)
        assert (row["age_min_months"], row["age_max_months"]) == (36, 36)
        assert (row["birth_date_min"], row["age_observed_at"]) == (subtract_months(year_ago, 24), year_ago)

    def test_a_published_birth_date_is_written(self, pool, service, bella):
        assert service.update_animal(bella, {**RESCRAPED, "date_of_birth": "01.2020"}) == (bella, "updated")
        assert _row(pool, bella)["birth_date_min"] == date(2020, 1, 1)

    def test_a_missing_animal_is_an_error_not_a_silent_success(self, service):
        assert service.update_animal(1, BELLA) == (None, "error")

    def test_a_new_photo_that_could_not_be_fetched_keeps_the_stored_one(self, pool, service, bella):
        fetched_nothing = RESCRAPED | {"primary_image_url": "http://img/new.jpg", "original_image_url": "http://img/new.jpg"}

        assert service.update_animal(bella, fetched_nothing) == (bella, "no_change")
        assert service.update_animal(bella, fetched_nothing | {"name": "Bella B"}) == (bella, "updated")

        row = _row(pool, bella)
        assert (row["primary_image_url"], row["original_image_url"]) == (BELLA["primary_image_url"], BELLA["original_image_url"])

    def test_a_new_photo_that_was_fetched_replaces_the_stored_one(self, pool, service, bella):
        fetched = RESCRAPED | {"primary_image_url": "https://images.rescuedogs.me/new.jpg", "original_image_url": "http://img/new.jpg"}

        assert service.update_animal(bella, fetched) == (bella, "updated")
        row = _row(pool, bella)
        assert (row["primary_image_url"], row["original_image_url"]) == ("https://images.rescuedogs.me/new.jpg", "http://img/new.jpg")

    def test_a_failed_update_costs_only_itself(self, pool, service, bella):
        """The one path that never used the pool: a failure there could take every later update with it (#859)."""
        assert service.update_animal(bella, {**RESCRAPED, "name": "x" * 1000}) == (None, "error")
        assert service.update_animal(bella, {**RESCRAPED, "name": "Bello"}) == (bella, "updated")

    def test_a_dropped_connection_costs_nothing(self, pool, service, bella):
        with pool.get_connection_context() as conn:
            pid = conn.info.backend_pid
        killer = psycopg2.connect(**get_database_config())
        with killer, killer.cursor() as cursor:
            cursor.execute("SELECT pg_terminate_backend(%s)", (pid,))
        killer.close()

        assert service.update_animal(bella, {**RESCRAPED, "name": "Bello"}) == (bella, "updated")


@pytest.mark.database
@pytest.mark.integration
class TestLookups:
    def test_an_existing_dog_is_found_by_its_rescue_and_external_id(self, service, bella):
        assert service.get_existing_animal("x-bella", ORG_ID)[:2] == (bella, "Bella")
        assert service.get_existing_animal("x-bella", 1) is None
        assert service.get_existing_animal("x-other", ORG_ID) is None

    @pytest.mark.parametrize(
        "change, skipped",
        [
            pytest.param("name = name", True, id="complete"),
            pytest.param("status = 'unknown'", False, id="gone, so it can come back"),
            pytest.param("primary_image_url = 'http://img/1.jpg'", False, id="photo upload failed (#457)"),
            pytest.param("images = NULL", False, id="no gallery yet (#487)"),
            pytest.param("""properties = '{"size_pending": true}'""", False, id="a growing puppy without a size (#631)"),
            pytest.param("properties = NULL", True, id="no properties"),
        ],
    )
    def test_which_stored_dogs_a_scrape_may_skip(self, pool, service, bella, change, skipped):
        _sql(pool, f"UPDATE animals SET {change} WHERE id = %s", (bella,))
        assert service.get_existing_external_ids(ORG_ID) == ({"x-bella"} if skipped else set())

    def test_stored_galleries_by_external_id(self, service, bella):
        assert service.get_images_by_external_id(ORG_ID) == {"x-bella": [PHOTO]}

    def test_unprofiled_dogs_are_the_available_ones_without_a_profile(self, pool, service, bella):
        _sql(pool, """UPDATE animals SET dog_profiler_data = '{"tagline": "Hi"}' WHERE organization_id = %s AND id <> %s""", (ORG_ID, bella))
        _sql(pool, """UPDATE animals SET dog_profiler_data = '{}', llm_processing_flags = '{"profile_failed_runs": 2}', properties = NULL WHERE id = 9001""")
        _sql(pool, "UPDATE animals SET dog_profiler_data = NULL, status = 'reserved' WHERE id = 9002")
        _sql(pool, "UPDATE animals SET dog_profiler_data = NULL, availability_confidence = 'low' WHERE id = 9003")
        _sql(pool, "UPDATE animals SET dog_profiler_data = NULL, active = false WHERE id = 9004")

        dogs = {dog["id"]: dog for dog in service.get_unprofiled_animals(ORG_ID)}

        assert set(dogs) == {bella, 9001}
        assert dogs[bella] == {"id": bella, "name": "Bella", "breed": "Beagle", "age_text": "2 years", "properties": BELLA["properties"], "profile_failed_runs": 0}
        assert (dogs[9001]["properties"], dogs[9001]["profile_failed_runs"]) == ({}, 2)

    def test_slugs_for_the_pages_to_purge(self, service):
        assert set(service.get_slugs_for_animals([9001, 9005, 1])) == {"test-male-dog", "beagle"}


@pytest.mark.database
@pytest.mark.integration
class TestScrapeLog:
    @pytest.mark.parametrize("metrics, stored", [({"rejected": 2}, {"rejected": 2}), ({"when": object()}, None), (None, None)])
    def test_a_run_is_opened_and_closed(self, pool, service, metrics, stored):
        """Metrics that aren't JSON still close the row, or it stays "running" (#557)."""
        log_id = service.create_scrape_log(ORG_ID)
        assert _sql(pool, "SELECT status, completed_at FROM scrape_logs WHERE id = %s", (log_id,)) == [{"status": "running", "completed_at": None}]

        assert service.complete_scrape_log(log_id, "warning", 10, 2, 1, error_message="low count", detailed_metrics=metrics, duration_seconds=3.5, data_quality_score=0.5)

        row = _sql(pool, "SELECT * FROM scrape_logs WHERE id = %s", (log_id,))[0]
        assert (row["status"], row["dogs_found"], row["dogs_added"], row["dogs_updated"], row["error_message"]) == ("warning", 10, 2, 1, "low count")
        assert (row["detailed_metrics"], float(row["duration_seconds"]), float(row["data_quality_score"])) == (stored, 3.5, 0.5)
        assert row["completed_at"] is not None


@pytest.mark.unit
@pytest.mark.parametrize(
    "call, answer",
    [
        (lambda s: s.get_existing_animal("x", 1), None),
        (lambda s: s.get_images_by_external_id(1), {}),
        (lambda s: s.create_animal(BELLA), (None, "error")),
        (lambda s: s.update_animal(1, BELLA), (None, "error")),
        (lambda s: s.create_scrape_log(1), None),
        (lambda s: s.complete_scrape_log(1, "error"), False),
        (lambda s: s.get_existing_external_ids(1), set()),
        (lambda s: s.get_unprofiled_animals(1), []),
        (lambda s: s.get_slugs_for_animals([1]), []),
    ],
)
def test_without_a_connection_every_call_answers_and_logs_an_error(call, answer):
    """A scrape must not die because one query failed."""
    logger = Mock()
    pool = Mock(get_connection_context=Mock(side_effect=RuntimeError("Could not acquire healthy connection")))

    assert call(DatabaseService(pool, logger=logger)) == answer
    logger.error.assert_called_once()


@pytest.mark.unit
def test_no_slugs_to_look_up_opens_no_connection():
    pool = Mock()
    assert DatabaseService(pool).get_slugs_for_animals([]) == []
    pool.get_connection_context.assert_not_called()


@pytest.mark.unit
class TestAsFloat:
    """breed_confidence used to be text; comparisons must stay numeric."""

    @pytest.mark.parametrize("value,expected", [(1, 1.0), (0.5, 0.5), ("0.75", 0.75), ("1", 1.0)])
    def test_numeric_values_convert(self, value, expected):
        assert _as_float(value) == expected

    @pytest.mark.parametrize("value", [None, "high", "", object()])
    def test_anything_uncomparable_becomes_none_rather_than_raising(self, value):
        assert _as_float(value) is None


@pytest.mark.unit
class TestScrapedColumns:
    def test_the_standardizers_fields_win(self):
        columns = scraped_columns({"name": "Luna", "breed": "Mixed", "standardized_breed": "Labrador Mix", "breed_category": "Sporting"})
        assert (columns["standardized_breed"], columns["breed_group"]) == ("Labrador Mix", "Sporting")

    def test_without_them_the_breed_is_standardized_here(self):
        columns = scraped_columns({"name": "Max", "breed": "Golden Retriever"})
        assert (columns["standardized_breed"], columns["breed_raw"]) == ("Golden Retriever", "Golden Retriever")

    def test_no_breed_is_stored_as_nothing(self):
        """Not "Unknown" (#568)."""
        columns = scraped_columns({"name": "NoBreed"})
        assert (columns["standardized_breed"], columns["breed_group"]) == (None, None)

    def test_an_age_is_read_from_its_text(self):
        assert scraped_columns({"name": "Rex", "age_text": "5 years"}, today=TODAY)["age_min_months"] == 60

    def test_a_breed_estimated_size_never_becomes_the_rescues(self):
        columns = scraped_columns({"name": "Tiny", "standardized_size": "Small"})
        assert (columns["size"], columns["standardized_size"]) == (None, "Small")
        assert scraped_columns({"name": "Tiny", "size": "small"})["standardized_size"] == "Small"
