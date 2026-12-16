"""The DynamoDB and SSM implementations, against moto (no AWS account, no network)."""

from collections.abc import Iterator
from typing import Any

import boto3
import pytest
from moto import mock_aws

from app.budget import Caps, Reservation, day_key, month_key
from app.params import SsmParameterStore
from app.store import DynamoStore, SessionRecord, TicketRecord, TicketResult

NOW = 1_800_000_000


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")  # moto only; never real credentials
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-northeast-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield


@pytest.fixture
def store(aws: None) -> DynamoStore:
    client = boto3.client("dynamodb")
    client.create_table(
        TableName="t",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "pk", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "pk", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
    )
    return DynamoStore(client, "t")


def session(sid: str = "s1", **changes: Any) -> SessionRecord:
    values: dict[str, Any] = dict(
        session_id=sid,
        invite_id="inv_1",
        turn_count=0,
        ticket_count=0,
        last_turn_at=0,
        ended=False,
        expires_at=NOW + 86400,
    )
    values.update(changes)
    return SessionRecord(**values)


def ticket(key: str, sid: str = "s1", digest: str = "d1") -> TicketRecord:
    return TicketRecord(
        ticket_id=f"DEMO-{key}",
        session_id=sid,
        idempotency_key=key,
        language="en",
        order_id="YZ-24005",
        summary="s",
        digest=digest,
        status="created",
        created_at=NOW,
        expires_at=NOW + 86400,
    )


def test_session_round_trip_and_end(store: DynamoStore) -> None:
    store.create_session(session())
    assert store.get_session("s1", NOW) == session()
    store.end_session("s1")
    record = store.get_session("s1", NOW)
    assert record is not None and record.ended
    assert store.get_session("s1", NOW + 86400) is None  # expired before TTL cleanup
    store.end_session("missing")  # no error


CAPS = Caps(
    session_turns=8,
    global_daily_turns=5,
    monthly_turns=7,
    monthly_budget_micro=10_000,
    client_reserve_micro=5_000,
    min_turn_interval=3,
)


def reserve(
    store: DynamoStore,
    sid: str,
    now: int,
    invite: str = "inv_1",
    limit: int = 10,
    cost: int = 1000,
    caps: Caps = CAPS,
) -> Reservation:
    return store.reserve_turn(sid, invite, limit, cost, now, caps)


def test_session_turns_rate_and_end(store: DynamoStore) -> None:
    store.create_session(session())
    caps = Caps(session_turns=2, min_turn_interval=3)
    assert reserve(store, "s1", NOW, caps=caps) is Reservation.OK
    assert reserve(store, "s1", NOW + 1, caps=caps) is Reservation.RATE_LIMIT
    assert reserve(store, "s1", NOW + 5, caps=caps) is Reservation.OK
    assert reserve(store, "s1", NOW + 10, caps=caps) is Reservation.SESSION_TURNS
    store.create_session(session("s2"))
    store.end_session("s2")
    assert reserve(store, "s2", NOW) is Reservation.SESSION_ENDED
    assert reserve(store, "missing", NOW) is Reservation.SESSION_ENDED


def test_each_cap_reports_its_limit_and_charges_nothing(store: DynamoStore) -> None:
    for i in range(10):
        store.create_session(session(f"s{i}", expires_at=NOW + 3 * 86400))
    # Per-invite daily limit 2.
    assert reserve(store, "s0", NOW, limit=2) is Reservation.OK
    assert reserve(store, "s1", NOW, limit=2) is Reservation.OK
    assert reserve(store, "s2", NOW, limit=2) is Reservation.INVITE_DAILY
    # Global daily limit 5 (other invites).
    for i, sid in enumerate(("s3", "s4", "s5")):
        assert reserve(store, sid, NOW, invite=f"inv_{i + 2}") is Reservation.OK
    assert reserve(store, "s6", NOW, invite="inv_9") is Reservation.GLOBAL_DAILY
    month = store.usage("USAGE#GLOBAL", f"MONTH#{month_key(NOW)}", NOW)
    assert (month.turns, month.cost_micro) == (5, 5000)
    # A failed reservation changed nothing: the session item has no new turn.
    record = store.get_session("s6", NOW)
    assert record is not None and record.turn_count == 0
    # Next Japan-time day: daily caps reset, monthly turn cap (7) applies.
    tomorrow = NOW + 86400
    assert day_key(tomorrow) != day_key(NOW)
    assert reserve(store, "s7", tomorrow, invite="inv_a") is Reservation.OK
    assert reserve(store, "s8", tomorrow, invite="inv_b") is Reservation.OK
    assert reserve(store, "s9", tomorrow, invite="inv_c") is Reservation.MONTHLY_TURNS


