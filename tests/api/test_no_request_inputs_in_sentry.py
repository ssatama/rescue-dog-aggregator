"""Sentry gets no query strings or client IPs: they hold what a visitor searched for.

The MCP server's privacy policy promises that search inputs are not stored.
"""

import asyncio
import contextlib
import json
from random import randint
from typing import Any
from uuid import uuid4

import pytest
import sentry_sdk
from fastapi import FastAPI
from starlette.requests import Request

from api.main import global_exception_handler
from api.middleware.sentry_middleware import SentryTimeoutMiddleware
from api.monitoring import init_sentry

pytestmark = pytest.mark.unit

# Made at run time: Sentry quotes source lines in stack traces, this file's included
WORDS, FILTER = uuid4().hex, uuid4().hex
QUERY = f"search={WORDS}&{FILTER}=true"
IP = f"203.0.113.{randint(100, 254)}"


@pytest.fixture
def sent(monkeypatch):
    """Everything the production Sentry setup sends, captured instead."""
    items: list[str] = []
    real_init = sentry_sdk.init
    previous_client = sentry_sdk.get_global_scope().client

    class Capture(sentry_sdk.transport.Transport):
        def capture_envelope(self, envelope: Any) -> None:
            items.extend(json.dumps(item.payload.json, default=str) for item in envelope.items if item.payload.json)

    def init(**options: Any) -> None:
        real_init(**options | {"transport": Capture, "traces_sample_rate": 1.0})

    monkeypatch.setenv("SENTRY_DSN_BACKEND", "https://test@sentry.io/123")
    monkeypatch.setattr(sentry_sdk, "init", init)
    init_sentry("production")
    yield items
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(previous_client)


def get_dogs(app: FastAPI) -> None:
    """A search from a visitor. Not through TestClient: Sentry records its outgoing request too."""
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": "/api/animals/",
        "raw_path": b"/api/animals/",
        "root_path": "",
        "query_string": QUERY.encode(),
        "headers": [(b"host", b"api.rescuedogs.me"), (b"x-forwarded-for", IP.encode()), (b"cf-connecting-ip", IP.encode()), (b"true-client-ip", IP.encode())],
        "client": (IP, 1234),
        "server": ("api.rescuedogs.me", 443),
    }

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        pass

    with contextlib.suppress(RuntimeError, TimeoutError):  # raised again once reported
        asyncio.run(app(scope, receive, send))


def assert_clean(sent: list[str]) -> None:
    sentry_sdk.flush()
    assert sent
    for text in sent:
        leaked = [name for name, value in (("words", WORDS), ("filter", FILTER), ("ip", IP)) if value in text]
        assert not leaked


def test_errors_and_traces_leave_out_the_query_string(sent):
    app = FastAPI()

    @app.get("/api/animals/")
    def fail():
        raise RuntimeError("boom")

    get_dogs(app)

    assert_clean(sent)
    assert any("boom" in text for text in sent)
    assert any('"type": "transaction"' in text for text in sent)


def test_a_timeout_report_has_the_path_only(sent, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    app = FastAPI()
    app.add_middleware(SentryTimeoutMiddleware, timeout_seconds=0.01)

    @app.get("/api/animals/")
    async def slow():
        await asyncio.Event().wait()

    get_dogs(app)

    assert_clean(sent)
    assert any("Request timeout: GET /api/animals/" in text for text in sent)


def test_the_unhandled_error_report_has_the_path_only(sent):
    request = Request({"type": "http", "method": "GET", "path": "/api/animals/", "headers": [], "query_string": QUERY.encode(), "server": ("test", 80), "scheme": "http"})
    asyncio.run(global_exception_handler(request, RuntimeError("boom")))

    assert_clean(sent)
