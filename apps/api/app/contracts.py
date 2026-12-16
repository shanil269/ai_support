"""API request and response models shared with the web client.

The web types in apps/web/src/api/schema.d.ts are generated from these models
(see scripts/export_openapi.py). Change a model here, then regenerate both files.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_MESSAGE_CHARS = 800
MAX_HISTORY_TURNS = 8
MAX_HISTORY_TEXT = 1600
MAX_BODY_BYTES = 32 * 1024
MAX_TICKETS_PER_SESSION = 3

Language = Literal["en", "ja"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorCode(StrEnum):
    """Stable error codes. Each maps to a copy key in data/ui/copy.json."""

    INVALID_REQUEST = "invalid_request"
    INPUT_EMPTY = "input_empty"
    INPUT_TOO_LONG = "input_too_long"
    UNSUPPORTED = "unsupported"
    NO_SOURCE = "no_source"
    ORDER_NOT_FOUND = "order_not_found"
    INVITE_INVALID = "invite_invalid"
    INVITE_EXPIRED = "invite_expired"
    INVITE_REVOKED = "invite_revoked"
    INVITE_ATTEMPTS = "invite_attempts"
    SESSION_ENDED = "session_ended"
    LIVE_DISABLED = "live_disabled"
    TIMEOUT = "timeout"
    PROVIDER_FAILURE = "provider_failure"
    MALFORMED_RESPONSE = "malformed_response"
    RATE_LIMIT = "rate_limit"
    TICKET_CONFLICT = "ticket_conflict"
    STALE_CONFIRMATION = "stale_confirmation"
    LIMIT_SESSION_TURNS = "limit_session_turns"
    LIMIT_INVITE_DAILY = "limit_invite_daily"
    LIMIT_GLOBAL_DAILY = "limit_global_daily"
    LIMIT_MONTHLY_TURNS = "limit_monthly_turns"
    LIMIT_MONTHLY_BUDGET = "limit_monthly_budget"
    TICKET_LIMIT = "ticket_limit"
    UNAVAILABLE = "unavailable"


class ErrorResponse(Strict):
    error: ErrorCode
    message: str = Field(description="Short safe message; never echoes the request.")
    request_id: str


class HealthResponse(Strict):
    status: Literal["ok"]
    version: str


class SessionCreateRequest(Strict):
    invite_code: str = Field(min_length=10, max_length=64)


class SessionCreateResponse(Strict):
    token: str
    expires_at: str = Field(description="ISO 8601 time in UTC.")


class HistoryMessage(Strict):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=MAX_HISTORY_TEXT)
    turn: int = Field(ge=0)
    signature: str | None = Field(
        default=None, description="Server HMAC; required on assistant messages."
    )


class ChatRequest(Strict):
    language: Language
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS * 2)


class RequestOrderDetailsAction(Strict):
    type: Literal["request_order_details"]


class TicketDraftAction(Strict):
    type: Literal["ticket_draft"]
    order_id: str
    summary: str = Field(max_length=MAX_MESSAGE_CHARS)


Action = RequestOrderDetailsAction | TicketDraftAction


class ChatResponse(Strict):
    answer: str
    source_ids: list[str]
    actions: list[Action] = Field(default_factory=list)
    turn: int
    signature: str


class OrderLookupRequest(Strict):
    language: Language
    order_id: str = Field(pattern=r"^YZ-\d{5}$")
    verification_code: str = Field(pattern=r"^\d{4}$")


class OrderItem(Strict):
    sku: str
    name: str
    quantity: int
    unit_price_yen: int


class TrackingUpdate(Strict):
    date: str
    event: str


class DeliveryEstimate(Strict):
    from_date: str = Field(alias="from")
    to: str


class OrderLookupResponse(Strict):
    order_id: str
    status: Literal["preparing", "shipped", "delivered", "delayed"]
    region: str
    order_date: str
    shipped_date: str | None
    delivered_date: str | None
    delivery_estimate: DeliveryEstimate | None
    tracking_number: str | None
    last_tracking_update: TrackingUpdate | None
    items: list[OrderItem]
    total_yen: int


class TicketDraft(Strict):
    language: Language
    order_id: str = Field(pattern=r"^YZ-\d{5}$")
    summary: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class TicketPreviewResponse(Strict):
    draft: TicketDraft
    digest: str = Field(description="Binds the preview to this session and this exact draft.")


class TicketConfirmRequest(Strict):
    draft: TicketDraft
    digest: str
    idempotency_key: str = Field(min_length=16, max_length=64)


class TicketConfirmResponse(Strict):
    ticket_id: str
    status: Literal["created"]
