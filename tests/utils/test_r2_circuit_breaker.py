"""After five failures within a minute, R2 uploads stop for a minute."""

import time
from unittest.mock import patch

import pytest

from utils.r2_service import R2Service

PHOTO = "https://rescue.example/dogs/rex.jpg"


@pytest.fixture(autouse=True)
def fresh_breaker(monkeypatch):
    monkeypatch.setattr(R2Service, "_failure_times", [])
    monkeypatch.setattr(R2Service, "_circuit_breaker_open", False)
    monkeypatch.setattr(R2Service, "_circuit_breaker_until", 0)
    monkeypatch.setattr(R2Service, "_check_configuration", lambda: True)


def _fail(times: int) -> None:
    for _ in range(times):
        R2Service.track_upload_failure()


@pytest.mark.unit
class TestCircuitBreaker:
    def test_an_open_breaker_skips_the_upload(self):
        _fail(5)

        with patch.object(R2Service, "_store_image_with_size") as store:
            assert R2Service.upload_image_with_size(PHOTO, "Rex", "Rescue") is None
            assert R2Service.upload_image_from_url(PHOTO, "Rex", "Rescue") == (PHOTO, False)
        store.assert_not_called()

    def test_it_closes_after_a_minute(self):
        _fail(5)
        assert R2Service.is_circuit_breaker_open()

        with patch("utils.r2_service.time.time", return_value=time.time() + 61):
            assert not R2Service.is_circuit_breaker_open()

    def test_failures_spread_over_time_dont_open_it(self):
        start = time.time()
        for minute in range(8):
            with patch("utils.r2_service.time.time", return_value=start + minute * 61):
                _fail(1)
                assert not R2Service.is_circuit_breaker_open()
