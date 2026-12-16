"""FastAPI entry point. Live endpoints are declared but answer live_disabled until
milestone 04 adds invites, sessions, and order lookup."""

import os
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from mangum import Mangum
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.contracts import (
    ChatRequest,
    ChatResponse,
    ErrorCode,
    ErrorResponse,
    HealthResponse,
    OrderLookupRequest,
    OrderLookupResponse,
    SessionCreateRequest,
    SessionCreateResponse,
    TicketConfirmRequest,
    TicketConfirmResponse,
    TicketDraft,
    TicketPreviewResponse,
)

APP_VERSION = "0.1.0"
PRODUCTION = os.environ.get("APP_ENV", "production") == "production"

SAFE_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVALID_REQUEST: "The request is not valid.",
    ErrorCode.LIVE_DISABLED: "Live AI is switched off.",
}

ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse},
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    413: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


class ApiError(Exception):
    def __init__(self, status: int, code: ErrorCode) -> None:
        self.status = status
        self.code = code


def error_response(status: int, code: ErrorCode) -> JSONResponse:
    body = ErrorResponse(
        error=code,
        message=SAFE_MESSAGES.get(code, "The request could not be completed."),
        request_id=uuid.uuid4().hex,
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


app = FastAPI(
    title="Support Desk AI API",
    version=APP_VERSION,
    docs_url=None if PRODUCTION else "/docs",
    redoc_url=None if PRODUCTION else "/redoc",
    openapi_url=None if PRODUCTION else "/openapi.json",
)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
    # The default 422 echoes the submitted input; answer with a stable code instead.
    return error_response(400, ErrorCode.INVALID_REQUEST)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = ErrorCode.INVALID_REQUEST
    return error_response(exc.status_code, code)


@app.exception_handler(ApiError)
async def api_error(_: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status, exc.code)


def live_disabled() -> ApiError:
    return ApiError(503, ErrorCode.LIVE_DISABLED)


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=APP_VERSION)


@app.post("/sessions", responses=ERRORS)
def create_session(_: SessionCreateRequest) -> SessionCreateResponse:
    raise live_disabled()


@app.delete("/sessions/current", status_code=204, responses=ERRORS)
def end_session() -> None:
    raise live_disabled()


@app.post("/chat", responses=ERRORS)
def chat(_: ChatRequest) -> ChatResponse:
    raise live_disabled()


@app.post("/orders/lookup", responses=ERRORS)
def lookup_order(_: OrderLookupRequest) -> OrderLookupResponse:
    raise live_disabled()


@app.post("/tickets/preview", responses=ERRORS)
def preview_ticket(_: TicketDraft) -> TicketPreviewResponse:
    raise live_disabled()


@app.post("/tickets/confirm", responses=ERRORS)
def confirm_ticket(_: TicketConfirmRequest) -> TicketConfirmResponse:
    raise live_disabled()


handler = Mangum(app, lifespan="off")
