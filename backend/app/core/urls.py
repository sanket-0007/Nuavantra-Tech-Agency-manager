"""Safe-URL validation: https-only, no javascript:/data:, bounded length, optional domain allowlist."""

from __future__ import annotations

from urllib.parse import urlparse

from app.core.errors import AppError

MAX_URL_LENGTH = 2048


def validate_safe_url(url: str, *, allowlist: list[str] | None = None, field: str = "url") -> str:
    if not isinstance(url, str) or not url.strip():
        raise AppError("INVALID_URL", f"{field} must be a non-empty URL.", 422)
    url = url.strip()
    if len(url) > MAX_URL_LENGTH:
        raise AppError("INVALID_URL", f"{field} is too long (max {MAX_URL_LENGTH} characters).", 422)
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https":
        raise AppError("INVALID_URL", f"{field} must use https://.", 422)
    if not parsed.netloc or parsed.username or parsed.password:
        raise AppError("INVALID_URL", f"{field} is not a valid URL.", 422)
    host = (parsed.hostname or "").lower()
    if not host or host in {"javascript", "data", "vbscript"}:
        raise AppError("INVALID_URL", f"{field} is not allowed.", 422)
    if allowlist:
        allowed = [d.lower().lstrip(".") for d in allowlist]
        if not any(host == d or host.endswith("." + d) for d in allowed):
            raise AppError("INVALID_URL", f"{field} domain is not allowed.", 422)
    return url
