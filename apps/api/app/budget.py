"""Cost bounds and caps for live turns and paid scripts (plan section 10).

Every model call is paid for in advance: a reservation charges the worst-case cost of
a full turn before the provider is called, and is never settled or refunded. Costs are
integer micro-USD (1 USD = 1,000,000), always rounded up.
"""

import time
from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

MICRO_PER_USD = 1_000_000
JST_OFFSET = 9 * 3600
COUNTER_TTL = 35 * 24 * 3600


@dataclass(frozen=True)
class Prices:
    """List prices in USD per million tokens. Placeholders from the plan's planning
    model; milestone 06 replaces them with the chosen model's official regional rates."""

    chat_input: Fraction = Fraction("0.10")
    chat_output: Fraction = Fraction("0.50")
    embedding_input: Fraction = Fraction("0.02")


@dataclass(frozen=True)
class Bounds:
    """Per-turn bounds enforced before sending (plan section 9)."""

    chat_calls: int = 2
    input_tokens: int = 6000
    output_tokens: int = 500
    embedding_tokens: int = 512


def _micro(tokens: int, usd_per_million: Fraction) -> Fraction:
    return Fraction(tokens) * usd_per_million  # USD per million tokens x tokens = micro-USD


def worst_case_turn_micro(prices: Prices = Prices(), bounds: Bounds = Bounds()) -> int:
    chat = _micro(bounds.input_tokens, prices.chat_input) + _micro(
        bounds.output_tokens, prices.chat_output
    )
    total = bounds.chat_calls * chat + _micro(bounds.embedding_tokens, prices.embedding_input)
    return -(-total.numerator // total.denominator)  # ceiling


@dataclass(frozen=True)
class Caps:
    session_turns: int = 8
    global_daily_turns: int = 20
    monthly_turns: int = 300
    monthly_budget_micro: int = 1 * MICRO_PER_USD
    client_reserve_micro: int = MICRO_PER_USD // 2  # scripts may not touch the last USD 0.50
    min_turn_interval: int = 3  # seconds, per session


class Reservation(StrEnum):
    OK = "ok"
    SESSION_ENDED = "session_ended"
    RATE_LIMIT = "rate_limit"
    SESSION_TURNS = "limit_session_turns"
    INVITE_DAILY = "limit_invite_daily"
    GLOBAL_DAILY = "limit_global_daily"
    MONTHLY_TURNS = "limit_monthly_turns"
    MONTHLY_BUDGET = "limit_monthly_budget"


def day_key(now: int) -> str:
    """Japan-time day: limits reset at 00:00 JST."""
    return time.strftime("%Y%m%d", time.gmtime(now + JST_OFFSET))


def month_key(now: int) -> str:
    """Japan-time month: the budget resets on the 1st at 00:00 JST."""
    return time.strftime("%Y%m", time.gmtime(now + JST_OFFSET))
