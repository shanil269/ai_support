"""FastAPI application: invites, sessions, the live flag, order lookup, and tickets.

No model is called in this milestone. /chat validates the session, the signed history,
the live flag, and the turn limits, then calls a provider only if one is configured.
"""

import json
import logging
import os
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from mangum import Mangum
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import content
from app.budget import Caps, Reservation, worst_case_turn_micro
from app.contracts import (
    MAX_BODY_BYTES,
    MAX_TICKETS_PER_SESSION,
    ChatRequest,
    ChatResponse,
    ErrorCode,
    ErrorResponse,
    HealthResponse,
    HistoryMessage,
    OrderLookupRequest,
    OrderLookupResponse,
    RequestOrderDetailsAction,
    SessionCreateRequest,
    SessionCreateResponse,
    TicketConfirmRequest,
    TicketConfirmResponse,
    TicketDraft,
    TicketDraftAction,
    TicketPreviewResponse,
)
from app.invites import Invite, InviteRegistry
from app.params import MemoryParameterStore, ParameterStore, ParameterUnavailableError
from app.provider import (
    PROVIDER_TIMEOUT_SECONDS,
    ChatProvider,
    ProviderAnswer,
    ProviderError,
    ProviderTimeoutError,
)
from app.security import (
    TokenClaims,
    draft_digest,
    equal,
    hash_ip,
    sign_message,
    sign_token,
    verify_token,
)
from app.settings import RuntimeConfig, Settings
from app.store import (
    SESSION_TTL,
    TICKET_TTL,
    MemoryStore,
    SessionRecord,
    Store,
    StoreUnavailableError,
    TicketRecord,
    TicketResult,
)

APP_VERSION = "0.3.0"
SESSION_SECONDS = 2 * 3600
WRONG_CODES_PER_HOUR = 10

log = logging.getLogger("support_desk")

SAFE_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVALID_REQUEST: "The request is not valid.",
    ErrorCode.INPUT_TOO_LONG: "The request is too large.",
    ErrorCode.LIVE_DISABLED: "Live AI is switched off.",
    ErrorCode.UNAVAILABLE: "The service is not available right now.",
    ErrorCode.INVITE_INVALID: "The invite code is not valid.",
    ErrorCode.INVITE_EXPIRED: "The invite code has expired.",
    ErrorCode.INVITE_REVOKED: "The invite code is no longer active.",
    ErrorCode.INVITE_ATTEMPTS: "Too many wrong codes. Try again later.",
    ErrorCode.SESSION_ENDED: "The session has ended.",
    ErrorCode.ORDER_NOT_FOUND: "No matching order.",
    ErrorCode.STALE_CONFIRMATION: "The draft changed. Review it again.",
    ErrorCode.TICKET_CONFLICT: "A different request already used this key.",
    ErrorCode.TICKET_LIMIT: "This session cannot create more tickets.",
    ErrorCode.LIMIT_SESSION_TURNS: "This session has reached its turn limit.",
    ErrorCode.RATE_LIMIT: "Too many requests. Wait a moment.",
    ErrorCode.PROVIDER_FAILURE: "The answer could not be completed.",
    ErrorCode.TIMEOUT: "The answer took too long.",
    ErrorCode.LIMIT_INVITE_DAILY: "This invite has reached today's limit.",
    ErrorCode.LIMIT_GLOBAL_DAILY: "Today's limit for all visitors has been reached.",
    ErrorCode.LIMIT_MONTHLY_TURNS: "This month's turn limit has been reached.",
    ErrorCode.LIMIT_MONTHLY_BUDGET: "This month's budget has been used.",
    ErrorCode.MALFORMED_RESPONSE: "The answer failed a safety check.",
}


class ApiError(Exception):
    def __init__(self, status: int, code: ErrorCode) -> None:
        self.status = status
        self.code = code


Clock = Callable[[], int]


