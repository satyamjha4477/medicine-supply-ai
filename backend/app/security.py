"""Security headers, CSRF protection, and thread-safe per-IP rate limiting."""

import os
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
HSTS = "max-age=31536000; includeSubDomains"


def is_https(request: Request) -> bool:
    """Return True when the incoming request arrived over HTTPS or a trusted HTTPS proxy."""
    if request.url.scheme == "https":
        return True
    if os.getenv("TRUST_PROXY") == "true":
        return request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
    return False


def client_ip(request: Request) -> str:
    """Resolve the client IP address, honoring X-Forwarded-For only when TRUST_PROXY is enabled."""
    if os.getenv("TRUST_PROXY") == "true":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def security_headers(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach security, CSP, HSTS, and cache-control headers to every HTTP response."""
    response = await call_next(request)
    response.headers.update(HEADERS)
    if is_https(request):
        response.headers["Strict-Transport-Security"] = HSTS
    if request.url.path not in ("/docs", "/redoc"):
        response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def require_csrf(request: Request) -> None:
    """Require a custom header that cross-site HTML forms cannot forge."""
    if request.headers.get("x-requested-with") != "fetch":
        raise HTTPException(403, "Missing required X-Requested-With header.")


class RateLimit:
    """Thread-safe per-IP sliding-window rate limiter (calls per minute)."""

    def __init__(self, limit: int, window_seconds: int = 60, max_buckets: int = 4096) -> None:
        self.limit = limit
        self.window = window_seconds
        self.max_buckets = max_buckets
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def clear(self) -> None:
        """Reset all tracked IP rate-limit buckets."""
        with self._lock:
            self._buckets.clear()

    def _prune(self, now: float) -> None:
        stale = [ip for ip, q in self._buckets.items() if not q or now - q[-1] > self.window]
        for ip in stale:
            del self._buckets[ip]

    def __call__(self, request: Request) -> None:
        ip = client_ip(request)
        now = time.monotonic()
        with self._lock:
            if len(self._buckets) >= self.max_buckets:
                self._prune(now)
            bucket = self._buckets.setdefault(ip, deque())
            while bucket and now - bucket[0] > self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                raise HTTPException(429, "Too many requests. Try again in a minute.")
            bucket.append(now)
