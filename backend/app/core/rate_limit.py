"""Rate limiting (slowapi engine + FastAPI dependencies).

Why a dependency instead of @limiter.limit decorators: slowapi's decorator wraps
the endpoint function, which breaks FastAPI's annotation resolution for modules
using `from __future__ import annotations`. The dependency uses the exact same
slowapi/Limits storage engine, keyed per the brief: auth endpoints per-IP,
everything else per-user-per-IP.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable

from fastapi import Request, Response
from limits import parse_many
from slowapi import Limiter

from app.core.config import get_settings
from app.core.errors import AppError


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _key_func(request: Request) -> str:
    """Auth paths limited per-IP; general API per-user-per-IP."""
    path = request.url.path
    if "/auth/" in path or "/invites" in path:
        return f"ip:{_client_ip(request)}"
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        digest = hashlib.sha256(auth_header[7:].encode()).hexdigest()[:16]
        return f"user:{digest}|ip:{_client_ip(request)}"
    return f"ip:{_client_ip(request)}"


# Shared slowapi limiter (in-memory storage; per-process — matches Render single instance)
limiter = Limiter(key_func=_key_func, headers_enabled=False)


def auth_rate_limit() -> str:
    return f"{get_settings().rate_limit_auth_per_minute}/minute"


def rate_limit(scope: Callable[[], str] | str) -> Callable[..., None]:
    """FastAPI dependency factory, e.g. dependencies=[Depends(rate_limit(auth_rate_limit()))]."""

    def dependency(request: Request, response: Response) -> None:
        scope_value = scope() if callable(scope) else scope
        item = parse_many(scope_value)[0]
        key = _key_func(request)
        allowed = limiter.limiter.hit(item, key)
        reset, remaining = limiter.limiter.get_window_stats(item, key)
        response.headers.setdefault("X-RateLimit-Limit", str(item.amount))
        response.headers.setdefault("X-RateLimit-Remaining", str(max(0, remaining)))
        response.headers.setdefault("X-RateLimit-Reset", str(int(reset) + 1))
        if not allowed:
            retry_after = max(1, int(reset + 1 - time.time()))
            raise AppError(
                "RATE_LIMITED",
                "Too many requests. Please slow down and try again shortly.",
                429,
                headers={"Retry-After": str(retry_after)},
            )

    return dependency
