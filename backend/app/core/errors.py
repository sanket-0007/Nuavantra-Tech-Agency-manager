"""Global error handling: stable envelope, no stack traces to clients."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, request_id_var

logger = get_logger("nuavantra.errors")


class AppError(Exception):
    """Application error carrying a stable machine-readable code."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        self.headers = headers or {}


def error_body(code: str, message: str, details: Any = None, request_id: str = "-") -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message, "request_id": request_id}
    if details is not None:
        err["details"] = details
    return {"error": err}


def _request_id(request: Request) -> str:
    rid = request.headers.get("x-request-id") or request_id_var.get()
    return rid if rid and rid != "-" else "-"


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    logger.warning(
        "app_error",
        extra={"extra_fields": {"code": exc.code, "status": exc.status_code, "path": request.url.path}},
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message, exc.details, _request_id(request)),
        headers=exc.headers or None,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")}
        for e in exc.errors()[:20]
    ]
    return JSONResponse(
        status_code=422,
        content=error_body(
            "VALIDATION_ERROR",
            "Request payload failed validation.",
            details,
            _request_id(request),
        ),
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    # Never leak internal detail strings from unhandled HTTPExceptions.
    if exc.status_code >= 500:
        detail = "Internal server error."
        code = "INTERNAL_ERROR"
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, detail, None, _request_id(request)),
    )


async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content=error_body(
            "RATE_LIMITED",
            "Too many requests. Please slow down and try again shortly.",
            {"retry_after": getattr(exc, "retry_after", None)},
            _request_id(request),
        ),
        headers={"Retry-After": str(getattr(exc, "retry_after", 60))},
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    rid = request_id_var.get()
    if rid == "-":
        rid = uuid.uuid4().hex
        request_id_var.set(rid)
    logger.exception(
        "unhandled_error",
        extra={"extra_fields": {"path": request.url.path, "method": request.method}},
    )
    return JSONResponse(
        status_code=500,
        content=error_body("INTERNAL_ERROR", "Internal server error.", None, rid),
    )


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)
