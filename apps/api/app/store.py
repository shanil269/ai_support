"""Persistence behind one interface: sessions, tickets, and failed-attempt counters.

Single-table layout (infra/data.yaml, keys pk/sk, TTL attribute expires_at):
  SESSION#<sid> / META            session item
  SESSION#<sid> / TICKET#<key>    ticket, keyed by its idempotency key
  FAIL#<ip-hash> / HOUR#<yyyymmddhh> wrong-invite-code counter
  USAGE#GLOBAL / DAY#<yyyymmdd>    global turns and reserved cost per Japan-time day
  USAGE#GLOBAL / MONTH#<yyyymm>    global turns and reserved cost per Japan-time month
  USAGE#INVITE#<id> / DAY#<yyyymmdd> per-invite turns per day
TTL deletion is asynchronous, so every read also checks expires_at.
"""

import threading
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Protocol

from app.budget import COUNTER_TTL, Caps, Reservation, day_key, month_key

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient

SESSION_TTL = 24 * 3600
TICKET_TTL = 24 * 3600
FAILED_TTL = 24 * 3600


class StoreUnavailableError(Exception):
    """The table could not be reached. Callers fail closed."""


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    invite_id: str
    turn_count: int
    ticket_count: int
    last_turn_at: int
    ended: bool
    expires_at: int


@dataclass(frozen=True)
class TicketRecord:
    ticket_id: str
    session_id: str
    idempotency_key: str
    language: str
    order_id: str
    summary: str
    digest: str
    status: str
    created_at: int
    expires_at: int


@dataclass(frozen=True)
class Usage:
    turns: int
    cost_micro: int


class TicketResult(StrEnum):
    CREATED = "created"
    EXISTS = "exists"
    LIMIT = "limit"
    ENDED = "ended"


class Store(Protocol):
    def create_session(self, record: SessionRecord) -> None: ...
    def get_session(self, session_id: str, now: int) -> SessionRecord | None: ...
    def end_session(self, session_id: str) -> None: ...
    def reserve_turn(
        self, session_id: str, invite_id: str, invite_limit: int, cost: int, now: int, caps: Caps
    ) -> Reservation: ...
    def reserve_script(self, cost: int, now: int, caps: Caps) -> bool: ...
    def usage(self, pk: str, sk: str, now: int) -> Usage: ...
    def create_ticket(
        self, ticket: TicketRecord, max_tickets: int, now: int
    ) -> tuple[TicketResult, TicketRecord | None]: ...
    def get_ticket(
        self, session_id: str, idempotency_key: str, now: int
    ) -> TicketRecord | None: ...
    def delete_tickets(self, session_id: str) -> int: ...
    def failed_attempts(self, ip_hash: str, hour: str, now: int) -> int: ...
    def add_failed_attempt(self, ip_hash: str, hour: str, now: int) -> None: ...


