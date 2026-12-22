"""A burst of requests must queue for a connection, not fail with a 503 (#850)."""

import asyncio
import inspect

import httpx
import pytest
from fastapi.routing import APIRoute

from api.database import initialize_pool
from api.database.connection_pool import POOL_SIZE, ConnectionPool
from api.dependencies import POOLED_CURSOR, get_pooled_db_cursor
from api.main import app
from api.routes import animals, enhanced_animals, monitoring, organizations, search, swipe


def _pooled_routes() -> list[APIRoute]:
    routes = [r for module in (app, animals.router, enhanced_animals.router, monitoring.router, organizations.router, search.router, swipe.router) for r in module.routes if isinstance(r, APIRoute)]
    return [r for r in routes if any(d.call is get_pooled_db_cursor for d in r.dependant.dependencies)]


@pytest.mark.unit
def test_every_pooled_route_shares_the_limit_and_leaves_the_event_loop_free():
    routes = _pooled_routes()
    assert len(routes) > 25

    for route in routes:
        # psycopg2 blocks, so an `async def` route would stop every other request
        assert not inspect.iscoroutinefunction(route.endpoint), f"{route.path} must be a plain def"
        # A new Depends() would get a limit of its own
        assert any(p.default is POOLED_CURSOR for p in inspect.signature(route.endpoint).parameters.values()), route.path


@pytest.mark.database
def test_a_hundred_requests_at_once_all_succeed(monkeypatch):
    initialize_pool()
    monkeypatch.setattr(app, "dependency_overrides", {})

    most_in_use = 0
    acquire = ConnectionPool._acquire_connection_with_retry

    def counting_acquire(self):
        nonlocal most_in_use
        conn = acquire(self)
        most_in_use = max(most_in_use, len(self._pool._used))
        return conn

    monkeypatch.setattr(ConnectionPool, "_acquire_connection_with_retry", counting_acquire)

    async def burst() -> list[int]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            responses = await asyncio.gather(*(client.get("/api/animals/?limit=5") for _ in range(100)))
        return [r.status_code for r in responses]

    assert asyncio.run(burst()) == [200] * 100
    assert 1 < most_in_use <= POOL_SIZE
