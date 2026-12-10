"""Firebase App Check verification (reCAPTCHA v3 on the web client).

App Check proves requests come from the real Nuavantra Tech app, not a
scripted client. The browser attaches the token as `X-Firebase-AppCheck`
(see frontend/src/lib/api.ts); this module verifies it with the Firebase
Admin SDK. Enforcement is opt-in via `APP_CHECK_ENFORCED=true` — flip it
only after the frontend ships the reCAPTCHA site key (steps in SECURITY.md).

Tokens are credentials: they are never logged, only pass/fail outcomes.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger("nuavantra.appcheck")

# Test hook: replace the Admin-SDK call with a fake (never used in prod).
_verifier: Callable[[str], Any] | None = None


def set_app_check_verifier(fn: Callable[[str], Any] | None) -> None:
    global _verifier
    _verifier = fn


def verify_app_check_token(token: str) -> None:
    """Verify an App Check token. Raises AppError(403) when invalid."""
    if not token:
        raise AppError(
            "APP_CHECK_TOKEN_MISSING",
            "Missing App Check token.",
            403,
        )
    if _verifier is not None:
        _verifier(token)
        return
    try:
        from firebase_admin import app_check

        app_check.verify_token(token)
    except AppError:
        raise
    except Exception as exc:  # firebase_admin raises ValueError/UnauthenticatedError
        # Never log the token itself — only the failure.
        logger.warning(
            "app_check_verify_failed",
            extra={"extra_fields": {"error_type": type(exc).__name__}},
        )
        raise AppError(
            "APP_CHECK_TOKEN_INVALID",
            "App Check verification failed.",
            403,
        ) from exc