class MemoryStore:
    """In-memory store for tests and local runs. Same semantics as DynamoStore."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.sessions: dict[str, SessionRecord] = {}
        self.tickets: dict[tuple[str, str], TicketRecord] = {}
        self.failed: dict[tuple[str, str], tuple[int, int]] = {}
        self.counters: dict[tuple[str, str], tuple[int, int, int]] = {}
        self.unavailable = False

    def _check(self) -> None:
        if self.unavailable:
            raise StoreUnavailableError

    def create_session(self, record: SessionRecord) -> None:
        self._check()
        with self._lock:
            self.sessions[record.session_id] = record

    def get_session(self, session_id: str, now: int) -> SessionRecord | None:
        self._check()
        record = self.sessions.get(session_id)
        return record if record and record.expires_at > now else None

    def end_session(self, session_id: str) -> None:
        self._check()
        with self._lock:
            record = self.sessions.get(session_id)
            if record:
                self.sessions[session_id] = replace(record, ended=True)

    def usage(self, pk: str, sk: str, now: int) -> Usage:
        self._check()
        turns, cost, expires = self.counters.get((pk, sk), (0, 0, 0))
        return Usage(turns, cost) if expires > now else Usage(0, 0)

    def reserve_turn(
        self, session_id: str, invite_id: str, invite_limit: int, cost: int, now: int, caps: Caps
    ) -> Reservation:
        self._check()
        with self._lock:  # all-or-nothing, like the DynamoDB transaction
            record = self.sessions.get(session_id)
            if not record or record.ended or record.expires_at <= now:
                return Reservation.SESSION_ENDED
            if record.turn_count >= caps.session_turns:
                return Reservation.SESSION_TURNS
            if record.turn_count and now - record.last_turn_at < caps.min_turn_interval:
                return Reservation.RATE_LIMIT
            keys = counter_keys(invite_id, day_key(now), month_key(now))
            invite_day = self.usage(*keys["invite_day"], now)
            global_day = self.usage(*keys["global_day"], now)
            global_month = self.usage(*keys["global_month"], now)
            if invite_day.turns >= invite_limit:
                return Reservation.INVITE_DAILY
            if global_day.turns >= caps.global_daily_turns:
                return Reservation.GLOBAL_DAILY
            if global_month.turns >= caps.monthly_turns:
                return Reservation.MONTHLY_TURNS
            if global_month.cost_micro + cost > caps.monthly_budget_micro:
                return Reservation.MONTHLY_BUDGET
            self.sessions[session_id] = replace(
                record, turn_count=record.turn_count + 1, last_turn_at=now
            )
            for name, used in (
                ("invite_day", invite_day),
                ("global_day", global_day),
                ("global_month", global_month),
            ):
                self.counters[keys[name]] = (
                    used.turns + 1,
                    used.cost_micro + cost,
                    now + COUNTER_TTL,
                )
            return Reservation.OK

    def reserve_script(self, cost: int, now: int, caps: Caps) -> bool:
        self._check()
        with self._lock:
            key = counter_keys("-", day_key(now), month_key(now))["global_month"]
            used = self.usage(*key, now)
            limit = caps.monthly_budget_micro - caps.client_reserve_micro
            if used.cost_micro + cost > limit:
                return False
            self.counters[key] = (used.turns, used.cost_micro + cost, now + COUNTER_TTL)
            return True

    def create_ticket(
        self, ticket: TicketRecord, max_tickets: int, now: int
    ) -> tuple[TicketResult, TicketRecord | None]:
        self._check()
        with self._lock:
            key = (ticket.session_id, ticket.idempotency_key)
            existing = self.tickets.get(key)
            if existing and existing.expires_at > now:
                return TicketResult.EXISTS, existing
            session = self.sessions.get(ticket.session_id)
            if not session or session.ended or session.expires_at <= now:
                return TicketResult.ENDED, None
            if session.ticket_count >= max_tickets:
                return TicketResult.LIMIT, None
            self.sessions[ticket.session_id] = replace(
                session, ticket_count=session.ticket_count + 1
            )
            self.tickets[key] = ticket
            return TicketResult.CREATED, ticket

    def get_ticket(self, session_id: str, idempotency_key: str, now: int) -> TicketRecord | None:
        self._check()
        ticket = self.tickets.get((session_id, idempotency_key))
        return ticket if ticket and ticket.expires_at > now else None

    def delete_tickets(self, session_id: str) -> int:
        self._check()
        with self._lock:
            keys = [k for k in self.tickets if k[0] == session_id]
            for key in keys:
                del self.tickets[key]
            return len(keys)

    def failed_attempts(self, ip_hash: str, hour: str, now: int) -> int:
        self._check()
        count, expires = self.failed.get((ip_hash, hour), (0, 0))
        return count if expires > now else 0

    def add_failed_attempt(self, ip_hash: str, hour: str, now: int) -> None:
        self._check()
        with self._lock:
            count = self.failed_attempts(ip_hash, hour, now)
            self.failed[(ip_hash, hour)] = (count + 1, now + FAILED_TTL)


def counter_keys(invite_id: str, day: str, month: str) -> dict[str, tuple[str, str]]:
    return {
        "invite_day": (f"USAGE#INVITE#{invite_id}", f"DAY#{day}"),
        "global_day": ("USAGE#GLOBAL", f"DAY#{day}"),
        "global_month": ("USAGE#GLOBAL", f"MONTH#{month}"),
    }


def _s(value: str) -> dict[str, Any]:
    return {"S": value}


def _n(value: int) -> dict[str, Any]:
    return {"N": str(value)}


def _session_key(session_id: str) -> dict[str, Any]:
    return {"pk": _s(f"SESSION#{session_id}"), "sk": _s("META")}


def _ticket_key(session_id: str, idempotency_key: str) -> dict[str, Any]:
    return {"pk": _s(f"SESSION#{session_id}"), "sk": _s(f"TICKET#{idempotency_key}")}


class DynamoStore:
    """DynamoDB implementation. Every write that enforces a limit is conditional."""

    def __init__(self, client: "DynamoDBClient", table: str) -> None:
        self._db = client
        self._table = table

    def _call(self, name: str, **kwargs: Any) -> Any:
        try:
            return getattr(self._db, name)(TableName=self._table, **kwargs)
        except self._db.exceptions.ConditionalCheckFailedException:
            raise
        except self._db.exceptions.TransactionCanceledException:
            raise
        except Exception as exc:
            raise StoreUnavailableError from exc

    def create_session(self, record: SessionRecord) -> None:
        self._call(
            "put_item",
            Item={
                **_session_key(record.session_id),
                "invite_id": _s(record.invite_id),
                "turn_count": _n(record.turn_count),
                "ticket_count": _n(record.ticket_count),
                "last_turn_at": _n(record.last_turn_at),
                "ended": {"BOOL": record.ended},
                "expires_at": _n(record.expires_at),
            },
            ConditionExpression="attribute_not_exists(pk)",
        )

    def get_session(self, session_id: str, now: int) -> SessionRecord | None:
        item = self._call("get_item", Key=_session_key(session_id), ConsistentRead=True).get("Item")
        if not item or int(item["expires_at"]["N"]) <= now:
            return None
        return SessionRecord(
            session_id=session_id,
            invite_id=item["invite_id"]["S"],
            turn_count=int(item["turn_count"]["N"]),
            ticket_count=int(item["ticket_count"]["N"]),
            last_turn_at=int(item["last_turn_at"]["N"]),
            ended=item["ended"]["BOOL"],
            expires_at=int(item["expires_at"]["N"]),
        )

    def end_session(self, session_id: str) -> None:
        try:
            self._call(
                "update_item",
                Key=_session_key(session_id),
                UpdateExpression="SET ended = :t",
                ConditionExpression="attribute_exists(pk)",
                ExpressionAttributeValues={":t": {"BOOL": True}},
            )
        except self._db.exceptions.ConditionalCheckFailedException:
            return

    def usage(self, pk: str, sk: str, now: int) -> Usage:
        item = self._call("get_item", Key={"pk": _s(pk), "sk": _s(sk)}, ConsistentRead=True).get(
            "Item"
        )
        if not item or int(item["expires_at"]["N"]) <= now:
            return Usage(0, 0)
        return Usage(int(item["turns"]["N"]), int(item["cost_micro"]["N"]))

    def _counter_update(
        self,
        key: tuple[str, str],
        condition: str,
        values: dict[str, Any],
        turns: int,
        cost: int,
        now: int,
    ) -> dict[str, Any]:
        # Day and month keys change long before the 35-day expiry, so a counter is never
        # reused after it expires; expires_at only drives TTL cleanup.
        return {
            "TableName": self._table,
            "Key": {"pk": _s(key[0]), "sk": _s(key[1])},
            "UpdateExpression": (
                "SET turns = if_not_exists(turns, :zero) + :turns, "
                "cost_micro = if_not_exists(cost_micro, :zero) + :cost, expires_at = :exp"
            ),
            "ConditionExpression": f"attribute_not_exists(pk) OR ({condition})",
            "ExpressionAttributeValues": {
                ":zero": _n(0),
                ":turns": _n(turns),
                ":cost": _n(cost),
                ":exp": _n(now + COUNTER_TTL),
                **values,
            },
        }

    def reserve_turn(
        self, session_id: str, invite_id: str, invite_limit: int, cost: int, now: int, caps: Caps
    ) -> Reservation:
        """One transaction: the session item and all three counters, or nothing."""
        if cost > caps.monthly_budget_micro:
            return Reservation.MONTHLY_BUDGET  # a new month item would skip the room check
        keys = counter_keys(invite_id, day_key(now), month_key(now))
        session_update = {
            "TableName": self._table,
            "Key": _session_key(session_id),
            "UpdateExpression": "SET turn_count = turn_count + :one, last_turn_at = :now",
            "ConditionExpression": (
                "attribute_exists(pk) AND ended = :f AND expires_at > :now "
                "AND turn_count < :max AND (turn_count = :zero OR last_turn_at <= :since)"
            ),
            "ExpressionAttributeValues": {
                ":one": _n(1),
                ":zero": _n(0),
                ":now": _n(now),
                ":f": {"BOOL": False},
                ":max": _n(caps.session_turns),
                ":since": _n(now - caps.min_turn_interval),
            },
        }
        counters = [
            self._counter_update(
                keys["invite_day"], "turns < :limit", {":limit": _n(invite_limit)}, 1, cost, now
            ),
            self._counter_update(
                keys["global_day"],
                "turns < :limit",
                {":limit": _n(caps.global_daily_turns)},
                1,
                cost,
                now,
            ),
            self._counter_update(
                keys["global_month"],
                "turns < :limit AND cost_micro <= :room",
                {":limit": _n(caps.monthly_turns), ":room": _n(caps.monthly_budget_micro - cost)},
                1,
                cost,
                now,
            ),
        ]
        items: list[Any] = [{"Update": session_update}, *({"Update": c} for c in counters)]
        try:
            self._db.transact_write_items(TransactItems=items)
            return Reservation.OK
        except self._db.exceptions.TransactionCanceledException as exc:
            reasons = [r.get("Code") for r in exc.response.get("CancellationReasons", [])]
            failed = [i for i, code in enumerate(reasons) if code == "ConditionalCheckFailed"]
            if not failed:
                raise StoreUnavailableError from exc  # conflict or throttling: fail closed
            return self._which_limit(failed[0], session_id, keys, now, caps)
        except Exception as exc:
            raise StoreUnavailableError from exc

    def _which_limit(
        self, index: int, session_id: str, keys: dict[str, tuple[str, str]], now: int, caps: Caps
    ) -> Reservation:
        if index == 0:
            record = self.get_session(session_id, now)
            if not record or record.ended:
                return Reservation.SESSION_ENDED
            if record.turn_count >= caps.session_turns:
                return Reservation.SESSION_TURNS
            return Reservation.RATE_LIMIT
        if index == 1:
            return Reservation.INVITE_DAILY
        if index == 2:
            return Reservation.GLOBAL_DAILY
        if self.usage(*keys["global_month"], now).turns >= caps.monthly_turns:
            return Reservation.MONTHLY_TURNS
        return Reservation.MONTHLY_BUDGET

    def reserve_script(self, cost: int, now: int, caps: Caps) -> bool:
        """Charges a paid script's bounded cost to the month, keeping the client reserve."""
        key = counter_keys("-", day_key(now), month_key(now))["global_month"]
        room = caps.monthly_budget_micro - caps.client_reserve_micro - cost
        if room < 0:
            return False
        update = self._counter_update(key, "cost_micro <= :room", {":room": _n(room)}, 0, cost, now)
        try:
            self._db.update_item(**update)
            return True
        except self._db.exceptions.ConditionalCheckFailedException:
            return False
        except Exception as exc:
            raise StoreUnavailableError from exc

    def create_ticket(
        self, ticket: TicketRecord, max_tickets: int, now: int
    ) -> tuple[TicketResult, TicketRecord | None]:
        existing = self.get_ticket(ticket.session_id, ticket.idempotency_key, now)
        if existing:
            return TicketResult.EXISTS, existing
        try:
            self._db.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self._table,
                            "Key": _session_key(ticket.session_id),
                            "UpdateExpression": "SET ticket_count = ticket_count + :one",
                            "ConditionExpression": (
                                "attribute_exists(pk) AND ended = :f AND expires_at > :now "
                                "AND ticket_count < :max"
                            ),
                            "ExpressionAttributeValues": {
                                ":one": _n(1),
                                ":f": {"BOOL": False},
                                ":now": _n(now),
                                ":max": _n(max_tickets),
                            },
                        }
                    },
                    {
                        "Put": {
                            "TableName": self._table,
                            "Item": {
                                **_ticket_key(ticket.session_id, ticket.idempotency_key),
                                "ticket_id": _s(ticket.ticket_id),
                                "language": _s(ticket.language),
                                "order_id": _s(ticket.order_id),
                                "summary": _s(ticket.summary),
                                "digest": _s(ticket.digest),
                                "status": _s(ticket.status),
                                "created_at": _n(ticket.created_at),
                                "expires_at": _n(ticket.expires_at),
                            },
                            # An expired ticket left before TTL cleanup may be replaced.
                            "ConditionExpression": "attribute_not_exists(pk) OR expires_at <= :now",
                            "ExpressionAttributeValues": {":now": _n(now)},
                        }
                    },
                ]
            )
        except self._db.exceptions.TransactionCanceledException as exc:
            reasons = [r.get("Code") for r in exc.response.get("CancellationReasons", [])]
            if len(reasons) > 1 and reasons[1] == "ConditionalCheckFailed":
                return TicketResult.EXISTS, self.get_ticket(
                    ticket.session_id, ticket.idempotency_key, now
                )
            record = self.get_session(ticket.session_id, now)
            if not record or record.ended:
                return TicketResult.ENDED, None
            return TicketResult.LIMIT, None
        except Exception as exc:
            raise StoreUnavailableError from exc
        return TicketResult.CREATED, ticket

    def get_ticket(self, session_id: str, idempotency_key: str, now: int) -> TicketRecord | None:
        item = self._call(
            "get_item", Key=_ticket_key(session_id, idempotency_key), ConsistentRead=True
        ).get("Item")
        if not item or int(item["expires_at"]["N"]) <= now:
            return None
        return TicketRecord(
            ticket_id=item["ticket_id"]["S"],
            session_id=session_id,
            idempotency_key=idempotency_key,
            language=item["language"]["S"],
            order_id=item["order_id"]["S"],
            summary=item["summary"]["S"],
            digest=item["digest"]["S"],
            status=item["status"]["S"],
            created_at=int(item["created_at"]["N"]),
            expires_at=int(item["expires_at"]["N"]),
        )

    def delete_tickets(self, session_id: str) -> int:
        deleted = 0
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "pk = :pk AND begins_with(sk, :t)",
            "ExpressionAttributeValues": {":pk": _s(f"SESSION#{session_id}"), ":t": _s("TICKET#")},
            "ProjectionExpression": "pk, sk",
        }
        while True:
            page = self._call("query", **kwargs)
            for item in page.get("Items", []):
                self._call("delete_item", Key={"pk": item["pk"], "sk": item["sk"]})
                deleted += 1
            if "LastEvaluatedKey" not in page:
                return deleted
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def failed_attempts(self, ip_hash: str, hour: str, now: int) -> int:
        item = self._call(
            "get_item", Key={"pk": _s(f"FAIL#{ip_hash}"), "sk": _s(f"HOUR#{hour}")}
        ).get("Item")
        if not item or int(item["expires_at"]["N"]) <= now:
            return 0
        return int(item["count"]["N"])

    def add_failed_attempt(self, ip_hash: str, hour: str, now: int) -> None:
        self._call(
            "update_item",
            Key={"pk": _s(f"FAIL#{ip_hash}"), "sk": _s(f"HOUR#{hour}")},
            UpdateExpression="ADD #c :one SET expires_at = :exp",
            ExpressionAttributeNames={"#c": "count"},
            ExpressionAttributeValues={":one": _n(1), ":exp": _n(now + FAILED_TTL)},
        )
