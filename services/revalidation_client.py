"""Cache invalidation for the Next.js frontend.

Posts to the /api/revalidate endpoint with a list of tags and/or paths so
the Next.js Full Route Cache regenerates affected pages on the next request.
Dog pages stay cached for 30 days otherwise, and no later run repeats a missed
call, so it is tried three times and a final failure is an ERROR, which Sentry
reports (#857).

Nothing is ever raised: a scrape must not break because of this step.
"""

import asyncio
import logging
import os
import time
from collections.abc import Iterable
from typing import Final

import httpx

from config import ENVIRONMENT

logger = logging.getLogger(__name__)

_DEFAULT_FRONTEND_URL: Final = "https://www.rescuedogs.me"
_REVALIDATE_PATH: Final = "/api/revalidate"
_HTTP_TIMEOUT_SECONDS: Final = 5.0
_RETRY_WAITS_SECONDS: Final = (2.0, 5.0)


def invalidate_sync(tags: Iterable[str] = (), paths: Iterable[str] = ()) -> None:
    """Expire the frontend pages with these tags or paths."""
    # A trailing newline would make httpx quote the token in its error
    token = os.getenv("REVALIDATION_TOKEN", "").strip()
    if not token:
        level = logging.ERROR if ENVIRONMENT == "production" else logging.WARNING
        logger.log(level, "REVALIDATION_TOKEN not set; skipping cache invalidation")
        return

    payload = {"tags": [t for t in tags if t], "paths": [p for p in paths if p]}
    if not payload["tags"] and not payload["paths"]:
        return

    url = f"{os.getenv('FRONTEND_URL', _DEFAULT_FRONTEND_URL).rstrip('/')}{_REVALIDATE_PATH}"
    try:
        for wait in (*_RETRY_WAITS_SECONDS, None):
            try:
                httpx.post(url, headers={"x-revalidate-token": token}, json=payload, timeout=_HTTP_TIMEOUT_SECONDS).raise_for_status()
            except httpx.HTTPError as e:
                if wait is None:
                    logger.error("cache invalidation failed, pages may stay stale for weeks: url=%s payload=%s err=%r", url, payload, e)
                    return
                logger.warning("cache invalidation failed, trying again in %.0fs: %r", wait, e)
                time.sleep(wait)
            else:
                logger.info("cache invalidated: %s", payload)
                return
    except Exception:
        logger.exception("cache invalidation unexpected error: url=%s payload=%s", url, payload)


async def invalidate(tags: Iterable[str] = (), paths: Iterable[str] = ()) -> None:
    """``invalidate_sync`` for ``async def`` callers: waits without blocking the event loop."""
    await asyncio.to_thread(invalidate_sync, tags, paths)
