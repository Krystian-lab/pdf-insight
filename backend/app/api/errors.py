"""Jeden format błędów API: AppError → JSON {error: {code, message, retryable}}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.domain.errors import AppError


def error_response(error: AppError) -> JSONResponse:
    headers = {"Retry-After": str(error.retry_after_s)} if error.retry_after_s else None
    return JSONResponse(error.to_body(), status_code=error.spec.status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def on_app_error(_: Request, exc: AppError) -> JSONResponse:
        return error_response(exc)

    @app.exception_handler(RateLimitExceeded)
    async def on_rate_limit(_: Request, __: RateLimitExceeded) -> JSONResponse:
        return error_response(AppError("RATE_LIMITED", retry_after_s=60))

    @app.exception_handler(RequestValidationError)
    async def on_bad_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return error_response(AppError("NO_FILE"))
