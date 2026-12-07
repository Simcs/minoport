"""도메인 예외 및 표준 에러 응답 핸들러."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    status_code = 400
    code = "BAD_REQUEST"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        if status_code:
            self.status_code = status_code
        self.details = details or {}


def unauthorized(message: str = "Authentication required") -> AppError:
    return AppError(message, code="UNAUTHORIZED", status_code=401)


def not_found(message: str, code: str = "NOT_FOUND") -> AppError:
    return AppError(message, code=code, status_code=404)


def conflict(message: str, code: str, details: dict[str, Any] | None = None) -> AppError:
    return AppError(message, code=code, status_code=409, details=details)


def unprocessable(message: str, code: str, details: dict[str, Any] | None = None) -> AppError:
    return AppError(message, code=code, status_code=422, details=details)


def bad_request(message: str, code: str = "BAD_REQUEST", details: dict[str, Any] | None = None) -> AppError:
    return AppError(message, code=code, status_code=400, details=details)


def too_many_requests(
    message: str, code: str = "SYNC_COOLDOWN_ACTIVE", details: dict[str, Any] | None = None
) -> AppError:
    return AppError(message, code=code, status_code=429, details=details)


# Unit 2 standard error codes
HOLDING_NOT_FOUND = "HOLDING_NOT_FOUND"
SYNC_ALREADY_IN_PROGRESS = "SYNC_ALREADY_IN_PROGRESS"
SYNC_COOLDOWN_ACTIVE = "SYNC_COOLDOWN_ACTIVE"
MANUAL_EDIT_NOT_ALLOWED = "MANUAL_EDIT_NOT_ALLOWED"
INVALID_MANUAL_PRICE = "INVALID_MANUAL_PRICE"

# Unit 3 standard error codes
INVALID_DEPOSIT_AMOUNT = "INVALID_DEPOSIT_AMOUNT"
NO_EXECUTABLE_ORDERS = "NO_EXECUTABLE_ORDERS"
INSUFFICIENT_HOLDING_QUANTITY = "INSUFFICIENT_HOLDING_QUANTITY"
INVALID_YEAR_MONTH = "INVALID_YEAR_MONTH"
INVALID_ORDER_STATE = "INVALID_ORDER_STATE"
TRADE_BATCH_NOT_FOUND = "TRADE_BATCH_NOT_FOUND"
TRADE_ITEM_NOT_FOUND = "TRADE_ITEM_NOT_FOUND"
SNAPSHOT_NOT_FOUND = "SNAPSHOT_NOT_FOUND"
TRADE_BATCH_ALREADY_EXECUTING = "TRADE_BATCH_ALREADY_EXECUTING"
MANUAL_ITEM_ALREADY_CONFIRMED = "MANUAL_ITEM_ALREADY_CONFIRMED"


def _body(code: str, message: str, details: dict[str, Any] | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code, content=_body(exc.code, exc.message, exc.details)
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        errors = [
            {"loc": [str(x) for x in e.get("loc", [])], "msg": e.get("msg", "")}
            for e in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_body("VALIDATION_ERROR", "Request validation failed", {"errors": errors}),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = "UNAUTHORIZED" if exc.status_code == 401 else f"HTTP_{exc.status_code}"
        return JSONResponse(status_code=exc.status_code, content=_body(code, str(exc.detail)))
