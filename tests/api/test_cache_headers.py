"""Cache headers for normal, admin and error responses."""

import asyncio

import pytest
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.main import global_exception_handler
from api.middleware.cache_headers import CacheHeadersMiddleware

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.add_middleware(CacheHeadersMiddleware)

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    def answer(path: str, status: int = 200):
        return Response(status_code=status, content="{}")

    return TestClient(app)


def test_an_unhandled_error_is_not_cached():
    """The handler answers outside the middleware, so it sets the header itself (#866)."""
    request = Request({"type": "http", "method": "GET", "path": "/api/animals/", "headers": [], "query_string": b"", "server": ("test", 80), "scheme": "http"})
    response = asyncio.run(global_exception_handler(request, RuntimeError("boom")))
    assert (response.status_code, response.headers["cache-control"]) == (500, "no-store")


@pytest.mark.parametrize(
    "url, max_age, stale",
    [
        ("/api/animals/", 900, 120),
        ("/api/animals/?curation_type=random", 900, 120),
        ("/api/animals/?curation_type=recent", 300, 60),
        ("/api/animals/?curation_type=recent_with_fallback", 300, 60),
        ("/api/animals/?curation_type=diverse", 3600, 300),
        ("/api/animals/bella-labrador-123", 1800, 300),
        ("/api/animals/id/123", 1800, 300),
        ("/api/animals/meta/breeds", 86400, 3600),
        ("/api/animals/breeds/stats", 3600, 600),
        ("/api/animals/statistics", 3600, 600),
        ("/api/organizations/", 3600, 600),
        ("/api/dogs/swipe", 900, 120),
    ],
)
def test_public_data_is_cached(client, url, max_age, stale):
    headers = client.get(url).headers
    assert headers["Cache-Control"] == f"public, max-age={max_age}, stale-while-revalidate={stale}"
    assert headers["CDN-Cache-Control"] == f"public, max-age={max_age}, stale-while-revalidate={stale}, s-maxage={max_age}"
    assert headers["Vary"] == "Accept, Accept-Encoding, Origin"


@pytest.mark.parametrize("path", ["/", "/health", "/api/admin/query", "/api/monitoring/scrapers", "/api/llm/stats"])
def test_admin_and_live_answers_are_never_stored(client, path):
    headers = client.get(path).headers
    assert headers["Cache-Control"] == "no-store"
    assert "CDN-Cache-Control" not in headers


@pytest.mark.parametrize("status", [401, 404, 422, 500, 503])
@pytest.mark.parametrize("path", ["/api/animals/", "/api/animals/bella", "/api/monitoring/scrapers"])
def test_errors_are_never_stored(client, path, status):
    headers = client.get(path, params={"status": status}).headers
    assert headers["Cache-Control"] == "no-store"
    assert "CDN-Cache-Control" not in headers


def test_posts_and_redirects_get_no_public_cache(client):
    assert "Cache-Control" not in client.post("/api/animals/").headers
    assert "Cache-Control" not in client.get("/api/animals/", params={"status": 307}, follow_redirects=False).headers


def test_the_response_time_is_reported(client):
    assert float(client.get("/api/animals/").headers["X-Response-Time"]) >= 0