@dataclass
class Services:
    settings: Settings
    params: ParameterStore
    store: Store
    clock: Clock = field(default=lambda: int(time.time()))
    provider: ChatProvider | None = None
    caps: Caps = field(default_factory=Caps)
    turn_cost_micro: int = field(default_factory=worst_case_turn_micro)
    provider_timeout: float = PROVIDER_TIMEOUT_SECONDS
    config: RuntimeConfig = field(init=False)
    registry: InviteRegistry = field(init=False)

    def __post_init__(self) -> None:
        self.config = RuntimeConfig(self.params, self.settings.ssm_prefix)
        self.registry = InviteRegistry(self.params, self.settings.ssm_prefix)


def local_services(settings: Settings) -> Services:
    """In-memory fakes with random keys, for development and schema export only."""
    params = MemoryParameterStore()
    for name in ("token-key", "code-key", "ip-key"):
        params.put(
            f"{settings.ssm_prefix}/secrets/{name}",
            secrets.token_hex(32),
            secure=True,
            overwrite=True,
        )
    return Services(settings=settings, params=params, store=MemoryStore())


def aws_services(settings: Settings) -> Services:
    import boto3  # noqa: PLC0415 - imported only where AWS is used
    from botocore.config import Config  # noqa: PLC0415

    from app.params import SsmParameterStore  # noqa: PLC0415
    from app.store import DynamoStore  # noqa: PLC0415

    config = Config(
        retries={"mode": "standard", "max_attempts": 2}, connect_timeout=3, read_timeout=5
    )
    return Services(
        settings=settings,
        params=SsmParameterStore(boto3.client("ssm", config=config)),
        store=DynamoStore(boto3.client("dynamodb", config=config), settings.table_name),
        provider=bedrock_provider(settings),
    )


def bedrock_provider(settings: Settings) -> ChatProvider | None:
    """The live assistant, or None (offline) when no chat model is configured."""
    if not settings.chat_model_id:
        return None
    import boto3  # noqa: PLC0415

    from app.assistant import GroundedAssistant  # noqa: PLC0415
    from app.bedrock import BedrockChatModel, BedrockEmbedder, bedrock_config  # noqa: PLC0415

    client = boto3.client("bedrock-runtime", config=bedrock_config())
    embedder = (
        BedrockEmbedder(client, settings.embedding_model_id)
        if settings.embedding_model_id
        else None
    )
    return GroundedAssistant(BedrockChatModel(client, settings.chat_model_id), embedder)


# --- errors and logging -------------------------------------------------------------


def error_response(request: Request, status: int, code: ErrorCode) -> JSONResponse:
    request.state.error = code.value
    body = ErrorResponse(
        error=code,
        message=SAFE_MESSAGES.get(code, "The request could not be completed."),
        request_id=getattr(request.state, "request_id", uuid.uuid4().hex),
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(mode="json"),
        headers={"Cache-Control": "no-store"},
    )


