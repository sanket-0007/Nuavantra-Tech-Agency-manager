"""Nuavantra Tech — FastAPI application factory."""

from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1 import api_router
from app.core import usage
from app.core.config import Settings, get_settings
from app.core.errors import AppError, install_error_handlers
from app.core.logging import configure_logging, get_logger, request_id_var
from app.core.rate_limit import limiter

logger = get_logger("nuavantra.http")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-DNS-Prefetch-Control": "off",
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Request id + structured access log + request size cap."""

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        token = request_id_var.set(rid)
        started = time.perf_counter()
        settings = get_settings()

        content_length = request.headers.get("content-length")
        # CSV import (Phase 3 §17.2) allows up to 2 MB — every other endpoint
        # keeps the 1 MB default.
        path_cap = (
            settings.max_csv_import_bytes
            if request.url.path.endswith("/metrics/import")
            else settings.max_request_bytes
        )
        if content_length and content_length.isdigit() and int(content_length) > path_cap:
            request_id_var.reset(token)
            return _json_error(
                413,
                "PAYLOAD_TOO_LARGE",
                "Request body is too large for this endpoint.",
                rid,
            )

        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)

        if request.url.path.startswith("/api/"):
            usage.record_request()  # own counters for the platform dashboard

        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        logger.info(
            "request",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                    "request_id": rid,
                }
            },
        )
        response.headers["X-Request-Id"] = rid
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def _json_error(status: int, code: str, message: str, request_id: str):
    from fastapi.responses import JSONResponse

    from app.core.errors import error_body

    return JSONResponse(status_code=status, content=error_body(code, message, None, request_id))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info(
            "startup",
            extra={"extra_fields": {"env": settings.app_env, "version": settings.app_version}},
        )
        if settings.app_env != "test":
            from app.repositories.platform import PlatformRepository

            await usage.start_flusher(PlatformRepository)
        yield
        if settings.app_env != "test":
            # best-effort final flush so shutdown doesn't lose the last minute
            try:
                from app.repositories.platform import PlatformRepository

                await usage.flush_once(PlatformRepository())
            except Exception:  # pragma: no cover - offline/dev
                pass
            await usage.stop_flusher()
        logger.info("shutdown", extra={"extra_fields": {}})

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origin_list,  # strict allowlist, never "*"
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-Id",
            "X-Firebase-AppCheck",
        ],
        expose_headers=["X-Request-Id", "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware)

    # Firebase App Check gate: when APP_CHECK_ENFORCED=true every /api call
    # must present a valid X-Firebase-AppCheck token (reCAPTCHA v3 from the
    # web client). Health stays open for uptime probes. With enforcement off
    # a *presented* token is still verified — bad tokens are never trusted.
    @app.middleware("http")
    async def app_check_gate(request: Request, call_next):
        settings = get_settings()
        path = request.url.path
        if path.startswith("/api/") and path != "/api/v1/health":
            token = request.headers.get("x-firebase-appcheck", "")
            if settings.app_check_enforced and not token:
                rid = request.headers.get("x-request-id") or uuid.uuid4().hex
                return _json_error(
                    403,
                    "APP_CHECK_REQUIRED",
                    "Missing App Check token.",
                    rid,
                )
            if token:
                from app.core.app_check import verify_app_check_token

                try:
                    verify_app_check_token(token)
                except AppError as exc:
                    rid = request.headers.get("x-request-id") or uuid.uuid4().hex
                    return _json_error(403, exc.code, exc.message, rid)
        return await call_next(request)

    # CSP is permissive enough for Firebase auth SDK + reCAPTCHA, strict for everything else.
    @app.middleware("http")
    async def csp_header(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "connect-src 'self' https://*.googleapis.com https://*.firebaseio.com "
            "wss://*.firebaseio.com https://securetoken.googleapis.com https://www.gstatic.com; "
            "img-src 'self' data: https:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "script-src 'self' https://www.gstatic.com https://www.google.com https://www.recaptcha.net; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
        )
        return response

    install_error_handlers(app)
    app.state.limiter = limiter  # slowapi attaches per-route limits

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):  # pragma: no cover
        from app.core.errors import unhandled_error_handler

        return await unhandled_error_handler(request, exc)

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        from app.core.errors import app_error_handler

        return await app_error_handler(request, exc)

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
