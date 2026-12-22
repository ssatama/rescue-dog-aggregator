"""Which dogs are still listed, end to end: real pool, real session manager, real scrape_logs (#856).

With the partial-scrape guard switched off, every test used to pass.
"""

from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import pytest

from config import DB_CONFIG
from scrapers.base_scraper import BaseScraper
from services.connection_pool import ConnectionPoolService
from services.session_manager import SessionManager
from utils.config_models import OrganizationMetadata
from utils.secure_scraper_loader import SecureScraperLoader

ORG_ID = 901  # seeded by conftest.manage_test_data, with animals 9001-9014
# conftest replaces it for every test; this is the real one
REAL_INJECT_SERVICES = SecureScraperLoader._inject_services

pytestmark = [pytest.mark.database, pytest.mark.integration]


@pytest.fixture
def pool():
    pool = ConnectionPoolService(DB_CONFIG, min_connections=1, max_connections=3)
    yield pool
    pool.close_all()


def _sql(pool, sql, params=()):
    with pool.get_connection_context() as conn, conn.cursor() as cursor:
        cursor.execute(sql, params)
        rows = cursor.fetchall() if cursor.description else None
        conn.commit()
    return rows


@pytest.fixture
def listed_dogs(pool):
    """The seeded dogs, all available and seen in the last run."""
    _sql(pool, "DELETE FROM scrape_logs WHERE organization_id = %s", (ORG_ID,))
    _sql(
        pool,
        """UPDATE animals SET external_id = 'ext-' || id, consecutive_scrapes_missing = 0, last_seen_at = NULL,
                  status = 'available', active = true, availability_confidence = 'high'
           WHERE organization_id = %s""",
        (ORG_ID,),
    )
    yield [row[0] for row in _sql(pool, "SELECT external_id FROM animals WHERE organization_id = %s ORDER BY id", (ORG_ID,))]
    _sql(pool, "DELETE FROM scrape_logs WHERE organization_id = %s", (ORG_ID,))


def _history(pool, runs):
    """scrape_logs rows, oldest first: a count, or (count, status)."""
    for i, run in enumerate(runs):
        count, status = run if isinstance(run, tuple) else (run, "success")
        started = datetime.now() - timedelta(days=len(runs) - i)
        _sql(pool, "INSERT INTO scrape_logs (organization_id, started_at, dogs_found, status) VALUES (%s, %s, %s, %s)", (ORG_ID, started, count, status))


class _Scraper(BaseScraper):
    def collect_data(self):
        return []


def _scraper():
    with patch("scrapers.base_scraper.ConfigLoader") as loader:
        config = Mock()
        config.metadata = OrganizationMetadata()
        config.get_scraper_config_dict.return_value = {"rate_limit_delay": 0, "max_retries": 1, "timeout": 10}
        config.get_display_name.return_value = "Test Rescue"
        loader.return_value.load_config.return_value = config
        return _Scraper(config_id="test")


def _finish_run(pool, found):
    """The end of a run that listed `found`: the scraper, with what it alerted."""
    scraper = _scraper()
    scraper.attach(ORG_ID, database_service=Mock(), session_manager=SessionManager(DB_CONFIG, ORG_ID, connection_pool=pool))
    scraper.session_manager.start_scrape_session()
    scraper.animals_found = len(found)
    for external_id in found:
        scraper.session_manager.record_found_animal(external_id)
    scraper.alerts = []
    with (
        patch("scrapers.run_reporting.alert_partial_failure", side_effect=lambda **k: scraper.alerts.append("few")),
        patch("scrapers.stale_detection.alert_many_dogs_retired", side_effect=lambda *a, **k: scraper.alerts.append("retired")),
    ):
        scraper._finalize_scrape([], Mock(save_errors=0))
    return scraper


def _missing(pool):
    return dict(_sql(pool, "SELECT external_id, consecutive_scrapes_missing FROM animals WHERE organization_id = %s", (ORG_ID,)))


LOW = (25, "warning")


@pytest.mark.parametrize(
    "history, found, partial",
    [
        pytest.param([60] * 9, 58, False, id="a normal run"),
        pytest.param([60] * 9, 30, False, id="exactly half"),
        pytest.param([60] * 9, 29, True, id="under half"),
        pytest.param([60] * 9, 0, True, id="nothing"),
        pytest.param([4] * 9, 2, True, id="under the absolute minimum"),
        pytest.param([], 3, False, id="a new rescue"),
        pytest.param([], 2, True, id="a new rescue with almost nothing"),
        pytest.param([60, 60], 10, False, id="too little history to compare with"),
        pytest.param([60] * 9 + [LOW], 25, True, id="a drop, second run"),
        pytest.param([60] * 9 + [LOW] * 2, 25, True, id="a drop, third run"),
        pytest.param([60] * 9 + [LOW] * 3, 25, False, id="a lasting drop is accepted after three runs"),
        pytest.param([400] * 9 + [LOW] * 3, 25, False, id="however large it is"),
        pytest.param([60] * 9 + [LOW, LOW, 60], 25, True, id="a good run starts the count again"),
        pytest.param([60] * 9 + [(0, "warning")] * 3, 25, True, id="empty runs say nothing about the count"),
        pytest.param([60] * 9 + [(25, "error")] * 3, 25, True, id="nor do failed ones"),
        pytest.param([(60, "warning")] * 3, 25, True, id="a rescue whose runs always warn has a baseline too"),
    ],
)
def test_which_runs_count_as_partial(pool, listed_dogs, history, found, partial):
    _history(pool, history)
    assert SessionManager(DB_CONFIG, ORG_ID, connection_pool=pool).detect_partial_failure(found) is partial


