"""Security headers and a small rate limiter."""
import time
from collections import deque

from fastapi import HTTPException, Request

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"


async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(HEADERS)
    if request.url.path not in ("/docs", "/redoc"):  # the API docs load CDN scripts
        response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/assets/"):  # file names contain a content hash
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


class RateLimit:
    """At most `limit` calls per minute across all users (in memory)."""

    def __init__(self, limit: int):
        self.limit = limit
        self.calls: deque[float] = deque()

    def __call__(self) -> None:
        now = time.monotonic()
        while self.calls and now - self.calls[0] > 60:
            self.calls.popleft()
        if len(self.calls) >= self.limit:
            raise HTTPException(429, "Too many requests. Try again in a minute.")
        self.calls.append(now)
