"""Which dogs a scrape marks as seen, and what happens to the others.

mark_found_animals_as_seen() once marked every available dog, not only those the
scraper found, and about 3,300 stale dogs stayed on the site.
"""

from unittest.mock import Mock

import pytest

from services.session_manager import SessionManager

ORG_ID = 901  # seeded by conftest.manage_test_data, with animals 9001-9014


@pytest.fixture
def offline():
    """A session manager for what needs no database."""
    return SessionManager(Mock(), organization_id=1)


@pytest.mark.unit
class TestFoundDogs:
    def test_each_dog_counts_once(self, offline):
        for external_id in ("dog-1", "dog-2", "dog-1", "", None):
            offline.record_found_animal(external_id)
        assert offline.found_external_ids == {"dog-1", "dog-2"}
        assert offline.get_found_external_ids_count() == 2

    def test_a_new_session_starts_empty(self, offline):
        offline.record_found_animal("dog-1")
        offline.start_scrape_session()
        assert offline.get_found_external_ids_count() == 0

    def test_nothing_found_asks_nothing(self, offline):
        offline.start_scrape_session()
        assert offline.mark_found_animals_as_seen() == 0
        offline.connection_pool.get_connection_context.assert_not_called()

    def test_without_a_session_nothing_is_marked(self, offline):
        offline.record_found_animal("dog-1")
        assert offline.mark_found_animals_as_seen() == 0
        assert offline.mark_animal_as_seen(1) is False
        assert offline.update_stale_data_detection() is False
        offline.connection_pool.get_connection_context.assert_not_called()

    def test_without_a_connection_stale_detection_must_not_run(self, offline):
        """None tells the scraper to skip it; 0 means nothing was found (#558)."""
        offline.connection_pool.get_connection_context.side_effect = RuntimeError("pool exhausted")
        offline.start_scrape_session()
        offline.record_found_animal("dog-1")

        assert offline.mark_found_animals_as_seen() is None
        assert offline.mark_animal_as_seen(1) is False
        assert offline.update_stale_data_detection() is False
        assert offline.detect_partial_failure(50) is True


@pytest.mark.database
@pytest.mark.integration
class TestAgainstTheDatabase:
    @pytest.fixture
    def run(self, pool):
        with pool.get_connection_context() as conn, conn.cursor() as cursor:
            cursor.execute("UPDATE animals SET external_id = 'ext-' || id, last_seen_at = NULL WHERE organization_id = %s", (ORG_ID,))
            conn.commit()

        def run(*found):
            session = SessionManager(pool, ORG_ID)
            session.start_scrape_session()
            for external_id in found:
                session.record_found_animal(external_id)
            marked = session.mark_found_animals_as_seen()
            assert session.update_stale_data_detection() is True
            return session, marked

        return run

    @staticmethod
    def _dog(pool, animal_id):
        with pool.get_connection_context() as conn, conn.cursor() as cursor:
            cursor.execute("SELECT consecutive_scrapes_missing, availability_confidence, status, active FROM animals WHERE id = %s", (animal_id,))
            return cursor.fetchone()

    def test_a_missing_dog_goes_offline_on_the_third_miss(self, pool, run):
        states, retired = [], []
        for _ in range(3):
            session, marked = run("ext-9001", "ext-9002", "ext-not-stored")
            assert marked == 2, "only the dogs that were found"
            states.append(self._dog(pool, 9003))
            retired.append(9003 in session.retired_animal_ids)

        assert states == [(1, "medium", "available", True), (2, "low", "available", True), (3, "low", "unknown", False)]
        assert retired == [False, False, True]
        assert self._dog(pool, 9001) == (0, "high", "available", True)

    def test_a_retired_dog_is_left_alone_by_later_runs(self, pool, run):
        for _ in range(5):
            run("ext-9001")

        assert self._dog(pool, 9003) == (3, "low", "unknown", False)

    def test_a_saved_dog_is_seen_and_live_again(self, pool, run):
        """Its cached page still says "no longer listed", so a dog that came back is noted for a purge."""
        for _ in range(3):
            run("ext-9001")
        session = SessionManager(pool, ORG_ID)
        session.start_scrape_session()

        assert session.mark_animal_as_seen(9003) is True
        assert session.mark_animal_as_seen(9001) is True

        assert self._dog(pool, 9003)[:2] == (0, "high")
        assert self._dog(pool, 9003)[3] is True
        assert session.reactivated_animal_ids == [9003], "a dog seen on every run must not be purged on every run"
