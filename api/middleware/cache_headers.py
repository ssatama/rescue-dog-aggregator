import time

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

# Behind the admin key, or only true at this moment
NO_STORE_PREFIXES = ("/health", "/api/admin", "/api/llm", "/api/monitoring", "/api/sentry-test")


def cache_seconds(path: str, curation_type: str = "") -> tuple[int, int]:
    """How long a successful GET stays fresh, and how long a stale copy may be shown while it refreshes."""
    if "/meta/" in path:
        return 86400, 3600
    if "/statistics" in path or "/stats" in path:
        return 3600, 600
    if path.rstrip("/") == "/api/animals":
        if curation_type.startswith("recent"):
            return 300, 60
        if curation_type == "diverse":
            return 3600, 300
        return 900, 120
    if path.startswith("/api/animals/") and (path.count("/") == 3 or "/id/" in path):  # one dog
        return 1800, 300
    if path.startswith("/api/organizations"):
        return 3600, 600
    return 900, 120


class CacheHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        response.headers["X-Response-Time"] = f"{time.time() - start_time:.3f}"

        path = request.url.path
        if response.status_code >= 400 or path == "/" or path.startswith(NO_STORE_PREFIXES):
            response.headers["Cache-Control"] = "no-store"
        elif request.method == "GET" and response.status_code == 200:
            max_age, stale = cache_seconds(path, request.query_params.get("curation_type", "").lower())
            cache_control = f"public, max-age={max_age}, stale-while-revalidate={stale}"
            response.headers["Cache-Control"] = cache_control
            response.headers["CDN-Cache-Control"] = f"{cache_control}, s-maxage={max_age}"
            # Origin: the CORS headers differ per origin
            response.headers["Vary"] = "Accept, Accept-Encoding, Origin"

        return response