def test_a_partial_run_ages_no_dog(pool, listed_dogs):
    _history(pool, [len(listed_dogs)] * 3)

    scraper = _finish_run(pool, listed_dogs[:3])

    assert set(_missing(pool).values()) == {0}
    assert scraper.alerts == ["few"]


def test_a_normal_run_ages_only_the_dogs_it_did_not_list(pool, listed_dogs):
    _history(pool, [len(listed_dogs)] * 3)
    gone = listed_dogs[-1]

    scraper = _finish_run(pool, listed_dogs[:-1])

    assert {dog for dog, missed in _missing(pool).items() if missed} == {gone}
    assert scraper.alerts == [] and scraper._run_notes == []


def test_losing_a_third_of_the_listing_is_a_warning_and_not_a_block(pool, listed_dogs):
    """MISIs went 164 -> 100 -> 163, logged as success each time."""
    _history(pool, [len(listed_dogs)] * 3)
    kept = listed_dogs[: len(listed_dogs) * 2 // 3]

    scraper = _finish_run(pool, kept)

    assert scraper.alerts == ["few"]
    assert scraper._run_notes == [f"Only {len(kept)} dogs found, usually about {len(listed_dogs)}"]
    assert {dog for dog, missed in _missing(pool).items() if missed} == set(listed_dogs) - set(kept)


def test_a_third_miss_retires_the_dogs_and_a_large_share_is_a_warning(pool, listed_dogs):
    kept, gone = listed_dogs[:-5], listed_dogs[-5:]
    _history(pool, [len(kept)] * 3)

    first, second, third = (_finish_run(pool, kept) for _ in range(3))

    active = dict(_sql(pool, "SELECT external_id, active FROM animals WHERE organization_id = %s", (ORG_ID,)))
    assert {dog for dog, is_active in active.items() if not is_active} == set(gone)
    assert (first.alerts, second.alerts, third.alerts) == ([], [], ["retired"])
    assert third._run_notes == [f"5 dogs no longer listed, {len(kept)} still are"]


@pytest.mark.parametrize("found, warns", [(75, False), (74, True)])
def test_fewer_than_three_quarters_of_the_usual_count_is_a_warning(pool, listed_dogs, found, warns):
    _history(pool, [100] * 3)
    scraper = _finish_run(pool, [f"new-{i}" for i in range(found)])
    assert scraper.alerts == (["few"] if warns else [])


@pytest.mark.parametrize("retired, found, warns", [(5, 14, True), (5, 15, False), (4, 1, False)])
def test_more_than_a_quarter_and_at_least_five_dogs_retired_is_a_warning(retired, found, warns):
    scraper = _scraper()
    scraper.session_manager = Mock(retired_animal_ids=list(range(retired)))
    with patch("scrapers.stale_detection.alert_many_dogs_retired", side_effect=RuntimeError("Sentry down")) as alert:
        scraper._warn_if_many_retired(found)  # a failing alert doesn't end the run
    assert alert.called is warns


def test_the_services_a_real_run_gets_can_tell_which_dogs_are_listed(pool, listed_dogs):
    """Every other test replaces _inject_services, so nothing checked what it builds."""
    _history(pool, [len(listed_dogs)] * 3)
    scraper = _scraper()
    synced = Mock(success=True, organization_id=ORG_ID)
    with patch("utils.organization_sync_service.create_default_sync_service") as sync:
        sync.return_value.sync_single_organization.return_value = synced
        REAL_INJECT_SERVICES(SecureScraperLoader(), scraper)
    try:
        assert scraper.organization_id == ORG_ID
        assert scraper.session_manager.connection_pool is scraper.database_service.connection_pool is not None
        assert scraper.session_manager.detect_partial_failure(3) is True

        scraper.session_manager.start_scrape_session()
        for external_id in listed_dogs[1:]:
            scraper.session_manager.record_found_animal(external_id)
        assert scraper.session_manager.mark_found_animals_as_seen() == len(listed_dogs) - 1
        assert scraper.session_manager.update_stale_data_detection() is True
    finally:
        for service in scraper._injected_services:
            getattr(service, "close_all", None) and service.close_all()

    assert {dog for dog, missed in _missing(pool).items() if missed} == {listed_dogs[0]}