class BodyLimitMiddleware:
    """Rejects bodies over MAX_BODY_BYTES with 413, by header and by counting bytes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > MAX_BODY_BYTES):
            await self._reject(scope, send)
            return
        received = 0

        async def limited() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_BODY_BYTES:
                    raise _TooLargeError
            return message

        try:
            await self.app(scope, limited, send)
        except _TooLargeError:
            await self._reject(scope, send)

    async def _reject(self, scope: Scope, send: Send) -> None:
        body = json.dumps(
            {
                "error": ErrorCode.INPUT_TOO_LONG.value,
                "message": SAFE_MESSAGES[ErrorCode.INPUT_TOO_LONG],
                "request_id": uuid.uuid4().hex,
            }
        ).encode()
        log.info(json.dumps({"event": "request", "status": 413, "error": "input_too_long"}))
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class _TooLargeError(Exception):
    pass


def create_app(services: Services) -> FastAPI:
    production = services.settings.production
    app = FastAPI(
        title="Support Desk AI API",
        version=APP_VERSION,
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
        openapi_url=None if production else "/openapi.json",
    )
    app.state.services = services

    @app.middleware("http")
    async def metadata_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        # Metadata only: never codes, labels, tokens, IPs, message text, or raw paths.
        log.info(
            json.dumps(
                {
                    "event": "request",
                    "method": request.method,
                    "route": getattr(route, "path", "unmatched"),
                    "status": response.status_code,
                    "error": getattr(request.state, "error", None),
                    "invite_id": getattr(request.state, "invite_id", None),
                    "request_id": request.state.request_id,
                    "ms": round((time.perf_counter() - started) * 1000),
                }
            )
        )
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, _: RequestValidationError) -> JSONResponse:
        # The default 422 echoes the submitted input; answer with a stable code instead.
        return error_response(request, 400, ErrorCode.INVALID_REQUEST)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(request, exc.status_code, ErrorCode.INVALID_REQUEST)

    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(request, exc.status, exc.code)

    @app.exception_handler(StoreUnavailableError)
    @app.exception_handler(ParameterUnavailableError)
    async def unavailable(request: Request, _: Exception) -> JSONResponse:
        return error_response(request, 503, ErrorCode.UNAVAILABLE)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.error(json.dumps({"event": "unexpected_error", "type": type(exc).__name__}))
        return error_response(request, 503, ErrorCode.UNAVAILABLE)

    register_routes(app)
    app.add_middleware(BodyLimitMiddleware)

    def openapi() -> dict[str, Any]:
        # Validation errors are answered with 400 (see validation_error), never 422.
        if app.openapi_schema is None:
            schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
            for path in schema["paths"].values():
                for operation in path.values():
                    operation.get("responses", {}).pop("422", None)
            for name in ("HTTPValidationError", "ValidationError"):
                schema.get("components", {}).get("schemas", {}).pop(name, None)
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
    return app


# --- dependencies ---------------------------------------------------------------------

ERRORS: dict[int | str, dict[str, Any]] = {
    status: {"model": ErrorResponse} for status in (400, 401, 403, 404, 409, 413, 429, 503)
}


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


@dataclass(frozen=True)
class Session:
    claims: TokenClaims
    record: SessionRecord
    invite: Invite


def require_live(services: Services) -> None:
    if not services.config.live_enabled(services.clock()):
        raise ApiError(503, ErrorCode.LIVE_DISABLED)


def authenticate(
    request: Request,
    services: Annotated[Services, Depends(get_services)],
    authorization: Annotated[str | None, Header()] = None,
) -> Session:
    """Signature and expiry first (no I/O beyond cached keys), then invite and session."""
    now = services.clock()
    if not authorization or not authorization.startswith("Bearer "):
        raise ApiError(401, ErrorCode.SESSION_ENDED)
    claims = verify_token(services.config.keys().token, authorization[7:], now)
    if claims is None:
        raise ApiError(401, ErrorCode.SESSION_ENDED)
    request.state.invite_id = claims.invite_id
    invite = services.registry.get(claims.invite_id, now)
    if invite is None:
        raise ApiError(401, ErrorCode.SESSION_ENDED)
    state = invite.state(now)
    if state == "revoked":
        raise ApiError(403, ErrorCode.INVITE_REVOKED)
    if state == "expired":
        raise ApiError(403, ErrorCode.INVITE_EXPIRED)
    record = services.store.get_session(claims.session_id, now)
    if record is None or record.ended or record.invite_id != claims.invite_id:
        raise ApiError(401, ErrorCode.SESSION_ENDED)
    return Session(claims=claims, record=record, invite=invite)


ServicesDep = Annotated[Services, Depends(get_services)]
SessionDep = Annotated[Session, Depends(authenticate)]


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def check_history(key: bytes, session: Session, history: list[HistoryMessage]) -> None:
    """History must alternate user/assistant, carry increasing turn numbers, and every
    assistant message must have a valid server signature for this session and turn."""
    expected_role = "user"
    last_turn = 0
    for index, message in enumerate(history):
        if message.role != expected_role:
            raise ApiError(400, ErrorCode.INVALID_REQUEST)
        if message.role == "user":
            following = history[index + 1] if index + 1 < len(history) else None
            if following is None or message.turn != following.turn:
                raise ApiError(400, ErrorCode.INVALID_REQUEST)
        else:
            valid_turn = last_turn < message.turn <= session.record.turn_count
            signature = message.signature or ""
            good = equal(
                signature, sign_message(key, session.claims.session_id, message.turn, message.text)
            )
            if not (valid_turn and good):
                raise ApiError(400, ErrorCode.INVALID_REQUEST)
            last_turn = message.turn
        expected_role = "assistant" if expected_role == "user" else "user"


def register_routes(app: FastAPI) -> None:
    @app.get("/health")
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=APP_VERSION)

    @app.post("/sessions", responses=ERRORS)
    def create_session(
        body: SessionCreateRequest, request: Request, services: ServicesDep
    ) -> SessionCreateResponse:
        now = services.clock()
        require_live(services)
        keys = services.config.keys()
        ip_hash = hash_ip(keys.ip, client_ip(request))
        hour = time.strftime("%Y%m%d%H", time.gmtime(now))
        if services.store.failed_attempts(ip_hash, hour, now) >= WRONG_CODES_PER_HOUR:
            raise ApiError(429, ErrorCode.INVITE_ATTEMPTS)
        invite = services.registry.find_by_code(keys.code, body.invite_code, now)
        if invite is None:
            services.store.add_failed_attempt(ip_hash, hour, now)
            raise ApiError(401, ErrorCode.INVITE_INVALID)
        request.state.invite_id = invite.invite_id
        state = invite.state(now)
        if state == "revoked":
            raise ApiError(403, ErrorCode.INVITE_REVOKED)
        if state == "expired":
            raise ApiError(403, ErrorCode.INVITE_EXPIRED)
        claims = TokenClaims(
            session_id=uuid.uuid4().hex,
            invite_id=invite.invite_id,
            issued_at=now,
            expires_at=min(invite.expires_at, now + SESSION_SECONDS),
        )
        services.store.create_session(
            SessionRecord(
                session_id=claims.session_id,
                invite_id=invite.invite_id,
                turn_count=0,
                ticket_count=0,
                last_turn_at=0,
                ended=False,
                expires_at=now + SESSION_TTL,
            )
        )
        return SessionCreateResponse(
            token=sign_token(keys.token, claims),
            expires_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(claims.expires_at)),
        )

    @app.delete("/sessions/current", status_code=204, responses=ERRORS)
    def end_session(session: SessionDep, services: ServicesDep) -> Response:
        services.store.delete_tickets(session.claims.session_id)
        services.store.end_session(session.claims.session_id)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @app.post("/chat", responses=ERRORS)
    def chat(body: ChatRequest, session: SessionDep, services: ServicesDep) -> ChatResponse:
        require_live(services)
        key = services.config.keys().token
        check_history(key, session, body.history)
        now = services.clock()
        # The guard: no provider call unless the worst-case cost of the whole turn was
        # reserved against every cap in one transaction. Never settled or refunded.
        reservation = services.store.reserve_turn(
            session.claims.session_id,
            session.invite.invite_id,
            session.invite.daily_limit,
            services.turn_cost_micro,
            now,
            services.caps,
        )
        if reservation is not Reservation.OK:
            status = 401 if reservation is Reservation.SESSION_ENDED else 429
            raise ApiError(status, ErrorCode(reservation.value))
        answer = call_provider(services, body)
        known = content.source_ids(body.language)
        if not answer.answer.strip() or any(s not in known for s in answer.source_ids):
            raise ApiError(503, ErrorCode.MALFORMED_RESPONSE)
        try:
            actions = [validate_action(a) for a in answer.actions]
        except (ValidationError, ValueError) as exc:
            raise ApiError(503, ErrorCode.MALFORMED_RESPONSE) from exc
        record = services.store.get_session(session.claims.session_id, now)
        turn = record.turn_count if record else session.record.turn_count + 1
        return ChatResponse(
            answer=answer.answer,
            source_ids=answer.source_ids,
            actions=actions,
            turn=turn,
            signature=sign_message(key, session.claims.session_id, turn, answer.answer),
        )

    @app.post("/orders/lookup", responses=ERRORS)
    def lookup_order(
        body: OrderLookupRequest, _: SessionDep, services: ServicesDep
    ) -> OrderLookupResponse:
        require_live(services)
        order = content.orders().lookup(body.order_id, body.verification_code, body.language)
        if order is None:
            raise ApiError(404, ErrorCode.ORDER_NOT_FOUND)
        return order

    @app.post("/tickets/preview", responses=ERRORS)
    def preview_ticket(
        body: TicketDraft, session: SessionDep, services: ServicesDep
    ) -> TicketPreviewResponse:
        require_live(services)
        if not content.orders().exists(body.order_id):
            raise ApiError(404, ErrorCode.ORDER_NOT_FOUND)
        digest = draft_digest(
            services.config.keys().token, session.claims.session_id, body.model_dump()
        )
        return TicketPreviewResponse(draft=body, digest=digest)

    @app.post("/tickets/confirm", responses=ERRORS)
    def confirm_ticket(
        body: TicketConfirmRequest, session: SessionDep, services: ServicesDep
    ) -> TicketConfirmResponse:
        require_live(services)
        now = services.clock()
        sid = session.claims.session_id
        digest = draft_digest(services.config.keys().token, sid, body.draft.model_dump())
        if not equal(digest, body.digest):
            raise ApiError(409, ErrorCode.STALE_CONFIRMATION)
        ticket = TicketRecord(
            ticket_id="DEMO-" + secrets.token_hex(4).upper(),
            session_id=sid,
            idempotency_key=body.idempotency_key,
            language=body.draft.language,
            order_id=body.draft.order_id,
            summary=body.draft.summary,
            digest=digest,
            status="created",
            created_at=now,
            expires_at=now + TICKET_TTL,
        )
        result, stored = services.store.create_ticket(ticket, MAX_TICKETS_PER_SESSION, now)
        if result is TicketResult.ENDED:
            raise ApiError(401, ErrorCode.SESSION_ENDED)
        if result is TicketResult.LIMIT:
            raise ApiError(429, ErrorCode.TICKET_LIMIT)
        if stored is None:
            raise ApiError(503, ErrorCode.UNAVAILABLE)
        if result is TicketResult.EXISTS and not equal(stored.digest, digest):
            raise ApiError(409, ErrorCode.TICKET_CONFLICT)
        return TicketConfirmResponse(ticket_id=stored.ticket_id, status="created")


# A call that times out keeps its worker thread until the provider returns; calls queued
# behind a full pool are cancelled at the timeout and never reach the provider (safe).
# Lambda reserved concurrency (2) bounds how many requests can wait here at once.
_provider_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="provider")


def call_provider(services: Services, body: ChatRequest) -> ProviderAnswer:
    """The only way to call a provider. Callers must hold a reservation for this turn."""
    provider = services.provider
    if provider is None:
        raise ApiError(503, ErrorCode.PROVIDER_FAILURE)
    future = _provider_pool.submit(provider.answer, body.language, body.message, body.history)
    try:
        return future.result(timeout=services.provider_timeout)
    except FutureTimeoutError as exc:
        future.cancel()
        raise ApiError(503, ErrorCode.TIMEOUT) from exc
    except ProviderTimeoutError as exc:
        raise ApiError(503, ErrorCode.TIMEOUT) from exc
    except ProviderError as exc:
        raise ApiError(503, ErrorCode.PROVIDER_FAILURE) from exc


def validate_action(action: dict[str, Any]) -> RequestOrderDetailsAction | TicketDraftAction:
    """Only the allowlisted action types; a model can never create a ticket directly."""
    kind = action.get("type")
    if kind == "request_order_details":
        return RequestOrderDetailsAction.model_validate(action)
    if kind == "ticket_draft":
        draft = TicketDraftAction.model_validate(action)
        if not content.orders().exists(draft.order_id):
            raise ValueError("unknown order")
        return draft
    raise ValueError("action not allowed")


def build_app() -> FastAPI:
    settings = Settings.from_env()
    use_aws = settings.production or os.environ.get("USE_AWS") == "1"
    return create_app(aws_services(settings) if use_aws else local_services(settings))


logging.basicConfig(level=logging.INFO, format="%(message)s")
app = build_app()
handler = Mangum(app, lifespan="off")