def test_monthly_budget(store: DynamoStore) -> None:
    store.create_session(session())
    store.create_session(session("s2"))
    caps = Caps(monthly_budget_micro=1500)
    assert reserve(store, "s1", NOW, caps=caps) is Reservation.OK
    assert reserve(store, "s2", NOW, caps=caps) is Reservation.MONTHLY_BUDGET


# moto does not isolate transactions across threads, so concurrency is proven on the
# MemoryStore and the API (tests/test_caps.py) and on the real table by
# scripts/verify_table.py. These tests check the transaction logic one call at a time.


def test_many_reservations_stop_exactly_at_the_cap(store: DynamoStore) -> None:
    for i in range(12):
        store.create_session(session(f"p{i}"))
    results = [reserve(store, f"p{i}", NOW, invite=f"inv_{i}") for i in range(12)]
    assert results.count(Reservation.OK) == CAPS.global_daily_turns
    day = store.usage("USAGE#GLOBAL", f"DAY#{day_key(NOW)}", NOW)
    assert (day.turns, day.cost_micro) == (5, 5000)


def test_a_turn_costing_more_than_the_whole_budget_is_refused(store: DynamoStore) -> None:
    store.create_session(session())
    caps = Caps(monthly_budget_micro=500)
    assert reserve(store, "s1", NOW, cost=1000, caps=caps) is Reservation.MONTHLY_BUDGET
    assert store.usage("USAGE#GLOBAL", f"MONTH#{month_key(NOW)}", NOW).turns == 0


def test_script_reservation_keeps_the_client_reserve(store: DynamoStore) -> None:
    assert store.reserve_script(4000, NOW, CAPS)
    assert not store.reserve_script(1001, NOW, CAPS)  # would leave less than 5000 for clients
    assert store.reserve_script(1000, NOW, CAPS)
    month = store.usage("USAGE#GLOBAL", f"MONTH#{month_key(NOW)}", NOW)
    assert (month.turns, month.cost_micro) == (0, 5000)
    assert not store.reserve_script(6000, NOW + 40 * 86400, CAPS)  # larger than the room at all


def test_tickets_idempotent_limited_and_deleted(store: DynamoStore) -> None:
    store.create_session(session())
    store.create_session(session("s2"))
    assert store.create_ticket(ticket("a"), 2, NOW)[0] is TicketResult.CREATED
    result, existing = store.create_ticket(ticket("a", digest="other"), 2, NOW)
    assert result is TicketResult.EXISTS and existing and existing.digest == "d1"
    assert store.create_ticket(ticket("b"), 2, NOW)[0] is TicketResult.CREATED
    assert store.create_ticket(ticket("c"), 2, NOW)[0] is TicketResult.LIMIT
    # Same key in another session is a separate ticket.
    assert store.create_ticket(ticket("a", sid="s2"), 2, NOW)[0] is TicketResult.CREATED
    assert store.delete_tickets("s1") == 2
    assert store.get_ticket("s1", "a", NOW) is None
    assert store.get_ticket("s2", "a", NOW) is not None
    assert store.get_ticket("s2", "a", NOW + 86400) is None
    store.end_session("s2")
    assert store.create_ticket(ticket("z", sid="s2"), 9, NOW)[0] is TicketResult.ENDED


def test_repeated_confirms_create_one_ticket(store: DynamoStore) -> None:
    store.create_session(session())
    results = [store.create_ticket(ticket("k"), 3, NOW)[0] for _ in range(3)]
    assert results == [TicketResult.CREATED, TicketResult.EXISTS, TicketResult.EXISTS]
    record = store.get_session("s1", NOW)
    assert record is not None and record.ticket_count == 1


def test_failed_attempt_counter(store: DynamoStore) -> None:
    for _ in range(3):
        store.add_failed_attempt("hash", "2027011500", NOW)
    assert store.failed_attempts("hash", "2027011500", NOW) == 3
    assert store.failed_attempts("hash", "2027011501", NOW) == 0
    assert store.failed_attempts("hash", "2027011500", NOW + 86400) == 0


def test_ssm_store(aws: None) -> None:
    ssm = SsmParameterStore(boto3.client("ssm"))
    assert ssm.get("/app/missing") is None
    ssm.put("/app/invites/inv_1", "{}", secure=True, overwrite=False)
    ssm.put("/app/invites/inv_2", "{}", secure=True, overwrite=False)
    ssm.put("/app/live-flag", "on", secure=False, overwrite=False)
    assert set(ssm.get_by_path("/app/invites")) == {"/app/invites/inv_1", "/app/invites/inv_2"}
    described = boto3.client("ssm").describe_parameters()["Parameters"]
    types = {p["Name"]: p["Type"] for p in described}
    assert types["/app/invites/inv_1"] == "SecureString" and types["/app/live-flag"] == "String"
    ssm.delete("/app/invites/inv_1")
    assert set(ssm.get_by_path("/app/invites")) == {"/app/invites/inv_2"}
