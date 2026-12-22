"""Tests for services.revalidation_client: retries, a loud final failure, and never raising."""

import logging
import threading
from unittest.mock import patch

import httpx
import pytest

from services import revalidation_client
from services.revalidation_client import invalidate, invalidate_sync

URL = "https://www.rescuedogs.me/api/revalidate"


def _answer(status: int) -> httpx.Response:
    return httpx.Response(status, request=httpx.Request("POST", URL))


@pytest.fixture
def post(monkeypatch):
    monkeypatch.setenv("REVALIDATION_TOKEN", "secret\n")
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    with patch.object(revalidation_client.httpx, "post", return_value=_answer(200)) as mock:
        yield mock


def _levels(caplog) -> list[str]:
    return [r.levelname for r in caplog.records if r.name == revalidation_client.logger.name]


@pytest.mark.unit
class TestInvalidateSync:
    @pytest.mark.parametrize("environment, level", [("production", "ERROR"), ("development", "WARNING")])
    def test_a_missing_token_is_an_error_only_in_production(self, monkeypatch, caplog, post, environment, level):
        monkeypatch.delenv("REVALIDATION_TOKEN")
        monkeypatch.setattr(revalidation_client, "ENVIRONMENT", environment)

        invalidate_sync(tags=["animals"])

        post.assert_not_called()
        assert _levels(caplog) == [level]

    @pytest.mark.parametrize("tags, paths", [((), ()), (["", None], [""])])
    def test_nothing_to_invalidate_sends_nothing(self, post, tags, paths):
        invalidate_sync(tags=tags, paths=paths)
        post.assert_not_called()

    def test_posts_with_token_and_payload(self, post):
        invalidate_sync(tags=["animals", "", None], paths=["", "/dogs/buddy"])

        post.assert_called_once_with(
            URL,
            headers={"x-revalidate-token": "secret"},
            json={"tags": ["animals"], "paths": ["/dogs/buddy"]},
            timeout=5.0,
        )

    def test_uses_custom_frontend_url(self, monkeypatch, post):
        monkeypatch.setenv("FRONTEND_URL", "https://staging.example.com/")
        invalidate_sync(tags=["foo"])
        assert post.call_args.args[0] == "https://staging.example.com/api/revalidate"

    @pytest.mark.parametrize("failure", [httpx.ReadTimeout("slow"), _answer(500)])
    def test_fails_once_then_works(self, post, caplog, stub_clock, failure):
        post.side_effect = [failure, _answer(200)]

        with caplog.at_level(logging.INFO):
            invalidate_sync(tags=["animals"])

        assert post.call_count == 2
        assert _levels(caplog) == ["WARNING", "INFO"]
        assert stub_clock.calls == [2.0]

    @pytest.mark.parametrize("failure", [httpx.ConnectError("refused"), _answer(401)])
    def test_always_fails_is_one_error_and_never_raises(self, post, caplog, failure):
        post.side_effect = [failure] * 3

        invalidate_sync(tags=["animals"])

        assert post.call_count == 3
        assert _levels(caplog) == ["WARNING", "WARNING", "ERROR"]
        assert "secret" not in caplog.text

    def test_an_unexpected_error_is_logged_with_its_traceback(self, post, caplog):
        post.side_effect = TypeError("boom")

        invalidate_sync(tags=["foo"])

        assert _levels(caplog) == ["ERROR"]
        assert "TypeError: boom" in caplog.text


@pytest.mark.unit
@pytest.mark.asyncio
async def test_the_async_version_does_the_same_without_blocking_the_loop(post):
    threads = []
    post.side_effect = lambda *a, **k: threads.append(threading.current_thread()) or _answer(200)

    await invalidate(tags=["animals"], paths=["/x"])

    assert len(threads) == 1 and threads[0] is not threading.current_thread()
    assert post.call_args.kwargs["json"] == {"tags": ["animals"], "paths": ["/x"]}
