import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


logger = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(self, status: int, code: str, detail: Any) -> None:
        self.status = status
        self.code = code
        self.detail = detail
        super().__init__(str(detail))


class FederationError(Exception):
    """Galat kontrak federasi/verifikasi dengan amplop standar bersama."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: Any = None,
    ) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


class PasswordResetError(Exception):
    """Galat reset kata sandi dengan amplop ringkas ``{"detail": ...}``."""

    def __init__(self, status: int, detail: str) -> None:
        self.status = status
        self.detail = detail
        super().__init__(detail)


def _response(
    status: int,
    code: str,
    detail: Any,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"code": code, "detail": detail},
        headers=headers,
    )


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return _response(exc.status, exc.code, exc.detail)


def federation_error_response(
    status: int,
    code: str,
    message: str,
    details: Any = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details,
            }
        },
    )


async def federation_error_handler(
    _request: Request, exc: FederationError
) -> JSONResponse:
    return federation_error_response(exc.status, exc.code, exc.message, exc.details)


async def password_reset_error_handler(
    _request: Request, exc: PasswordResetError
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status,
        content={"detail": exc.detail},
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    codes = {
        400: "INVALID_REQUEST",
        401: "TOKEN_INVALID",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
    }
    code = codes.get(exc.status_code, "HTTP_ERROR")
    if _is_password_reset_path(request.url.path):
        detail = (
            exc.detail
            if isinstance(exc.detail, str)
            else "Permintaan tidak valid."
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail},
            headers=exc.headers,
        )
    if _is_federation_path(request.url.path):
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return federation_error_response(exc.status_code, code, detail)
    legacy_codes = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "TOO_MANY_REQUESTS",
    }
    return _response(
        exc.status_code,
        legacy_codes.get(exc.status_code, "HTTP_ERROR"),
        exc.detail,
        exc.headers,
    )


FEDERATION_ERROR_PREFIXES = (
    "/api/auth/federated",
    "/api/auth/federation",
    "/api/auth/email/",
    "/api/auth/set-password",
)


def _is_federation_path(path: str) -> bool:
    return any(path.startswith(prefix) for prefix in FEDERATION_ERROR_PREFIXES)


PASSWORD_RESET_PATH_PREFIX = "/api/auth/password/reset"


def _is_password_reset_path(path: str) -> bool:
    return path.startswith(PASSWORD_RESET_PATH_PREFIX)


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    fields = []
    for error in exc.errors():
        location = error.get("loc", ())
        field = ".".join(
            str(part)
            for part in location
            if part not in {"body", "query", "path", "header", "cookie"}
        ) or "request"
        fields.append(
            {"field": field, "message": error.get("msg", "Nilai tidak valid.")}
        )
    details = {"message": "Data yang dikirim tidak valid.", "fields": fields}
    if _is_password_reset_path(request.url.path):
        message = next(
            (field["message"] for field in fields if field["message"]),
            details["message"],
        )
        if message.startswith("Value error, "):
            message = message[len("Value error, ") :]
        return JSONResponse(status_code=422, content={"detail": message})
    if _is_federation_path(request.url.path):
        return federation_error_response(
            422,
            "VALIDATION_ERROR",
            details["message"],
            details,
        )
    return _response(422, "VALIDATION_ERROR", details)


async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    logger.exception("Unhandled application error")
    if _is_password_reset_path(request.url.path):
        return JSONResponse(
            status_code=500,
            content={"detail": "Terjadi kesalahan internal."},
        )
    if _is_federation_path(request.url.path):
        return federation_error_response(
            500,
            "INTERNAL_ERROR",
            "Terjadi kesalahan internal.",
        )
    return _response(500, "INTERNAL_ERROR", "Terjadi kesalahan internal.")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(FederationError, federation_error_handler)
    app.add_exception_handler(PasswordResetError, password_reset_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
