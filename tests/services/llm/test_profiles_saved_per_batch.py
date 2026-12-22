"""Profiles are saved batch by batch, so a failure costs one batch and not the whole run (#858)."""

import asyncio
from unittest.mock import AsyncMock, Mock, patch

import psycopg2
import pytest

from config import DB_CONFIG
from scrapers.base_scraper import BaseScraper
from services.connection_pool import ConnectionPoolService
from services.llm.config import get_llm_config
from services.llm.database_updater import DatabaseUpdater
from services.llm.dog_profiler import DogProfilerPipeline
from services.llm.statistics_tracker import StatisticsTracker
from utils.config_models import OrganizationMetadata

DOGS = [{"id": 9000 + i} for i in range(1, 13)]  # seeded by conftest.manage_test_data


def _pipeline(updater, dry_run=False, process_dog=None) -> DogProfilerPipeline:
    pipeline = DogProfilerPipeline.__new__(DogProfilerPipeline)
    pipeline.dry_run = dry_run
    pipeline.database_updater = updater
    pipeline.statistics = StatisticsTracker()

    async def profile(dog):
        return {"dog_id": dog["id"], "description": f"Dog {dog['id']}"}

    pipeline.process_dog = process_dog or profile
    return pipeline


@pytest.fixture
def invalidate():
    with patch("services.revalidation_client.invalidate", new_callable=AsyncMock) as mock:
        yield mock


@pytest.mark.unit
class TestSavePerBatch:
    @staticmethod
    def _updater(outcomes):
        return Mock(save_results=AsyncMock(side_effect=outcomes), get_slugs=Mock(return_value=[]))

    def test_a_batch_that_cannot_be_saved_costs_only_itself(self, invalidate):
        updater = self._updater([True, False, True])

        saved = asyncio.run(_pipeline(updater).process_batch(DOGS, batch_size=5))

        assert [len(call.args[0]) for call in updater.save_results.await_args_list] == [5, 5, 2]
        assert [r["dog_id"] for r in saved] == [*range(9001, 9006), 9011, 9012]
        assert invalidate.await_count == 2, "only the pages of saved dogs"

    def test_a_dry_run_saves_and_purges_nothing(self, invalidate):
        updater = self._updater([])

        assert len(asyncio.run(_pipeline(updater, dry_run=True).process_batch(DOGS))) == 12

        updater.save_results.assert_not_awaited()
        invalidate.assert_not_awaited()

    def test_a_batch_without_a_single_profile_is_not_saved(self, invalidate):
        updater = self._updater([])
        assert asyncio.run(_pipeline(updater, process_dog=AsyncMock(return_value=None)).process_batch(DOGS)) == []
        updater.save_results.assert_not_awaited()


@pytest.mark.unit
def test_a_scrape_saves_profiles_through_its_own_pool():
    """Without the pool, saving falls back to one direct connection for the whole run."""

    class Scraper(BaseScraper):
        def collect_data(self):
            return []

    with patch("scrapers.base_scraper.ConfigLoader") as loader:
        config = loader.return_value.load_config.return_value
        config.metadata = OrganizationMetadata()
        config.get_scraper_config_dict.return_value = {"rate_limit_delay": 0, "max_retries": 1, "timeout": 10, "enable_llm_profiling": True, "llm_organization_id": 27}
        scraper = Scraper(config_id="test")
    database = Mock()
    scraper.attach(27, database_service=database, session_manager=Mock())

    with patch("services.llm.dog_profiler.DogProfilerPipeline") as pipeline:
        pipeline.return_value.process_batch = AsyncMock(return_value=[])
        pipeline.return_value.record_failed_runs.return_value = {}
        scraper.llm_handler.enrich_animals([{"id": 1, "data": {"name": "Buddy"}, "action": "create"}])

    assert pipeline.call_args.kwargs["connection_pool"] is database.connection_pool


@pytest.mark.database
@pytest.mark.integration
class TestAgainstTheDatabase:
    @pytest.fixture
    def pool(self):
        pool = ConnectionPoolService(DB_CONFIG, min_connections=1, max_connections=2)
        yield pool
        pool.close_all()

    @staticmethod
    def _profiled():
        conn = psycopg2.connect(**{k: v for k, v in DB_CONFIG.items() if v})
        with conn, conn.cursor() as cursor:
            cursor.execute("SELECT id, dog_profiler_data->>'description' FROM animals WHERE id BETWEEN 9001 AND 9012 AND dog_profiler_data->>'description' LIKE 'Dog%'")
            rows = dict(cursor.fetchall())
        conn.close()
        return rows

    def test_a_crash_in_batch_3_keeps_batches_1_and_2(self, pool, invalidate):
        async def profile(dog):
            if dog["id"] == 9011:
                raise KeyboardInterrupt("killed in batch 3")
            return {"dog_id": dog["id"], "description": f"Dog {dog['id']}"}

        with pytest.raises(KeyboardInterrupt):
            asyncio.run(_pipeline(DatabaseUpdater(pool), process_dog=profile).process_batch(DOGS, batch_size=5))

        assert sorted(self._profiled()) == list(range(9001, 9011))

    def test_a_null_byte_does_not_lose_the_batch(self, pool, invalidate):
        """Postgres refuses it in JSON, so one such answer failed every dog saved with it."""

        async def profile(dog):
            return {"dog_id": dog["id"], "description": "Dog\x00 one", "personality_traits": ["cal\x00m"]}

        assert len(asyncio.run(_pipeline(DatabaseUpdater(pool), process_dog=profile).process_batch(DOGS[:2]))) == 2
        assert self._profiled() == {9001: "Dog one", 9002: "Dog one"}


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, ""])
def test_without_the_variable_the_pinned_model_is_used(monkeypatch, value):
    monkeypatch.delenv("LLM_DEFAULT_MODEL", raising=False)
    if value is not None:
        monkeypatch.setenv("LLM_DEFAULT_MODEL", value)
    get_llm_config.cache_clear()
    try:
        assert get_llm_config().default_model == "google/gemini-3.8-flash"
    finally:
        get_llm_config.cache_clear()
